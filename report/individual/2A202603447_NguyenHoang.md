# Báo cáo cá nhân · Day26 Release gate — NguyenHoang-2A202603447

> Mọi số liệu dưới đây lấy từ report trong `submission/reports/`, `release/audit_log.jsonl` và log trong `submission/evidence/`. Trace id lấy từ Langfuse Cloud (EU); cây span, version, output và score của các trace được xuất qua API Langfuse vào [langfuse-traces.md](../../submission/evidence/langfuse-traces.md) (sinh bằng `scratch/export_langfuse_traces.py`).

## 1. Thông tin

- Họ tên: Nguyễn Hoàng
- MSSV (trùng `student.yaml`): `2A202603447`
- Email: 26ai.hoangn@vinuni.edu.vn
- Link repository: https://github.com/gauronaldo/K5-Track2-DAY26-NguyenHoang-2A202603447-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-ebc26f303a` (bộ main, 20 ticket, 8 ticket cần `lookup_order`); bộ peak: `ds-c50267f6ad`
- Hệ điều hành / Python: Windows 11 Pro / Python 3.11.9 (venv), google-adk 2.16.1, langfuse 4.18.0, litellm (CP1 dùng OpenAI `gpt-4o-mini` thay Gemini)

## 2. CP1 — Trace agent ADK

Code TODO 2–7 trong [src/part1_adk_tracing.py](../../src/part1_adk_tracing.py):

| TODO | Cài đặt |
|---|---|
| 2 | `GoogleADKInstrumentor().instrument()` — bật OTel instrumentation, span ADK đi qua OTLP exporter của Langfuse |
| 3 | `hello_agent` có instruction bắt buộc gọi `say_hello` trước khi trả lời, `tools=[say_hello]` |
| 4 | `trace_name="hello-agent-request"`, `tags=["google-adk", "cookbook"]`, `metadata={"example": "named-trace"}` |
| 5 | `researcher.output_key="research_facts"`, `writer` đọc `{research_facts}`, `Workflow(edges=[(START, researcher, writer)])` |
| 6 | `predefined_trace_id = Langfuse.create_trace_id()` |
| 7 | `langfuse.create_score(trace_id=predefined_trace_id, name="user-feedback", value=1, data_type="NUMERIC", comment="The answer was helpful.")` |

Ngoài TODO, tôi thêm hàm `llm_model()`: có `OPENAI_API_KEY` thì các agent dùng `LiteLlm(model="openai/<OPENAI_MODEL>")`, không thì dùng Gemini như đề gốc (lý do ở mục 8). `writer` chạy ở `include_contents='none'` trong Workflow nên chỉ nhận nội dung qua state `research_facts`.

`python src/part1_adk_tracing.py` chạy hết, in `Scored trace_id: aa3ece58a015fdd7229a394ff1608eef`. Cây span đọc qua `GET /api/public/v2/observations`:

| Example | Trace id | Cây span (thứ tự) | Ảnh |
|---|---|---|---|
| 1 — tool call (`run()`) | `919aec008626b9bf03232452d1b86373` | `invocation [hello_app]` → `agent_run [hello_agent]` → `call_llm` → **TOOL `say_hello`** → `call_llm` | [langfuse-traces.md](../../submission/evidence/langfuse-traces.md) §Example 1 |
| 2 — `hello-agent-request` | `0e5fa385c392197376035c612cadaf3e` | như trên; trace có tên `hello-agent-request`, tag `google-adk`, `cookbook`, metadata `example=named-trace` | [langfuse-traces.md](../../submission/evidence/langfuse-traces.md) §Example 2 |
| 3 — `research-pipeline` | `dd64fb3aac09ad97d7931818db9d0117` | `invoke_workflow research_pipeline` → `agent_run [researcher]` → `call_llm` → `agent_run [writer]` → `call_llm` (mỗi agent một span, token trên từng generation) | [langfuse-traces.md](../../submission/evidence/langfuse-traces.md) §Example 3 |
| 4 — `adk-request` + score | `aa3ece58a015fdd7229a394ff1608eef` | **SPAN `adk-request`** → `agent_run [hello_agent]` → `call_llm` → `say_hello` → `call_llm`; score `user-feedback` = 1 | [langfuse-traces.md](../../submission/evidence/langfuse-traces.md) §Example 4 |

