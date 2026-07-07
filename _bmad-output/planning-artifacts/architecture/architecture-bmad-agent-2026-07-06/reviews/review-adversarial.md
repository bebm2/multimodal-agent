---
lens: adversarial
verdict: fail
top_findings: 5
---

# Review — adversarial lens

## Pairs found

- **Pair:** `service/session_historian.py` vs `agents/nodes.py`
- **Both obey:** AD-10, AD-15
- **Yet build incompatibly because:** the agent node never calls `SessionRepository.append_message` (honoring AD-10) but persists its own message reconstruction inside the LangGraph checkpoint; the Service historian reloads context from the `messages` table, so on `Command(resume=...)` the graph resumes from checkpoint state while the service reconstructs from DB — the two histories diverge.
- **Severity:** critical
- **Fix:** New AD: "LangGraph checkpoint state must be derived from the `messages` table; graph resume must reload conversation context via `SessionRepository`, and any checkpoint message list must be reconciled with DB before the next node runs."

- **Pair:** `service/session_historian.py` vs `agents/nodes.py` (clarification resume)
- **Both obey:** AD-13, AD-15
- **Yet build incompatibly because:** AD-15 only says `Command(resume=user_reply)` without constraining the payload shape; one implementer passes the raw user string, while the clarifier node expects a dict such as `{"answer": str, "image_id": UUID | None}`; the graph crashes or misinterprets the reply on resume.
- **Severity:** critical
- **Fix:** Tighten AD-15: define a `ResumePayload` Pydantic model with exact fields and require both the Service layer and the LangGraph clarifier node to construct/parse that model.

- **Pair:** `schema/messages.py` vs `storage/session_repo.py` / `service/routes.py`
- **Both obey:** AD-11
- **Yet build incompatibly because:** AD-11 lists content subtypes and fields but does not pin the union discriminator tag name, the `role` column values that map to each subtype, or whether a single user turn containing text plus an image is one row or two; one unit uses `type` as the tag and splits into two messages, another uses `kind` and keeps them in one row, so context reconstruction fails.
- **Severity:** high
- **Fix:** Tighten AD-11: discriminator tag must be `type`; `role` must be `user`/`assistant`/`system`; a user turn with both text and image must be represented as two distinct `messages` rows.

- **Pair:** `normalizer/normalizer.py` vs `agents/nodes.py` / `rules/engine.py`
- **Both obey:** AD-9, AD-14
- **Yet build incompatibly because:** AD-14 names two entry functions but does not mandate a single status/confidence policy across both; `normalize_ocr_result` marks missing confidence as `pending_confirmation`, while `normalize_llm_vision_result` marks missing confidence as `confirmed` because "the LLM already reasoned over the image", reintroducing the exact bias AD-14 tries to prevent.
- **Severity:** high
- **Fix:** Tighten AD-14: both entry functions must call a shared internal `_to_extracted_result(raw, provenance)` helper that applies identical rules for `status` and `confidence`; unit tests must cover both OCR and vision missing-field paths.

- **Pair:** `core/context.py` vs `mcp/client.py` / `service/routes.py` / `agents/nodes.py`
- **Both obey:** AD-12, AD-16
- **Yet build incompatibly because:** RequestContext fields are listed but their optionality and default semantics are not constrained; the Service route constructs `RequestContext(image_id=None)` for text-only clarification replies while an agent node assumes `image_id` is always present; the MCP client accepts the context but does not forward `trace_id`/`session_id` to the MCP server, so tool-side logs cannot correlate with service logs.
- **Severity:** high
- **Fix:** Tighten AD-16: define `RequestContext` as a Pydantic model with explicit `Optional` defaults; require every `MCPClient.invoke` to include the context in MCP request metadata; add a contract test that asserts contextvars are not used across LangGraph/MCP boundaries.

## Operational envelope gap

The spine is **silent** on the operational dimension. It does not decide, defer, or ask the operational envelope for:

- Deployment topology (single container vs multi-worker vs k8s).
- Environment separation (dev/staging/prod) and configuration propagation.
- Infrastructure provider for PostgreSQL, object storage, or compute.
- Monitoring, observability, and alerting stack.
- Backup, retention, and disaster recovery of `image_storage_root`.
- MCP server deployment model and network placement (sidecar, internal service, external host) and its authentication/authorization.

Open Questions 1–3 touch on some of these, but no Deferred item or AD resolves them. Mark as operational-envelope gap to be closed in the next planning pass.

## Returned summary

```json
{
  "verdict": "fail",
  "top_findings": [
    "LangGraph checkpoint vs messages table: double ownership of conversation state on resume.",
    "Clarification resume payload shape is unconstrained; raw string vs dict mismatch.",
    "MessageContent union lacks discriminator tag, role mapping, and multi-part message rules.",
    "Normalizer OCR and vision entry points can apply inconsistent status/confidence policies.",
    "RequestContext field optionality and MCP metadata forwarding are not constrained."
  ],
  "review_file": "reviews/review-adversarial.md"
}
```
