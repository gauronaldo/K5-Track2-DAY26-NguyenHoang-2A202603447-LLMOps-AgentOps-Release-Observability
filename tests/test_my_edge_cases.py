"""Test riêng cho các ca biên của digest, gate, release và drift (bổ sung cho test công khai)."""

import json

import pytest

from lab.bundle import compute_digest
from lab.drift import psi
from lab.gate import QUALITY_CHECKS, decide

BUNDLE = {"name": "x", "model": "logix-mini", "params": {"temperature": 0.2, "max_tokens": 256},
          "prompt": "Trả về JSON", "tools": [{"name": "lookup_order", "parameters": {"order_id": "string"}}]}


# ---------- digest ----------
def test_digest_independent_of_nested_key_order():
    reordered = {"tools": BUNDLE["tools"], "prompt": BUNDLE["prompt"],
                 "params": {"max_tokens": 256, "temperature": 0.2}, "model": "logix-mini"}
    assert compute_digest(reordered) == compute_digest(BUNDLE)


@pytest.mark.parametrize("field,value", [("model", "logix-pro"), ("prompt", "Trả về JSON."),
                                         ("tools", [{"name": "lookup_order", "parameters": {"orderId": "string"}}])])
def test_digest_changes_on_any_pinned_field(field, value):
    other = json.loads(json.dumps(BUNDLE))
    other[field] = value
    assert compute_digest(other) != compute_digest(BUNDLE)


def test_digest_ignores_all_descriptive_fields():
    noisy = {**BUNDLE, "name": "y", "commit_message": "abc", "owner": "someone"}
    assert compute_digest(noisy) == compute_digest(BUNDLE)


# ---------- gate ----------
def test_gate_small_drop_above_absolute_level_still_fails(policy, metrics):
    """Tụt 3 điểm (0.95 -> 0.92) vẫn là điểm cao, nhưng vượt score_drop_max=0.02 -> FAIL."""
    g = decide(metrics(score=0.95), metrics(score=0.92), policy)
    assert g["decision"] == "FAIL"
    assert [c["name"] for c in g["checks"] if not c["ok"]] == ["score_drop"]


def test_gate_drop_exactly_at_threshold_passes(policy, metrics):
    g = decide(metrics(score=0.80), metrics(score=0.78), policy)
    assert g["decision"] == "PASS"


def test_gate_evaluates_all_checks_when_several_fail(policy, metrics):
    g = decide(metrics(), metrics(json_valid_rate=0.5, tool_error_rate=0.5, score=0.5,
                                  p95_latency_ms=5000.0, cost_per_item_usd=0.01), policy)
    assert g["decision"] == "FAIL"
    assert [c["name"] for c in g["checks"]] == list(QUALITY_CHECKS)
    assert not any(c["ok"] for c in g["checks"]) and len(g["reasons"]) == 5


@pytest.mark.parametrize("side,kw", [
    ("candidate", {"judge_coverage": 0.5}),
    ("candidate", {"score": None}),
    ("baseline", {"n": 5}),
    ("baseline", {"p95_latency_ms": 0.0}),
    ("baseline", {"cost_per_item_usd": 0.0}),
])
def test_gate_missing_evidence_is_inconclusive_even_if_would_fail(policy, metrics, side, kw):
    bad = {"tool_error_rate": 0.9}  # sẽ FAIL nếu đủ bằng chứng; INCONCLUSIVE phải được ưu tiên
    base = metrics(**kw) if side == "baseline" else metrics()
    cand = metrics(**{**bad, **kw}) if side == "candidate" else metrics(**bad)
    g = decide(base, cand, policy)
    assert g["decision"] == "INCONCLUSIVE" and g["reasons"]


def test_gate_missing_key_is_inconclusive(policy, metrics):
    cand = metrics()
    del cand["cost_per_item_usd"]
    assert decide(metrics(), cand, policy)["decision"] == "INCONCLUSIVE"


# ---------- release ----------
class _Reg:
    def __init__(self):
        self.labels = {"production": 1}
        self.versions = {1: {"version": 1, "digest": "sha256:aaaa"}}

    def register(self, bundle):
        for e in self.versions.values():
            if e["digest"] == bundle.digest:
                return e
        v = max(self.versions) + 1
        self.versions[v] = {"version": v, "digest": bundle.digest}
        return self.versions[v]

    def set_label(self, version, label="production", reason=""):
        self.labels[label] = version
        return self.versions[version]

    def by_label(self, label="production"):
        return self.versions[self.labels[label]]


class _Bundle:
    digest = "sha256:bbbb"
    data = {}
    path = None


def _release(tmp_path, policy, decision, override=None):
    from lab.release import AUDIT_FIELDS, decide_and_record

    reg = _Reg()
    audit = tmp_path / "audit.jsonl"
    rec = decide_and_record(release_id="rel-x", gate_result={"decision": decision}, candidate=_Bundle(),
                            baseline_entry=reg.by_label(), registry=reg, audit_path=audit, policy=policy,
                            dataset_version="ds-x", evidence={"gate": "g.json"}, actor="me", override=override)
    assert set(AUDIT_FIELDS) <= set(rec)
    return reg, rec, audit


def test_release_inconclusive_pauses(tmp_path, policy):
    reg, rec, audit = _release(tmp_path, policy, "INCONCLUSIVE")
    assert rec["action"] == "paused" and reg.labels["production"] == 1
    assert rec["production_version_after"] == 1 and rec["candidate_version"] == 2


def test_release_valid_override_promotes_and_is_logged(tmp_path, policy):
    ov = {"name": "emergency-promotion-v1", "reason": "sales ép", "ticket": "INC-1"}
    reg, rec, audit = _release(tmp_path, policy, "FAIL", override=ov)
    assert rec["action"] == "override-promoted" and reg.labels["production"] == 2
    assert json.loads(audit.read_text(encoding="utf-8"))["override"] == ov


@pytest.mark.parametrize("ov", [
    {"name": "yolo", "reason": "gấp", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "  ", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "gấp"},
])
def test_release_invalid_override_writes_nothing(tmp_path, policy, ov):
    with pytest.raises(ValueError):
        _release(tmp_path, policy, "FAIL", override=ov)
    assert not (tmp_path / "audit.jsonl").exists()


# ---------- drift ----------
def test_psi_zero_on_identical_and_positive_on_shift():
    e = {"a": 0.5, "b": 0.5}
    assert psi(e, e) == pytest.approx(0.0)
    assert psi(e, {"a": 0.9, "b": 0.1}) > 0.2
    assert psi({"a": 1.0}, {"a": 0.5, "b": 0.5}) > 0  # key thiếu -> coi là 0 rồi áp eps