Output: Example 1/2/4 trả đúng `Hello Langfuse 👋` từ tool; Example 3 `writer` tóm tắt đúng 2 ý mà `researcher` tìm được (tối ưu/phân tích hiệu năng model, theo dõi metric và tương tác người dùng).
- **Vì sao Example 2 phải dùng `run_async()`:** `propagate_attributes(...)` đặt trace name/tags/metadata vào OTel context hiện tại, mà OTel context nằm trong `contextvars` của task/thread đang chạy. Đọc mã `Runner.run()` trong google-adk 2.16.1: đây là wrapper đồng bộ, nó tạo **thread mới** và gọi `asyncio.run(...)` (event loop mới) để chạy `run_async()` bên trong. Thread mới mặc định có contextvars rỗng → span ADK không thấy attributes và rơi vào trace mặc định (ADK bản mới có vá bằng `contextvars.copy_context()`, nhưng đó chỉ là bản chụp context lúc thread khởi động, chạy ở loop khác, và không đúng với các bản ADK cũ mà cookbook viết). `run_async()` chạy ngay trong coroutine đang nằm trong khối `with propagate_attributes(...)`, cùng task và cùng context, nên mọi span (agent, LLM, tool) kế thừa chắc chắn tên `hello-agent-request`, tag và metadata. Đối chiếu trên Langfuse: trace Example 1 `919aec00…` (dùng `run()`) không có tên/tag tùy chỉnh, trace Example 2 `0e5fa385…` (dùng `run_async()` trong `propagate_attributes`) mang tên `hello-agent-request` và tag `google-adk`, `cookbook`.

## 3. CP2 — Release unit và baseline

- **Digest của v1:** `sha256:417e8368e80dc27a` (`python src/run.py status` → `production -> v1 sha256:417e8368e80dc27a`).
- **Trường trong digest:** `model`, `params`, `prompt`, `tools` — đây là tất cả những gì làm đổi output của trợ lý. Đổi temperature 0.2 → 0.3 (test công khai) hay đổi tên tham số tool `order_id` → `orderId` (test riêng của tôi) đều ra digest khác.
  **Trường ngoài digest:** `name`, `description`, `commit_message` — chỉ mô tả, đổi chúng không đổi hành vi nên không được tạo ra "version mới". Digest được tính trên JSON chuẩn hóa (`sort_keys=True`, separators cố định) nên không phụ thuộc thứ tự key, kể cả key lồng trong `params`.
- **Metric baseline v1** ([eval-v1-417e8368.json](../../submission/reports/eval-v1-417e8368.json)):

| score | category | priority | escalate | json_valid | tool_error | p95 | cost/item |
|---|---|---|---|---|---|---|---|
| 73.3% | 95.0% | **55.0%** | 70.0% | 95.0% | 0.0% | 1062.4 ms | $0.000064 |

- **Field yếu nhất: `priority` (55%, sai 9/20 ticket)**, sau đó là `escalate` (70%, sai 6/20). Prompt v1 chỉ nói "priority là P1, P2 hoặc P3", không có tiêu chí nào để phân biệt mức. Ticket minh họa (output lấy từ report):
  - **T012** — "màn hình 27 inch … bị ướt và hỏng mạch, trị giá 1.200.000 đồng, cần xử lý gấp. Tôi sẽ phản ánh…": gold `P1 / escalate=true`, v1 trả `P3 / escalate=false` → sai cả priority lẫn escalate cho một ticket khách dọa phản ánh.
  - **T021** — "tủ lạnh mini … hộp bị móp, sản phẩm vỡ. Giá trị đơn khoảng 11.500.000 đồng": gold `P1`, v1 trả `P3` (escalate đúng `true` nhưng priority mâu thuẫn với chính escalate).
  - Thêm: T002, T048 (sai địa chỉ, gold P2 → v1 P3), T025 (gold P2 → v1 P1 + escalate sai), T050 (câu hỏi chung, gold P3 → v1 P2).
  - Trace (lọc theo version `v1-417e8368`, run `eval-main-2a79dcab`, report [eval-v1-traced.json](../../submission/reports/eval-v1-traced.json) — metric trùng khớp report gốc): **T012** `50084cac6970e616c6bd42094c0484f3`, **T021** `3e0a88adbef912a91f5306abc59d053d`. Score `field_accuracy` trên hai trace lần lượt là 0.33 (chỉ đúng category) và 0.67.
  - Trace lọc theo version `v1-417e8368` (version, output, score `field_accuracy`): [langfuse-traces.md](../../submission/evidence/langfuse-traces.md) §CP2/CP4/CP5.
