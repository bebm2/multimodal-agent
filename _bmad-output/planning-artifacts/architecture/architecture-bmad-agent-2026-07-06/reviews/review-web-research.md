---
lens: web-research
verdict: pass-with-issues
top_findings: 4
---

# Review — web-research lens

## Summary

All named technologies in the spine still exist and remain suitable for the MVP. The core API patterns the spine commits to (`interrupt()` / `Command(resume=...)`, Streamlit chat UI, FastAPI service, Pydantic discriminated unions, MCP `mcp` package) are verified current against live PyPI and the upstream `JoshuaC215/agent-service-toolkit` `pyproject.toml`. Four corrections / clarifications are needed before Epic 1 Story 1 locks the lockfile.

## Findings (critical/high first)

- **[high] pgvector extension version line is understated** — spine says "pgvector 0.7+" (line 177, 193); upstream `vector.control` default_version is `0.8.4` (released 2026-06-30) with `0.8.5` in unreleased. Plan on `0.8.x`.
  - Suggested action: autofix (bump stack entry to `pgvector >= 0.8.0`; update Story 2 verification SQL).

- **[high] asyncpg is NOT a dependency of agent-service-toolkit** — spine defers "SQLAlchemy / asyncpg" to "由 toolkit 或项目自选 [VERIFY AT SETUP]" (line 178, 194). Verified: toolkit `pyproject.toml` pins `psycopg[binary,pool] ~=3.3.4` and `langgraph-checkpoint-postgres ~=3.1.0` for Postgres; asyncpg is absent. Either adopt the toolkit's psycopg lineage, or consciously add asyncpg as a new dep.
  - Suggested action: discuss (decide psycopg vs asyncpg in Story 1; update OQ-5).

- **[medium] MCP Python SDK has been renamed; only `mcp` exists on PyPI** — spine hedges with "`mcp` 官方 SDK（或 `mcp-python-sdk`） [VERIFY AT SETUP]" (line 179, 195, OQ-6). Verified: `mcp` on PyPI is `1.28.1`, summary "Model Context Protocol SDK". `mcp-python-sdk` is not a published PyPI package.
  - Suggested action: autofix (lock to `mcp` >= 1.28; close OQ-6).

- **[medium] toolkit default Streamlit UI does not include image upload** — spine (line 22, OQ-4) assumes "Streamlit 前端" can be extended for image upload but `st.file_uploader` is not used in upstream `src/streamlit_app.py`. The toolkit ships a text/voice-only chat client; multimodal upload is a genuine net-new component.
  - Suggested action: discuss (no autofix; OQ-4 already flags this; budget for new UI work in Epic 1).

- **[low] LangGraph API signatures the spine commits to are current** — `interrupt(question)` and `Command(resume=...)` are confirmed as the current LangGraph v1.x API: toolkit README explicitly lists "human in the loop with `interrupt()`, flow control with `Command`" among "latest LangGraph v1.0 features", and `service.py` imports `from langgraph.types import Command, Interrupt`. AD-13 / AD-15 do not need rewording.
  - Suggested action: ignore (validated, no change).

- **[low] Pydantic >=2.x is fine; current is 2.13.4** — spine says "Pydantic >=2.x" (line 175). PyPI latest is `2.13.4`. Toolkit pins `pydantic ~=2.13.4`. Confirmed current; AD-11 discriminated-union pattern still the supported way.
  - Suggested action: ignore.

- **[low] uv and Python bounds are compatible with toolkit** — toolkit uses `uv` 0.11.26 in its install snippet and declares `requires-python = ">=3.12,<3.15"`. Spine requires "Python >=3.13" (line 170), which is within the toolkit's range; uv as package manager is confirmed appropriate.
  - Suggested action: ignore.

- **[low] Toolkit FastAPI / Streamlit pins are fresher than spine's "[VERIFY AT SETUP]"** — toolkit ships `fastapi ~=0.138.2` and `streamlit ~=1.58.0`; spine still says "由 agent-service-toolkit 锁定 [VERIFY AT SETUP]". These are stable long-term APIs (`st.chat_input`, `st.file_uploader`); no breaking changes anticipated.
  - Suggested action: ignore (Story 1 will resolve via lockfile).

## Confidence notes

Checks actually performed (via PyPI JSON API and GitHub contents API, not WebSearch/WebFetch which were both blocked in this environment): latest pgvector extension version pulled from `vector.control` and `CHANGELOG.md`; latest `mcp` package version from PyPI (`1.28.1`); `mcp-python-sdk` confirmed not to exist as a PyPI project; agent-service-toolkit `pyproject.toml`, `service.py`, and `streamlit_app.py` contents fetched live from `main`; LangGraph `interrupt`/`Command` usage confirmed via the toolkit's own `service.py` import (`from langgraph.types import Command, Interrupt`) and README claim of LangGraph v1.0. PyPI queries also returned concrete latest versions for `langgraph` (`1.2.7`), `fastapi` (`0.139.0` standalone; toolkit pins `~=0.138.2`), `streamlit` (`1.58.0`), `pydantic` (`2.13.4`), `sqlalchemy` (`2.0.51`), `asyncpg` (`0.31.0`), `uv` (`0.11.26`). Assumed without direct verification: that `st.chat_input` / `st.file_uploader` API signatures are unchanged in Streamlit `1.58.0` — these APIs have been stable for years and the toolkit relies on the surrounding chat UI primitives, so this is low risk.