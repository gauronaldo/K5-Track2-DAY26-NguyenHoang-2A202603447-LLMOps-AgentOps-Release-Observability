# Bằng chứng trace Langfuse (xuất qua API)

Nguồn: `https://cloud.langfuse.com` · `GET /api/public/v2/observations` và `GET /api/public/v3/scores`. Sinh bằng `python scratch/export_langfuse_traces.py`.

## CP1 — Google ADK (OpenAI gpt-4o-mini qua LiteLLM)

### Example 1 — tool call (run())

- trace id: `919aec008626b9bf03232452d1b86373`
- score: —

- CHAIN `invocation [hello_app]`
  - AGENT `agent_run [hello_agent]`
    - GENERATION `call_llm` (tokens=input:83/input_cached_tokens:0/output:11/total:94)
    - TOOL `say_hello`
    - GENERATION `call_llm` (tokens=input:115/input_cached_tokens:0/output:7/total:122)

### Example 2 — hello-agent-request (run_async)

- trace id: `0e5fa385c392197376035c612cadaf3e`
- score: —
- attributes: `{"example": "named-trace", "attributes.langfuse.trace.tags": ["google-adk", "cookbook"]}`

- CHAIN `invocation [hello_app]`
  - AGENT `agent_run [hello_agent]`
    - GENERATION `call_llm` (tokens=input:83/input_cached_tokens:0/output:11/total:94)
    - TOOL `say_hello`
    - GENERATION `call_llm` (tokens=input:115/input_cached_tokens:0/output:7/total:122)

### Example 3 — research-pipeline

- trace id: `dd64fb3aac09ad97d7931818db9d0117`
- score: —
- attributes: `{"attributes.langfuse.trace.tags": ["google-adk", "multi-agent"]}`

- CHAIN `invocation [hello_app]`
  - CHAIN `invoke_workflow research_pipeline`
    - AGENT `agent_run [researcher]`
      - GENERATION `call_llm` (tokens=input:30/input_cached_tokens:0/output:65/total:95)
    - AGENT `agent_run [writer]`
      - GENERATION `call_llm` (tokens=input:149/input_cached_tokens:0/output:33/total:182)

### Example 4 — adk-request + user-feedback score

- trace id: `aa3ece58a015fdd7229a394ff1608eef`
- score: user-feedback=1

- SPAN `adk-request`
  - CHAIN `invocation [hello_app]`
    - AGENT `agent_run [hello_agent]`
      - GENERATION `call_llm` (tokens=input:83/input_cached_tokens:0/output:11/total:94)
      - TOOL `say_hello`
      - GENERATION `call_llm` (tokens=input:115/input_cached_tokens:0/output:7/total:122)

## CP2/CP4/CP5 — trace eval theo version bundle

| Bundle | version | Ticket | trace id | output | score |
|---|---|---|---|---|---|
| v1 (temp=0.2) | `v1-417e8368` | T012 | `50084cac6970e616c6bd42094c0484f3` | `hang_hong/P3/False` | field_accuracy=0.3333333333333333, json_valid=1 |
| v1 (temp=0.2) | `v1-417e8368` | T021 | `3e0a88adbef912a91f5306abc59d053d` | `hang_hong/P3/True` | field_accuracy=0.6666666666666666, json_valid=1 |
| v1 (temp=0.2) | `v1-417e8368` | T039 | `33bf92657e2233d0977ec4055af3250f` | `giao_tre/P2/True` | json_valid=1, field_accuracy=0.6666666666666666 |
| v1 (temp=0.2) | `v1-417e8368` | T050 | `dca3c08c261ba7949298a307429df093` | `khac/P2/False` | json_valid=1, field_accuracy=0.6666666666666666 |
| v2 (temp=0.2) | `v2-7b75892f` | T012 | `04387942a7e1421bfba3d8ce936520ad` | `hang_hong/P1/False` | json_valid=1, field_accuracy=0.6666666666666666 |
| v2 (temp=0.2) | `v2-7b75892f` | T021 | `21810ec6c89f6eb86e69c56a730b4c10` | `hang_hong/P1/True` | field_accuracy=1, json_valid=1 |
| v2 (temp=0.2) | `v2-7b75892f` | T039 | `52457a2f3bf92fc78224190911aa36de` | `giao_tre/P1/True` | json_valid=1, field_accuracy=1 |
| v2 (temp=0.2) | `v2-7b75892f` | T050 | `143f0fb0a0afd1b84b236e605c3b705b` | `khac/P3/False` | field_accuracy=1, json_valid=1 |
| v3-hotfix (temp=1.0) | `v3-f8bb74dd` | T012 | `13f6dce4e2d48303a14d12c1434d8238` | `hang_hong/P3/False` | field_accuracy=0.3333333333333333, json_valid=1 |
| v3-hotfix (temp=1.0) | `v3-f8bb74dd` | T021 | `06a5d439f1a61d14869097ea1db5a1e6` | `hang_hong/P3/True` | field_accuracy=0.6666666666666666, json_valid=1 |
| v3-hotfix (temp=1.0) | `v3-f8bb74dd` | T039 | `fc723ee39e0168cfbe73b62027ff5c86` | `hang_hong/P2/True` | json_valid=1, field_accuracy=0.3333333333333333 |
| v3-hotfix (temp=1.0) | `v3-f8bb74dd` | T050 | `f26ac36632c7c8226203fbc99e5693fd` | `khac/P2/False` | json_valid=1, field_accuracy=0.6666666666666666 |