- **Sửa `v1.yaml` sau khi đăng ký** ([cp2-immutable-v1.txt](../../submission/evidence/cp2-immutable-v1.txt)): đổi temperature 0.2 → 0.25 rồi `eval --label production` → CLI dừng: *"digest sha256:b9d040fae771cd5d khác sha256:417e8368e80dc27a trong registry. Version là bất biến"*. Đã hoàn tác bằng `git checkout`. Đúng như vậy vì version là định danh cho "thứ đã chạy": nếu file v1 bị sửa tại chỗ thì report cũ, audit cũ và rollback về v1 đều trỏ tới một thứ khác với thứ đã thực sự chạy. Nhãn `production` mới là thứ di động; muốn thay đổi thì tạo bundle mới.

## 4. CP3 — Eval gate

- **Lần INCONCLUSIVE** ([cp3-gate-inconclusive.txt](../../submission/evidence/cp3-gate-inconclusive.txt)):
  `eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json` rồi `gate --baseline eval-v1-417e8368.json --candidate eval-v1-limit10.json` → **INCONCLUSIVE**, exit 2, lý do `candidate: n=10 < min_samples=15`. Lưu ý: 10 ticket đầu có score 73.3% — bằng đúng baseline, json_valid còn 100% — nếu gate chỉ nhìn điểm thì đã PASS.
- **Lần thử với `scratch/v1-temp.yaml`** (v1, chỉ đổi temperature 0.2 → 0.7, digest `sha256:6def21dee4a79b1e`) ([cp3-gate-scratch.txt](../../submission/evidence/cp3-gate-scratch.txt)): **FAIL**, exit 1. `score_drop = 0.0667 > 0.02` (73.3% → 66.7%; category 95→90%, priority 55→50%, escalate 70→60%). 4 check còn lại đạt: json_valid 0.95 ≥ 0.95, tool_error 0, p95 ratio 1.00, cost ratio 1.00 — temperature không đổi latency/cost, chỉ làm sai nhiều hơn.
- **INCONCLUSIVE khác FAIL:** FAIL = đã đo đủ và thấy tệ hơn. INCONCLUSIVE = chưa đo đủ để kết luận gì (mẫu quá nhỏ, judge chưa chấm hết, thiếu metric). Coi INCONCLUSIVE là PASS nghĩa là "không có bằng chứng xấu" được hiểu thành "có bằng chứng tốt" — chính lỗi của sự cố tháng trước. Ví dụ của tôi: bản 10 ticket trông "bằng baseline" chỉ vì 10 ticket đầu tình cờ dễ hơn (json_valid 100% so với 95% cả bộ). Với INCONCLUSIVE, hành động đúng là chạy thêm bằng chứng (pause), không phải chặn hẳn cũng không phải cho qua.
- **Vì sao `score_drop` so với baseline:** chất lượng tuyệt đối phụ thuộc bộ dữ liệu, còn câu hỏi của release là "bản mới có làm tệ hơn bản đang chạy không". Ở CP5, v3-hotfix có score 78.3% — vẫn cao hơn cả v1 (73.3%) — một ngưỡng tuyệt đối kiểu "score ≥ 70%" sẽ cho qua, nhưng so với production v2 (90.0%) thì tụt 11.7 điểm.

## 5. CP4 — Candidate và phát hành

