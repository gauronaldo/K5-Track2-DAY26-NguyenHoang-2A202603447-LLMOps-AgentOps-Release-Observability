"""Xuất bằng chứng trace từ Langfuse Cloud ra markdown (dùng API v2 observations + v3 scores).

Chạy từ thư mục gốc repo:  python scratch/export_langfuse_traces.py > submission/evidence/langfuse-traces.md
Cần LANGFUSE_* trong .env. Không in key ra output.
"""

import json
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
BASE = os.environ["LANGFUSE_BASE_URL"].rstrip("/")
AUTH = (os.environ["LANGFUSE_PUBLIC_KEY"], os.environ["LANGFUSE_SECRET_KEY"])
FIELDS = "core,basic,io,model,usage,metadata"

CP1 = {
    "Example 1 — tool call (run())": "919aec008626b9bf03232452d1b86373",
    "Example 2 — hello-agent-request (run_async)": "0e5fa385c392197376035c612cadaf3e",
    "Example 3 — research-pipeline": "dd64fb3aac09ad97d7931818db9d0117",
    "Example 4 — adk-request + user-feedback score": "aa3ece58a015fdd7229a394ff1608eef",
}
REPORTS = {"v1": "eval-v1-traced.json", "v2": "eval-v2-traced.json", "v3-hotfix": "eval-v3-hotfix-traced.json"}
TICKETS = ("T012", "T021", "T039", "T050")


def get(path, **params):
    r = httpx.get(BASE + path, params=params, auth=AUTH, timeout=30)
    r.raise_for_status()
    return r.json()


def observations(trace_id):
    return sorted(get("/api/public/v2/observations", fields=FIELDS, traceId=trace_id)["data"],
                  key=lambda o: o["startTime"])


def scores(trace_id):
    try:
        data = get("/api/public/v3/scores", traceId=trace_id).get("data", [])
    except httpx.HTTPError as exc:
        return f"(không đọc được score: {exc.__class__.__name__})"
    return ", ".join(f"{s.get('name')}={s.get('value')}" + (f" ({s.get('comment')})" if s.get("comment") else "")
                     for s in data) or "—"


def tree(obs):
    children = {}
    for o in obs:
        children.setdefault(o.get("parentObservationId"), []).append(o)
    ids = {o["id"] for o in obs}
    roots = [o for o in obs if o.get("parentObservationId") not in ids]
    lines = []

    def walk(o, depth):
        extra = []
        if o.get("version"):
            extra.append(f"version={o['version']}")
        if o.get("level") not in (None, "DEFAULT"):
            extra.append(f"level={o['level']}")
        usage = o.get("usageDetails") or {}
        if usage:
            extra.append("tokens=" + "/".join(f"{k}:{v}" for k, v in usage.items()))
        lines.append(f"{'  ' * depth}- {o['type']} `{o['name']}`" + (f" ({', '.join(extra)})" if extra else ""))
        for c in children.get(o["id"], []):
            walk(c, depth + 1)

    for r in roots:
        walk(r, 0)
    return "\n".join(lines)


def short(v, n=160):
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    try:
        s = json.dumps(json.loads(s), ensure_ascii=False)
    except (TypeError, ValueError):
        pass
    return s if len(s) <= n else s[:n] + "…"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("# Bằng chứng trace Langfuse (xuất qua API)\n")
    print(f"Nguồn: `{BASE}` · `GET /api/public/v2/observations` và `GET /api/public/v3/scores`. "
          "Sinh bằng `python scratch/export_langfuse_traces.py`.\n")
    print("## CP1 — Google ADK (OpenAI gpt-4o-mini qua LiteLLM)\n")
    for title, tid in CP1.items():
        obs = observations(tid)
        meta = next((o.get("metadata") or {} for o in obs if o.get("metadata")), {})
        attrs = {k: v for k, v in meta.items() if k in ("example",) or "tag" in k or "trace_name" in k}
        print(f"### {title}\n\n- trace id: `{tid}`\n- score: {scores(tid)}")
        if attrs:
            print(f"- attributes: `{short(attrs, 300)}`")
        print(f"\n{tree(obs)}\n")
    print("## CP2/CP4/CP5 — trace eval theo version bundle\n")
    print("| Bundle | version | Ticket | trace id | output | score |\n|---|---|---|---|---|---|")
    for name, rep in REPORTS.items():
        data = json.loads((ROOT / "submission" / "reports" / rep).read_text(encoding="utf-8"))
        for item in data["items"]:
            if item["ticket_id"] not in TICKETS:
                continue
            obs = observations(item["trace_id"])
            gen = next(o for o in obs if o["type"] == "GENERATION")
            params = gen.get("modelParameters") or {}
            out = json.loads(gen["output"]) if isinstance(gen.get("output"), str) else gen.get("output")
            brief = f"{out['category']}/{out['priority']}/{out['escalate']}" if isinstance(out, dict) else short(out, 40)
            print(f"| {name} (temp={params.get('temperature')}) | `{gen.get('version')}` | {item['ticket_id']} | "
                  f"`{item['trace_id']}` | `{brief}` | {scores(item['trace_id'])} |")


if __name__ == "__main__":
    main()