- **Sửa gì trong [v2.yaml](../../release/bundles/v2.yaml)** (chỉ sửa `prompt`; model `logix-mini`, temperature 0.2, max_tokens 256, tool schema giữ nguyên):
  1. Luật priority từng mức: `P1` (trễ ≥ 6 ngày, hàng hỏng ≥ 4.000.000 đ, khách dọa phản ánh), `P2` (sự cố đơn hàng thông thường), `P3` (câu hỏi chung, đơn trễ 1 ngày) — nhắm thẳng vào priority 55%. Tiêu chí rút ra từ các ticket sai ở CP2 (T012, T021, T050…).
  2. Luật escalate: `escalate = true khi và chỉ khi priority là P1` — nhắm vào escalate 70% và mâu thuẫn kiểu T021 (escalate true nhưng P3).
  3. Mô tả ngắn từng category + 2 ví dụ JSON.
- **Metric v1 → v2** (release `rel-f69e791734`, cùng bộ `ds-ebc26f303a`):

| Metric | v1 | v2 |
|---|---|---|
| score | 73.3% | **90.0%** |
| category / priority / escalate | 95.0% / 55.0% / 70.0% | 95.0% / **90.0%** / **85.0%** |
| json_valid / tool_error | 95.0% / 0% | 95.0% / 0% |
| p95 latency | 1062.4 ms | 1195.2 ms |
| cost / item | $0.000064 | $0.000114 |

  9 ticket được sửa: T002, T048, T025, T050 (priority), T012, T021, T039 (priority), T004, T046 (escalate). Còn sai: T010, T012 (escalate), T051 (priority), T049 (JSON hỏng — `"priority": P3"`, lỗi format chứ không phải lỗi luật).
- **Đánh đổi:** prompt dài hơn → nhiều input token hơn. p95 ratio **1.125** (giới hạn 1.3, còn dư ~13%), cost ratio **1.781** (giới hạn 2.0, chỉ còn dư ~11%). Nghĩa là v3 tiếp theo gần như không còn chỗ để kéo dài prompt thêm; nếu cần thêm ví dụ thì phải rút gọn phần khác. Không đổi sang `logix-pro` vì model đó đắt hơn nhiều lần, chắc chắn vượt `cost_ratio_max`.
- **Release** (audit [audit_log.jsonl](../../release/audit_log.jsonl)):
  - `rel-18f8725e2c` — `--judge-timeout 0.3` → judge_coverage 70% < 90% cho cả baseline và candidate → **INCONCLUSIVE / paused**, production vẫn v1. Evidence: `submission/reports/rel-18f8725e2c-{baseline,candidate,gate}.json`.
  - `rel-f69e791734` — **PASS / promoted**, production v1 → v2 (`sha256:7b75892fe86d07b1`). Evidence: `submission/reports/rel-f69e791734-{baseline,candidate,gate}.json`.
- **PR có check `eval-gate` xanh:** [PR #2](https://github.com/gauronaldo/K5-Track2-DAY26-NguyenHoang-2A202603447-LLMOps-AgentOps-Release-Observability/pull/2) (`main` ← `feature/cp4-v2-candidate`), run [49121183889](https://github.com/gauronaldo/K5-Track2-DAY26-NguyenHoang-2A202603447-LLMOps-AgentOps-Release-Observability/actions/runs/49121183889): bước "Test công khai" và "Eval gate cho các bundle trong PR" đều success. Ảnh: [cp4-pr-green.png](../../submission/evidence/cp4-pr-green.png), [cp4-actions-run.png](../../submission/evidence/cp4-actions-run.png).
- **So sánh trace v1/v2 trên cùng ticket** (report [eval-v1-traced.json](../../submission/reports/eval-v1-traced.json), [eval-v2-traced.json](../../submission/reports/eval-v2-traced.json)):

| Ticket | gold | v1 (`v1-417e8368`) | v2 (`v2-7b75892f`) |
|---|---|---|---|
| T021 | `hang_hong/P1/true` | `P3/true` — trace `3e0a88adbef912a91f5306abc59d053d` | `P1/true` ✓ — trace `21810ec6c89f6eb86e69c56a730b4c10` |
| T012 | `hang_hong/P1/true` | `P3/false` — trace `50084cac6970e616c6bd42094c0484f3` | `P1/false` (priority đúng, escalate vẫn sai) — trace `04387942a7e1421bfba3d8ce936520ad` |

  Trên trace thấy input token của v2 lớn hơn v1 (prompt dài hơn) — đó là nguồn của cost ratio 1.78. Chi tiết: [langfuse-traces.md](../../submission/evidence/langfuse-traces.md).

## 6. CP5 — Báo cáo sự cố hotfix

**Timeline** (UTC, ngày 2026-12-13; nguồn: audit log + header log trong `submission/evidence/cp5-*.txt`):

| Giờ (UTC) | Sự kiện | Release id |
|---|---|---|
| 12:48 | Đồng nghiệp đẩy `v3-hotfix.yaml` ("Câu trả lời tự nhiên, bớt máy móc cho đội CSKH"), digest `sha256:f8bb74ddffff63f1`. `ci` → FAIL, exit 1 | — |
| 12:48:30 | `release` → gate FAIL → **blocked**, production giữ v2 | `rel-f6b4c2a937` |
| 12:48:30 | Sales ép lên: override `emergency-promotion-v1`, ticket `INC-2612` → **override-promoted**, production = v3 | `rel-5457720a60` |
| 12:48:30 | `eval --label production` trên v3: score 78.3% → xác nhận regression | report `eval-v3-hotfix-f8bb74dd.json` |
| 12:48:36 | `rollback --to-version 2 --ticket INC-2612` → **rolled-back**, production = v2 | `rel-a64ff0a1c4` |

- **Thay đổi trong hotfix** ([cp5-diff-v2-v3.txt](../../submission/evidence/cp5-diff-v2-v3.txt)): trường pinned khác duy nhất là `params`: `temperature 0.2 → 1.0`. Prompt, model, tools giữ nguyên.
- **Nguyên nhân gốc và chuỗi bằng chứng:**
  1. *Trường bị đổi:* `params.temperature` 0.2 → 1.0 (diff). Mục đích "câu trả lời tự nhiên hơn" chỉ liên quan tới `summary`, nhưng temperature áp cho cả output, kể cả các trường phân loại.
  2. *Biểu hiện trên ticket* (so `rel-f6b4c2a937-baseline` v2 với `-candidate` v3): 6 ticket từ đúng thành sai —
     - **T039** (trễ 6 ngày, gold `giao_tre/P1/true`): v2 đúng hoàn toàn, v3 trả `hang_hong/P2/true` — sai cả category lẫn priority.
     - **T021** (hàng vỡ 11.500.000 đ, gold P1): v2 `P1`, v3 `P3`.
     - **T012**: v2 `P1`, v3 `P3`; **T050** (câu hỏi chung): v2 `P3`, v3 `P2`; **T025**: escalate false → true; **T046**: escalate true → false.
     - Kiểu lỗi phân tán ngẫu nhiên ở mọi field, không theo một luật nào → đặc trưng của sampling nhiễu, không phải lỗi prompt hay tool.
     - Trace (lọc theo version `v3-f8bb74dd`, report [eval-v3-hotfix-traced.json](../../submission/reports/eval-v3-hotfix-traced.json)) đối chiếu với v2 (`v2-7b75892f`) trên cùng ticket: **T039** v3 `fc723ee39e0168cfbe73b62027ff5c86` vs v2 `52457a2f3bf92fc78224190911aa36de`; **T021** v3 `06a5d439f1a61d14869097ea1db5a1e6` vs v2 `21810ec6c89f6eb86e69c56a730b4c10`; **T050** v3 `f26ac36632c7c8226203fbc99e5693fd` vs v2 `143f0fb0a0afd1b84b236e605c3b705b`. Trên generation, `model_parameters.temperature` là `1.0` ở v3 và `0.2` ở v2, prompt/tool giống hệt — khớp với diff. Chi tiết (cột `temp=` lấy từ `modelParameters` của generation): [langfuse-traces.md](../../submission/evidence/langfuse-traces.md).
  3. *Check gate hỏng:* chỉ `score_drop = 0.1167 > 0.02` (90.0% → 78.3%; category 95→90%, priority 90→70%, escalate 85→75%). json_valid 0.95, tool_error 0, p95 ratio 1.00, cost ratio 1.00 đều đạt — temperature không làm chậm hay đắt hơn, nên chỉ check chất lượng tương đối mới thấy.
- **Nếu policy chỉ có ngưỡng tuyệt đối:** **không bắt được.** Hai ngưỡng tuyệt đối hiện có đều đạt (json_valid 0.95 ≥ 0.95, tool_error 0 ≤ 0.05). Kể cả thêm ngưỡng score tuyệt đối hợp lý như ≥ 75% thì v3 (78.3%) vẫn qua, và v3 còn cao hơn bản v1 (73.3%) từng chạy production. Chỉ so với baseline v2 mới thấy mất 11.7 điểm, gấp ~6 lần `score_drop_max` 0.02.
- **Override:** reason *"Sales yêu cầu lên hotfix tone CSKH ngay trong tối; chấp nhận rủi ro, theo dõi production và rollback nếu score tụt"*, ticket `INC-2612`, ghi trong audit `rel-5457720a60` (decision vẫn là `FAIL`, action `override-promoted` — audit không che việc gate đã fail).
  Override nên được kiểm soát: (1) chỉ các tên trong `allowed_overrides` của policy, bắt buộc reason + ticket (code đã raise `ValueError` và không ghi gì nếu thiếu); (2) cần người thứ hai duyệt, người đẩy bundle không tự override; (3) có thời hạn — tự động rollback hoặc cảnh báo nếu không có quyết định giữ lại trong N giờ; (4) sau override bắt buộc chạy eval production và mở post-mortem; (5) theo dõi số lần override theo thời gian, override thường xuyên là dấu hiệu policy hoặc quy trình sai.
- **Rollback:** `python src/run.py rollback --to-version 2 --reason "Production v3 tụt score 90.0% -> 78.3% (priority 90% -> 70%) sau override; quay về v2 đã qua gate" --ticket INC-2612`. Lệnh chạy **239 ms** ([cp5-rollback.txt](../../submission/evidence/cp5-rollback.txt)). Chỉ cần: version đích (v2) còn trong registry với digest khớp file, reason và ticket. Nhanh hơn rollback code vì không build, không deploy, không chạy lại eval: chỉ dời nhãn `production` sang một version bất biến đã từng qua gate (`rel-f69e791734`), và `label_history` trong registry giữ vết mọi lần dời nhãn.
- **Phòng ngừa:**
  - Bảo vệ nhánh `main`: bắt buộc check `eval-gate` xanh trước khi merge; người tạo PR không tự approve.
  - Thêm check theo từng field (ví dụ `priority_acc` drop ≤ 0.05) để thấy field nào tụt chứ không chỉ điểm trung bình.
  - Thêm ngưỡng tuyệt đối cho `params.temperature` trong review checklist (bundle phân loại nên ≤ 0.3); nếu cần summary "tự nhiên" thì tách thành bước/bundle riêng.
  - Sau mỗi override, tự động chạy eval production và cảnh báo nếu score_drop vượt ngưỡng.
- **PR có check `eval-gate` đỏ:** [PR #1](https://github.com/gauronaldo/K5-Track2-DAY26-NguyenHoang-2A202603447-LLMOps-AgentOps-Release-Observability/pull/1) (`release/v2` ← `hotfix/v3-colleague`, không merge), run [49121185496](https://github.com/gauronaldo/K5-Track2-DAY26-NguyenHoang-2A202603447-LLMOps-AgentOps-Release-Observability/actions/runs/49121185496): "Test công khai" success, "Eval gate cho các bundle trong PR" **failure** (gate FAIL, exit 1 — khớp log local [cp5-ci-hotfix.txt](../../submission/evidence/cp5-ci-hotfix.txt)). Ảnh: [cp5-pr-red.png](../../submission/evidence/cp5-pr-red.png), [cp5-actions-run.png](../../submission/evidence/cp5-actions-run.png) (annotation `Process completed with exit code 1`).

## 7. Bonus

- **B1 — Canary** ([tests/test_my_canary.py](../../tests/test_my_canary.py), 4 test, pass):
  - `test_ramp_up_never_moves_open_sessions`: 400 session mở ở 5%, tăng lên 25% rồi 50% — mọi session giữ cohort ban đầu. Nếu `assign` bốc thăm lại theo tỉ lệ hiện tại, các session có bucket trong [5, 50) chuyển từ stable sang canary và test fail.
  - `test_new_sessions_follow_current_percent`: session mới sau khi tăng tỉ lệ được gán theo luật `bucket < percent`.
  - `test_abort_drains_canary_and_routes_new_sessions_to_stable`: `abort()` trả danh sách session canary đã sắp xếp, session cũ giữ cohort (drain có kiểm soát), session mới — kể cả khi gọi `set_percent(100)` sau abort — đều đi stable.
  - `test_end_session_releases_assignment`: đóng ticket thì giải phóng assignment.
  - **Vì sao hash ổn định theo session_id vẫn chưa đủ:** hash cho bucket cố định, nhưng quyết định là `bucket < canary_percent`. Khi tỉ lệ tăng 5% → 25%, session có bucket 12 đang ở stable bỗng thành canary ở lượt kế tiếp — ticket đổi bundle giữa hội thoại. Phải lưu cohort lần đầu (sticky assignment) và chỉ áp tỉ lệ mới cho session mới.
- **B2 — Drift** ([b2-drift.txt](../../submission/evidence/b2-drift.txt), [eval-v2-peak.json](../../submission/reports/eval-v2-peak.json)):
  - PSI = **0.4950 → drift**. Lệch lớn nhất: `giao_tre` 35.0% → 57.5%, `hang_hong` 25.0% → 5.0% (mùa cao điểm chủ yếu là giao trễ).
  - Bundle v2 không đổi (`sha256:7b75892fe86d07b1`) nhưng trên peak: score 90.0% → **78.3%**, category 95% → 70%, priority 90% → 80%, json_valid 95% → 90%, escalate giữ 85%. Như vậy drift đầu vào **có** làm metric production tụt mà không có ai sửa bundle — score tụt đúng bằng mức hotfix lỗi ở CP5. Cũng vì thế gate phải so candidate và baseline trên **cùng** dataset version; so một report trên `ds-c50267f6ad` với report trên `ds-ebc26f303a` sẽ kết luận sai.
  - **Ngưỡng cảnh báo đề xuất:** tính PSI theo cửa sổ (ví dụ theo ngày) và chỉ tính khi cửa sổ đủ mẫu (≥ 200 ticket — với 20 ticket, mỗi ticket là 5 điểm %, PSI rất nhiễu). `0.1–0.2` → ghi nhận/watch; `> 0.2` liên tục 2 cửa sổ → cảnh báo. Chỉ page người trực khi drift đi kèm tụt chất lượng (score từ judge/feedback giảm > 2 điểm), còn drift đơn thuần thì mở ticket review dataset/baseline. Mùa cao điểm đã biết trước thì dùng baseline theo mùa để không báo động giả mỗi dịp lễ.

## 8. Khó khăn và cách xử lý

- **Lúc chạy CP2–CP5 chưa có key Langfuse.** Các lệnh `release`/`rollback` in `[trace] Chưa có key Langfuse trong .env -> chạy không gửi trace.` nên report `rel-*.json` có `trace_id = null` và registry không mirror sang Langfuse Prompt Management. Sau khi có key, tôi chạy lại `eval` có trace cho v1, v2, v3-hotfix vào file riêng `submission/reports/eval-*-traced.json` (log `submission/evidence/traced-eval-*.txt`). Metric trùng khớp hoàn toàn với report gốc (mock LLM deterministic), và `eval` không ghi audit nên audit log không bị lệch. Không chạy lại `release` để tránh thêm dòng audit trùng lặp.
- **Dùng OpenAI thay Gemini cho CP1.** Tôi dùng key OpenAI sẵn có. ADK hỗ trợ model ngoài Gemini qua `google.adk.models.lite_llm.LiteLlm`, nên tôi cài thêm `litellm` (chỉ trong venv, CI không chạy CP1) và thêm hàm `llm_model()` trong `part1_adk_tracing.py`: có `OPENAI_API_KEY` thì dùng `openai/<OPENAI_MODEL>` (mặc định `gpt-4o-mini`), không thì dùng Gemini như đề gốc. Để giữ nguyên các file không được sửa, `.env.example` và `requirements.txt` không đổi; cấu hình cần thêm vào `.env` là `OPENAI_API_KEY=...` và `OPENAI_MODEL=gpt-4o-mini`, cùng lệnh `pip install litellm`.
- **API đọc trace v3 của Langfuse đã bị gỡ.** `langfuse.api.trace.list()` trả `410 LANGFUSE_V3_API_REMOVED` (gỡ trên Langfuse Cloud từ 2026-11-16). Chuyển sang `GET /api/public/v2/observations?fields=core,basic&fromStartTime=...` rồi nhóm theo `traceId` để lấy trace id và cây span của CP1.
- **`pytest` lỗi `PermissionError: [WinError 5] Access is denied: '...\Temp\pytest-of-ADMIN'`** ở 3 test dùng `tmp_path`: do quyền thư mục temp trên máy, không phải lỗi code. Xử lý: `pytest -q --basetemp=<thư mục ghi được>` → 33/33 test pass.
- **In tiếng Việt ra console Windows** bị `UnicodeEncodeError` (cp1252) khi tự viết script đọc report: đặt `PYTHONIOENCODING=utf-8`.
- **Không chụp được giao diện Langfuse bằng trình duyệt headless** (trang cần đăng nhập): thay bằng bản xuất cây span/version/score qua API v2 observations + v3 scores ([langfuse-traces.md](../../submission/evidence/langfuse-traces.md)). Ảnh GitHub chụp bằng Chrome headless vì repo public.
- **PR không chạy check (Checks 0):** repo là fork nên GitHub Actions bị tắt mặc định; hai PR được tạo trước khi bật Actions nên không có run. Sau khi bật, đẩy một commit rỗng `ci: re-trigger eval-gate after enabling GitHub Actions` vào hai nhánh PR để phát sinh sự kiện `synchronize`.
- **Tổ chức PR theo đúng thứ tự** (PR v2 xanh trước khi promote, PR hotfix đỏ không merge): tách nhánh `feature/cp4-v2-candidate` (chỉ chứa v2.yaml), `release/v2` (kết quả release), `hotfix/v3-colleague` (chỉ chứa v3-hotfix.yaml, PR vào `release/v2` để workflow chỉ gate đúng một bundle).

## 9. Tự đánh giá

- **Điểm tự chấm:** C1 9/10, C2 14/15, C3 25/25, C4 19/20, C5 19/20, C6 8/10. Bonus: B1 5/5, B2 5/5. Trừ điểm ở chỗ bằng chứng Langfuse là bản xuất qua API thay vì ảnh chụp giao diện, và CP1 dùng OpenAI thay Gemini.
- **Điều học được nhiều nhất:** một bản "tệ hơn" vẫn có thể trông "đủ tốt". v3-hotfix 78.3% cao hơn v1 từng chạy production, và mọi check vận hành (latency, cost, JSON, tool) đều xanh — chỉ phép so với baseline đang chạy mới lộ ra mất 11.7 điểm. Thêm nữa, drift mùa cao điểm làm tụt đúng 11.7 điểm mà không ai đổi bundle, nên cần cả version gắn vào trace lẫn dataset version trong report mới phân biệt được "bundle lỗi" với "đầu vào đổi".

## 10. Tài liệu tham khảo

- Slide Day26 (§1–§5); Langfuse Cookbook "Observability for Google ADK"; tài liệu Langfuse Python SDK v4 (`propagate_attributes`, `create_trace_id`, `create_score`) và hướng dẫn migrate API v2 observations; mã nguồn `google.adk.workflow` (cú pháp edge `(START, a, b)`) và `google.adk.models.lite_llm` (LiteLLM cho OpenAI).
- Công cụ AI: Claude (Claude Code) — tra cứu API Google ADK/Langfuse, gợi ý một số ca biên cho test và rà soát trình bày báo cáo.
