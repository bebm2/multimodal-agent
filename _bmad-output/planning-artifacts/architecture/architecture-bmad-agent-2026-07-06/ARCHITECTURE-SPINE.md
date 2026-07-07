---
name: "bmad-agent 多模态智能体"
type: architecture-spine
purpose: build-substrate
altitude: feature
paradigm: "layered agent service with rule-short-circuit, MCP tool bridge, and explicit context propagation"
scope: "MVP：基于 agent-service-toolkit 深度二次开发，支持图片上传、规则/LLM 意图路由、OCR MCP、结构化 JSON 输出、多轮澄清、会话持久化。"
status: final
created: "2026-07-06"
updated: "2026-07-06T18:30"
binds: ["FR-1..FR-19", "SM-1..SM-5"]
sources: ["../briefs/brief-bmad-agent-2026-07-06/brief.md", "../prds/prd-bmad-agent-2026-07-06/prd.md"]
companions: []
---

# Architecture Spine — bmad-agent 多模态智能体

## Design Paradigm

**分层 Agent 服务 + 规则短路 + MCP 工具桥接 + 显式上下文传播**

- **Web / UI 层**：复用 agent-service-toolkit 的 Streamlit 前端与 FastAPI Service，新增多模态消息渲染与 JSON 结果展示。
- **编排层（LangGraph）**：只负责“未被规则短路”的长尾路径：意图不明确时的 LLM 兜底分类、多轮澄清、字段抽取。
- **规则层（RuleEngine）**：LangGraph 外的独立模块，先对请求做确定性匹配；命中则直接走模板化 OCR → JSON，不进入 LangGraph。
- **归一化层（Result Normalizer）**：位于工具/LLM 输出与系统其余部分之间，把所有结果统一为 `ExtractedResult`。
- **工具层（MCP Client + Tools）**：通过 MCP Client 连接 `hehe ocr` 等 MCP Server；LLM 兜底时如需视觉理解，调用 LLM 原生 vision 能力作为内部回退。
- **数据层**：PG + pgvector 存会话与消息；本地文件系统存图片二进制。

目录映射（seed）：

```text
src/
  service/            # FastAPI service，继承/扩展 agent-service-toolkit；唯一 Session Historian
  agents/             # LangGraph agent graphs + nodes
  rules/              # RuleEngine + YAML loader + hot-reload
  mcp/                # MCP Client、Server discovery、Tool bridge
  normalizer/         # Result Normalizer：工具/LLM 输出 → ExtractedResult
  storage/            # Session repository、Image file store
  schema/             # Pydantic schemas for messages, results, rules, context
  core/               # Settings, LLM registry, configurable providers, RequestContext
  streamlit_app.py    # 复用/扩展的 UI
```

## Invariants & Rules

### AD-1 — RuleEngine 在 LangGraph 外部先行短路

- **Binds:** FR-4, FR-5, FR-10, FR-11, SM-1, SM-2
- **Prevents:** 把规则匹配做成 LangGraph 节点，导致每条请求都携带完整 prompt/token 进入 LLM，增加成本与延迟。
- **Rule:** 每个用户请求必须先经过 `RuleEngine.match(ctx, image_id, text)`；仅在规则未命中或置信度低于阈值时才进入 LangGraph Agent。

### AD-2 — MCP 是外部能力的唯一接入协议；LLM 原生 vision 为 Agent 内部回退例外

- **Binds:** FR-8, FR-9, FR-19
- **Prevents:** OCR 工具以特殊硬编码 HTTP 客户端实现，其他能力后续无法平等接入。
- **Rule:** 所有外部能力（OCR、未来的生图/生视频）必须通过 MCP Client 暴露为 tool；Agent 的 tool list 由 MCP discovery 生成。当 OCR MCP 调用失败且配置开启回退时，Agent 可直接调用 LLM 原生 vision 能力作为内部回退，该路径不经过 MCP。

### AD-3 — LLM Provider 通过统一接口配置化

- **Binds:** FR-6, FR-9, FR-11
- **Prevents:** 代码中散落 OpenAI/Anthropic/本地模型等不同客户端，切换模型时到处改动。
- **Rule:** `core/llm.py` 提供统一 `get_llm(config)` 工厂；模型配置（provider, model, base_url, api_key, temperature）集中在 `settings.yaml` 或环境变量；新增 provider 只需扩展工厂，不污染 Agent graph。

### AD-4 — 图片二进制与会话元数据分离存储

- **Binds:** FR-1, FR-3, FR-15, FR-16
- **Prevents:** 图片直接写入 PG 导致表膨胀、备份困难、会话查询变慢。
- **Rule:** PG 只保存图片的 `image_id`、`storage_path`、`mime_type`、`created_at`；二进制文件按 `{image_storage_root}/{session_id}/{image_id}.{ext}` 存于本地文件系统；文件系统为唯一可信来源，DB 路径不可用时视为该图片不可用。

### AD-5 — 会话表统一承载消息、图片引用与澄清上下文

- **Binds:** FR-15, FR-16, FR-17, FR-18
- **Prevents:** 多轮澄清、图片上传、文本消息分表存储，导致上下文拼接逻辑碎片化。
- **Rule:** 设计单一 `messages` 表，每行代表一个消息/事件，结构由 `MessageContent` discriminated union 强制约束；LangGraph 与 RuleEngine 都读取同一份消息序列重建上下文。

### AD-6 — 输出 JSON Schema 由架构层统一约定

- **Binds:** FR-10, FR-11, FR-13
- **Prevents:** 规则模板输出与 LLM 兜底输出字段命名、类型、状态标记不一致，下游无法统一消费。
- **Rule:** 所有结构化输出必须遵循 `ExtractedResult` Pydantic Schema：`{ intent: str, summary: str, fields: [{key, value, status, confidence}], metadata: {...} }`；`status` 仅允许 `confirmed` / `pending_confirmation`；`confidence` 必须为 `[0,1]` 浮点数。

### AD-7 — YAML 规则热重载由 RuleEngine 负责，不依赖服务重启

- **Binds:** FR-4
- **Prevents:** 规则文件修改后必须重启 FastAPI 服务才能生效。
- **Rule:** RuleEngine 维护内存规则缓存 + 文件 mtime/哈希校验；每次请求前若检测到文件变化则重新加载；加载失败时保留上一次有效规则并记录错误日志。

### AD-8 — 本地内存模式与 PG 向量模式通过同一 Repository 接口切换

- **Binds:** FR-15, FR-18, FR-19
- **Prevents:** 会话存储切换导致业务代码分叉，每种模式写一遍上下文查询逻辑。
- **Rule:** `storage/session.py` 定义 `SessionRepository` 抽象；`InMemorySessionRepository` 与 `PostgresSessionRepository` 为两种实现；启动时根据配置注入唯一实现；模式切换时旧会话不迁移、直接清理。

### AD-9 — Result Normalizer 是所有工具/LLM 输出的唯一归一化层

- **Binds:** FR-8, FR-9, FR-10, FR-11, FR-13
- **Prevents:** OCR 工具、LLM vision、LLM 兜底抽取各自输出不同形状，下游拼接时字段语义混乱。
- **Rule:** RuleEngine 的 Template Extractor 和 LangGraph 的 Extractor node 都必须将原始输出交给 `normalizer/` 模块，由后者转换为 `ExtractedResult`；系统内部只允许 `ExtractedResult` 在模块间传递。

### AD-10 — Service 层是唯一 Session Historian

- **Binds:** FR-12, FR-14, FR-15, FR-16, FR-17, FR-18
- **Prevents:** RuleEngine 和 LangGraph 节点各自写入 messages，导致重复、遗漏、事务边界不一致。
- **Rule:** 只有 `src/service/` 中的请求处理函数可以调用 `SessionRepository.append_message()`；RuleEngine 和 LangGraph 节点返回不可变的 `ExtractedResult` 或 `ClarificationRequest` 对象，由 Service 层写入会话。

### AD-11 — messages.content 必须是 Pydantic discriminated union

- **Binds:** AD-5, FR-15, FR-16
- **Prevents:** 不同团队自由构造 JSONB content，导致会话无法恢复、上下文解析失败。
- **Rule:** `schema/messages.py` 定义 `MessageContent` 为 Pydantic discriminated union，**discriminator tag 固定为字段名 `type`**；`role` 字段值仅允许 `user` / `assistant` / `system`；任何写入 `messages` 的数据必须通过该模型校验。**用户单次回合若同时包含文本与图片，必须拆为两行 messages（一行 `UserTextContent`、一行 `UserImageContent`），不得合并为单行。**

**字段契约（参考；具体实现以 `schema/messages.py` 为准）：**

| 类型 | 必填字段 | 可选字段 | 备注 |
| --- | --- | --- | --- |
| `UserTextContent` | `text: str` | — | 用户纯文本输入；可与图片消息同消息或独立消息 |
| `UserImageContent` | `image_id: UUID`, `storage_path: str`, `mime_type: str` | `width: int`, `height: int`, `size_bytes: int` | 二进制仅存文件系统；DB 不存图 |
| `AssistantTextContent` | `text: str` | — | 摘要、澄清问题等非结构化文本 |
| `AssistantResultContent` | `result: ExtractedResult` | — | 严格遵循 AD-6 Schema |
| `AssistantClarificationContent` | `question: str`, `options: list[str]` | `context_image_id: UUID` | 触发 AD-13 / AD-15 |
| `SystemEventContent` | `event: str`, `payload: dict` | — | 模式切换、规则重载、错误事件 |

### AD-12 — RequestContext 为跨层上下文的唯一权威载体  **[SUPERSEDED by AD-16 — 保留作为概念载体；Rule 文本已被 AD-16 收紧]**

- **Binds:** AD-1, AD-9, AD-10, FR-1, FR-8, FR-15
- **Prevents:** `contextvars` 在 LangGraph 子任务、MCP 远程调用中丢失，导致日志/追踪/审计错乱。
- **Rule (legacy, see AD-16 for binding rule):** 定义 `core/context.py` 中的 `RequestContext`（session_id, image_id, trace_id, user_id）；RuleEngine.match、LangGraph nodes、MCP registry、SessionRepository 的公共方法必须显式接收或携带该上下文；`contextvars` 仅允许作为只读镜像初始化，不得跨 LangGraph/MCP 边界单独使用。

- **Binds:** AD-1, AD-9, AD-10, FR-1, FR-8, FR-15
- **Prevents:** `contextvars` 在 LangGraph 子任务、MCP 远程调用中丢失，导致日志/追踪/审计错乱。
- **Rule:** 定义 `core/context.py` 中的 `RequestContext`（session_id, image_id, trace_id, user_id）；RuleEngine.match、LangGraph nodes、MCP registry、SessionRepository 的公共方法必须显式接收或携带该上下文；`contextvars` 仅允许作为只读镜像初始化，不得跨 LangGraph/MCP 边界单独使用。

### AD-13 — 多轮澄清通过 LangGraph interrupt + Command 实现

- **Binds:** FR-7, FR-17, FR-18
- **Prevents:** Service 层与 LangGraph 各自管理澄清状态，导致回环逻辑分叉。
- **Rule:** 当意图不明时，LangGraph 调用 `interrupt(clarification_question)` 暂停 graph；Service 层把用户回复包装为 `Command(resume=...)` 重新注入 graph；澄清历史作为 `messages` 中的 `AssistantClarificationContent` 与 `UserTextContent` 保存。

### AD-14 — Result Normalizer 同时接受 OCR 与 LLM vision 两种入口

- **Binds:** AD-2, AD-9, FR-8, FR-9, FR-10, FR-11
- **Prevents:** OCR 路径与视觉回退路径输出形状不一致，下游拼接时字段 status / confidence 语义混乱；尤其防止“LLM vision 永远返回 confirmed”的偏差。
- **Rule:** `normalizer/normalizer.py` 必须提供 `normalize_ocr_result(raw_ocr, rule_template)` 与 `normalize_llm_vision_result(raw_vision, intent_guess)` 两个入口；两者**必须复用内部 `_to_extracted_result(raw, provenance) -> ExtractedResult` helper**，以统一 `status` / `confidence` 策略（字段缺失 → `pending_confirmation`，不得因入口是 LLM vision 而推断为 `confirmed`）；provenance 入参标识入口来源（`ocr` / `vision`）以便审计追溯。单元测试必须分别覆盖 OCR 与 vision 路径下的字段缺失与 confidence 缺失用例。

### AD-15 — Session Historian ↔ LangGraph interrupt/Command 序列

- **Binds:** AD-5, AD-10, AD-13, FR-7, FR-17, FR-18
- **Prevents:** Service 层与 LangGraph 各自管理澄清状态，导致回环逻辑分叉、checkpoint 与 messages 表不一致、resume 时丢消息。
- **Rule:** 当意图不明时，LangGraph 节点调用 `interrupt(clarification_question)` 暂停；Service 层收到 `ClarificationRequest` 时立即通过 `SessionRepository.append_message()` 写入 `AssistantClarificationContent`，收到用户回复后写入 `UserTextContent`；随后 Service 层**构造 `Command(resume=ResumePayload(...))` 重新注入 graph**。`ResumePayload` 必须为 Pydantic 模型，字段固定为 `{ answer: str, image_id: UUID | None, intent_hint: str | None }`；Service 层（构造侧）与 LangGraph clarifier 节点（解析侧）共用同一模型，禁止以裸字符串 / 裸 dict 透传。LangGraph checkpoint 仅用于运行期状态，不替代 messages 表。

### AD-16 — RequestContext 跨层显式传递

- **Binds:** AD-1, AD-9, AD-10, AD-12, AD-15, FR-1, FR-8, FR-15
- **Prevents:** 在 LangGraph 子任务、asyncpg 连接、MCP 远程调用等场景中 `contextvars` 丢失或错位，导致 trace_id / session_id / image_id 串台，日志与审计不可信。
- **Rule:** `RequestContext` **必须定义为 Pydantic 模型**（`core/context.py`），字段 `{ session_id: UUID, image_id: UUID | None = None, trace_id: UUID, user_id: str | None = None }`；**所有字段必须有显式 `Optional` 默认**（除 `session_id` 与 `trace_id` 强制必填）。`RequestContext` 必须作为第一个参数显式传入 `RuleEngine.match`、`LangGraph` 节点函数、`MCPClient.invoke`、`SessionRepository` 公共方法；`MCPClient.invoke` 调用 MCP Server 时**必须将 `RequestContext` 序列化后写入 MCP request metadata 字段**（`metadata.session_id` / `metadata.trace_id` / `metadata.image_id` / `metadata.user_id`），以便 MCP Server 侧日志与远端审计可与服务侧对齐。`contextvars` 仅用于请求入口初始化只读镜像，不得跨 LangGraph / MCP 边界单独使用。**contract test（CI 必跑）** 断言：跨 LangGraph / MCP 边界的函数签名不接受 `contextvars`、且不依赖运行时隐式获取 `RequestContext`；任何新增跨层公共方法必须接受 `RequestContext` 参数，否则视为违反 invariant。

### AD-17 — LangGraph checkpoint 与 messages 表单一权威来源

- **Binds:** AD-5, AD-10, AD-13, AD-15, FR-15, FR-16
- **Prevents:** LangGraph checkpoint 与 `messages` 表各自拥有对话历史；resume 时两者分歧导致上下文错位、丢消息、重复写入。
- **Rule:** LangGraph graph state 必须**派生自 `messages` 表**；`Command(resume=...)` 注入前，Service 层必须调用 `SessionRepository.load_messages(ctx, session_id)` 重新加载并对账 graph 当前 message list 与 DB（缺失行补齐、多余行记录告警）。LangGraph checkpoint（`langgraph-checkpoint-postgres`）**仅承载运行期 ephemeral 状态**（当前节点位置、待 resume payload 等），**不替代 `messages` 表作为长期历史**；checkpoint serializer 不得将完整 messages 列表持久化进 checkpoint blob。

### AD-18 — image_storage_root 必须具备备份与恢复能力

- **Binds:** AD-4, FR-1, FR-3, FR-15
- **Prevents:** 磁盘故障 / 容器重建导致图片二进制不可逆丢失；DB 中残留 `storage_path` 但实际文件不存在，形成"幽灵引用"。
- **Rule:** `image_storage_root` 路径必须在配置层声明为"图片可信源"；生产部署必须配置**日级备份**、**保留周期 ≥ 30 天**、**季度恢复演练**。`image_store.read(ctx, image_id)` **读时必须校验文件存在**（fs stat），缺失时按 AD-4 收敛规则视为"图片不可用"，返回结构化错误（`IMAGE_UNAVAILABLE`）并向 messages 写入 `SystemEventContent(event="image_unavailable")` 记录事故；**不得静默回退到占位图**。

### AD-19 — InMemory 模式单进程守卫

- **Binds:** AD-8, FR-18
- **Prevents:** 多 Worker 部署下 InMemory 模式各进程持有独立会话副本，scale-down 或重启时静默丢会话；生产事故。
- **Rule:** `InMemorySessionRepository` 启动时必须检测 worker 数量（uvicorn `--workers` / gunicorn workers / k8s `replicas`）：

  1. `worker_count == 1`：允许启动，启动日志输出 `INFO session_mode=memory single_process=true`。
  2. `worker_count > 1`：**拒绝启动**，抛出 `RuntimeError("InMemorySessionRepository 不支持多 Worker 部署；请切换 SESSION_MODE=postgres")`；启动日志输出 `WARNING session_mode=memory workers=N refuse_to_start=true`。

  多 Worker 部署**必须使用 `PostgresSessionRepository`**；配置层在 `SESSION_MODE=memory` 与 worker count > 1 共存时视为**启动错误**而非可降级运行。


## Consistency Conventions

| Concern | Convention |
| --- | --- |
| 命名 | 模块/包全小写 snake_case；Pydantic 模型 CamelCase；配置键 kebab-case；环境变量大写 + 下划线。 |
| 消息 ID | UUID v4，小写带连字符字符串，全系统统一。 |
| 时间戳 | UTC `datetime`，ISO 8601 字符串对外暴露；数据库用 `timestamptz`。 |
| 错误信封 | `{ "error_code": "UPPER_SNAKE", "message": "human readable", "detail": {...} }` |
| 图片路径 | 本地文件系统：`{image_storage_root}/{session_id}/{image_id}.{ext}`；`{image_storage_root}` 由配置指定；`{session_id}` 与 `{image_id}` 均为小写 UUID 字符串。（注：此处花括号为有意模板表达式，非未填充占位符。） |
| 配置优先级 | 环境变量 > `.env` / `.yaml` 配置文件 > 代码默认值。 |
| 日志 | 统一使用 `structlog` 或标准 logging；请求级上下文通过 `contextvars` 传递 `session_id`、`image_id`，但仅作只读镜像。 |
| Confidence | 所有 `confidence` 字段归一化为 `[0,1]` 浮点数；OCR 原始百分比需除以 100。 |

## Stack

| Name | Version / Note |
| --- | --- |
| Python | >=3.13（项目已设定） |
| agent-service-toolkit | 基于主分支二次开发 [VERIFY AT SETUP: 克隆时核对最新 commit 与 pyproject.toml] |
| LangGraph | 由 agent-service-toolkit 锁定 [VERIFY AT SETUP] |
| FastAPI | 由 agent-service-toolkit 锁定 [VERIFY AT SETUP] |
| Streamlit | 由 agent-service-toolkit 锁定 [VERIFY AT SETUP] |
| Pydantic | >=2.x（上游 2.13.4，2026-07） |
| PostgreSQL | 15+，需启用 pgvector 扩展 |
| pgvector | >= 0.8.0（上游 0.8.4，2026-06-30；`SELECT extversion FROM pg_extension` 校验） |
| psycopg[binary,pool] | ~=3.3.4（继承自 agent-service-toolkit 主分支 `pyproject.toml`） |
| langgraph-checkpoint-postgres | ~=3.1.0（继承自 toolkit，配合 psycopg 持久化 LangGraph checkpoint） |
| MCP Python SDK | `mcp`（PyPI 官方包，>=1.28.1）；`mcp-python-sdk` 不存在，OQ-6 关闭 |
| uv | 包管理 |

### Stack 验证清单

| 组件 | 当前状态 | 验证方式 | 责任人 / 时机 |
| --- | --- | --- | --- |
| Python | ≥3.13（项目已设定） | pyproject.toml `requires-python` 校验 | Epic 1 Story 1 |
| agent-service-toolkit | 主分支最新 commit | 克隆后核对 commit + pyproject.toml | Epic 1 Story 1 |
| LangGraph | 由 toolkit 锁定 | `pip show langgraph` + lock | Epic 1 Story 1 |
| FastAPI | 由 toolkit 锁定 | `pip show fastapi` + lock | Epic 1 Story 1 |
| Streamlit | 由 toolkit 锁定 | `pip show streamlit` + lock | Epic 1 Story 1 |
| Pydantic | ≥2.x | lockfile | Epic 1 Story 1 |
| PostgreSQL | 15+ | `SELECT version()` + pgvector 扩展验证 | Epic 1 Story 2 |
| pgvector | >= 0.8.0 | `SELECT extversion FROM pg_extension` | Epic 1 Story 2 |
| psycopg[binary,pool] | ~=3.3.4 | `pip show psycopg` + lockfile | Epic 1 Story 1 |
| langgraph-checkpoint-postgres | ~=3.1.0 | `pip show langgraph-checkpoint-postgres` + lockfile | Epic 1 Story 1 |
| MCP Python SDK | `mcp` >= 1.28.1 | `pip show mcp`（确认包名而非 `mcp-python-sdk`） | Epic 1 Story 1 |

## Structural Seed

### 系统上下文

```mermaid
flowchart LR
    User([企业内部员工]) -->|上传图片 + 文字| UI[Streamlit UI]
    Dev([内部业务系统]) -->|HTTP API| API[FastAPI Service]
    UI --> API
    API --> RE[RuleEngine]
    RE -->|命中| TE[Template Extractor]
    RE -->|未命中| AG[LangGraph Agent]
    AG --> MCP[MCP Client]
    TE --> MCP
    MCP --> OCR[hehe ocr MCP Server]
    AG --> LLM[可配置 LLM Provider]
    TE --> NORM[Result Normalizer]
    AG --> NORM
    API --> NORM
    API --> DB[(PostgreSQL + pgvector)]
    API --> FS[本地文件系统 /images]
```

### Normalizer 多入口归一流程

```mermaid
flowchart LR
    OCR[OCR MCP 原始返回] -->|text + spans| NORM[Result Normalizer]
    LV[LLM vision 原始返回] -->|structured guess| NORM
    RULE[Rule template] --> NORM
    INTENT[Intent guess] --> NORM
    NORM --> ER[ExtractedResult]
    NORM -.字段缺失或异常.-> PEND[标记 pending_confirmation]
```

### Session Historian ↔ LangGraph interrupt 序列

```mermaid
sequenceDiagram
    participant U as User
    participant S as Service (Session Historian)
    participant G as LangGraph Graph
    participant SR as SessionRepository
    U->>S: 上传图片 + 文本
    S->>SR: append_message(UserImageContent + UserTextContent)
    S->>G: 启动 run(RequestContext)
    G-->>S: ClarificationRequest(中断)
    S->>SR: append_message(AssistantClarificationContent)
    S-->>U: 展示澄清问题
    U->>S: 回复
    S->>SR: append_message(UserTextContent)
    S->>G: Command(resume=reply)
    G-->>S: ExtractedResult
    S->>SR: append_message(AssistantResultContent)
```

### RequestContext 跨层传递链路

```mermaid
flowchart LR
    REQ[HTTP Request] --> MID[Service Middleware]
    MID -->|init mirror| CV[contextvars 只读镜像]
    MID -->|构造| CTX[RequestContext]
    CTX --> RE[RuleEngine.match]
    CTX --> AG[LangGraph nodes]
    CTX --> MC[MCPClient.invoke]
    CTX --> SR[SessionRepository.append_message]
    CV -.不可跨边界单独使用.-> AG
    CV -.不可跨边界单独使用.-> MC
```

### LangGraph + RuleEngine 控制流

```mermaid
flowchart TD
    A[用户请求<br/>图片 + 可选文字] --> B{RuleEngine.match}
    B -->|命中规则| C[调用 OCR MCP]
    C --> D[按规则模板抽取字段]
    D --> NORM1[Result Normalizer]
    NORM1 --> E[返回 ExtractedResult]
    B -->|未命中/低置信度| F[进入 LangGraph Agent]
    F --> G[LLM 意图分类]
    G -->|意图明确| H[调用 OCR MCP 或 LLM vision]
    H --> I[LLM 兜底字段抽取]
    I --> NORM2[Result Normalizer]
    NORM2 --> E
    G -->|意图不明| J[interrupt 澄清问题]
    J --> K[用户回复 via Command]
    K --> F
```

### 核心实体关系

```mermaid
erDiagram
    SESSION ||--o{ MESSAGE : contains
    MESSAGE ||--o| IMAGE : references
    SESSION {
        uuid session_id PK
        string user_id
        string mode
        timestamp created_at
        timestamp updated_at
    }
    MESSAGE {
        uuid message_id PK
        uuid session_id FK
        string role
        string type
        jsonb content
        timestamp created_at
    }
    IMAGE {
        uuid image_id PK
        uuid session_id FK
        string storage_path
        string mime_type
        int size_bytes
        timestamp created_at
    }
```

### 目录树 seed

```text
src/
  service/
    service.py              # FastAPI app，继承/扩展 agent-service-toolkit
    routes.py               # 新增 /multimodal/* 路由；唯一写入 messages 的入口
    session_historian.py    # 协调 RuleEngine/LangGraph 输出与会话写入
  agents/
    multimodal_agent.py     # LangGraph graph 定义
    nodes.py                # intent_classifier, clarifier, extractor
  rules/
    engine.py               # RuleEngine.match
    loader.py               # YAML 加载 + 热重载
    schema.py               # Rule, Template, Field 的 Pydantic 模型
    defaults/               # 内置规则 YAML
      invoice.yaml
      keyword.yaml
  mcp/
    client.py               # MCP Client 生命周期管理
    registry.py             # tool discovery 与 bridge
  normalizer/
    extracted_result.py     # ExtractedResult, FieldItem
    normalizer.py           # 原始输出 → ExtractedResult
  storage/
    session_repo.py         # SessionRepository 抽象 + 实现
    image_store.py          # 本地文件系统图片读写
  schema/
    messages.py             # MessageContent discriminated union
    requests.py             # API 请求/响应 schema
  core/
    settings.py             # 配置模型
    llm.py                  # LLM 工厂
    context.py              # RequestContext
  streamlit_app.py          # 扩展 UI
```

## Capability → Architecture Map

| Capability / Area | Lives in | Governed by |
| --- | --- | --- |
| 图片上传与预处理 | `src/service/routes.py`, `src/storage/image_store.py` | AD-4, AD-12 |
| 规则配置与热重载 | `src/rules/` | AD-1, AD-7 |
| 规则命中字段抽取 | `src/rules/engine.py`, `src/normalizer/` | AD-1, AD-6, AD-9 |
| LLM 兜底分类/抽取 | `src/agents/`, `src/core/llm.py`, `src/normalizer/` | AD-3, AD-6, AD-9 |
| OCR 工具接入 | `src/mcp/`, `hehe ocr MCP Server` | AD-2, AD-12 |
| 会话创建/恢复/多轮 | `src/service/session_historian.py`, `src/storage/session_repo.py`, `src/agents/nodes.py` | AD-5, AD-8, AD-10, AD-11, AD-13 |
| 结构化 JSON 输出 | `src/schema/extracted_result.py`, `src/normalizer/` | AD-6, AD-9 |
| 内部 HTTP API | `src/service/routes.py` | AD-4, AD-6, AD-10, AD-12 |
| 跨层追踪/审计 | `src/core/context.py` | AD-12 |

## Deferred

以下决策 intentionally 留到后续阶段，由 Epic/Story 负责人根据实现情况细化：

1. **pgvector 的实际使用场景**：MVP 是否需要向量检索？当前仅用于会话持久化；若后续做语义检索历史消息再启用向量字段。
2. **LLM 具体 Provider 与模型名称**：由配置文件决定，架构只约束统一工厂接口。
3. **规则触发条件的 DSL 扩展**：MVP 仅支持关键词/正则；更复杂的图片特征匹配（如版面分析）留到二期。
4. **图片缩放/压缩策略**：MVP 直接上传原图；大图片压缩/分片留到性能优化阶段。
5. **多 Worker 部署下的本地内存模式一致性**：本地内存模式仅供单进程 MVP 验证；生产部署必须切 PG 模式。
6. **单元测试与集成测试策略**：架构已预留测试目录；具体覆盖率与 fixture 在 Story 阶段决定。
7. **性能与超时预算**：SM-4 要求 P95 ≤ 8s，具体 OCR/LLM/MCP 超时值在 Story 阶段根据实测确定。
8. **Stack 版本锁版动作**：在 Epic 1 完成 `pyproject.toml` / `uv.lock` / `settings.yaml` 锁定；之后任何工具链升级需经架构评审。
9. **SM 数值标定（SM-3 / SM-4 / SM-5）**：在性能基线 Story 中实测后回填；测试集建设与基线采集前置。
10. **运维维度（部署 / 监控 / 备份 / MCP 网络位置 / 数据驻留 / 安全）**：本次规划 pass 不立 AD；具体包括：
    - 部署拓扑（单容器 vs k8s vs 多 region）与配置文件按环境传播
    - 基础设施 provider 选型（PG / 对象存储 / 算力）以及 LLM provider 故障转移 / circuit breaker
    - 监控、告警、健康检查 / readiness endpoint、trace 导出
    - `image_storage_root` 备份 / 复制策略与灾难恢复 SLA（AD-18 已立 Rule 但运维实施细节延后）
    - MCP Server 网络位置（sidecar / 内网 service / 外部 host）与鉴权方式（OQ-1 解答后落 AD）
    - 数据驻留 / 传输加密 / 多租户隔离 / PII 处理
    - 日志保留周期、redaction 策略、审计 trail 完整性

    整体纳入下一次 planning pass；本次以 Operational Envelope Gap 形式在 Reviewer Gate 留痕。

## Open Questions

1. `hehe ocr` MCP Server 的网络位置与鉴权方式（本机端口 / 内部 k8s service / sidecar）？
2. PostgreSQL 实例是否复用？pgvector 扩展是否已安装？
3. 本地文件系统图片存储是否需要挂载到容器 / NAS / 对象存储网关？
4. Streamlit 前端扩展图片上传组件时，是否受文件大小/多文件选择限制？
5. agent-service-toolkit 的依赖中是否已包含 asyncpg / SQLAlchemy，还是需要新增？
6. ~~MCP Python SDK 的具体包名与版本（官方 `mcp` 包已发布还是需用 `mcp-python-sdk`）？~~ **[已关闭 — 2026-07-06 Reviewer Gate]：PyPI 官方包为 `mcp`（>=1.28.1），`mcp-python-sdk` 不存在。]**
7. YAML 规则文件的维护责任人、评审流程与上线节奏？
8. 用户点击“结束会话”后，会话数据保留多久？是否支持删除？
9. MVP 切换第二、三阶段的 Go/No-Go 标准是什么？
10. 性能基线 Story 的测试样本规模与采集时间窗口？
11. 本地内存模式（`InMemorySessionRepository`）的 mode 信号如何送达前端 UI（配置文件注入 vs `SystemEventContent` 消息）？

## Execution Recommendations

本轮 Update 提出的 6 项改进，作为后续 Epic/Story 的可执行建议落单如下：

1. **Epic 1 / Story 1（基础设施锁版）**：按 Stack 验证清单锁定 `pyproject.toml` / `uv.lock` / `settings.yaml`，并初始化 `schema/messages.py` 中的 `MessageContent` discriminated union（discriminator tag = `type`，role ∈ {user, assistant, system}，文本+图片拆两行，AD-11）。
2. **Epic 1 / Story 2（数据库与会话存储）**：部署 PostgreSQL 15+ + pgvector >= 0.8.0；落地 `SessionRepository` 抽象 + `InMemory` / `Postgres` 双实现（AD-8, AD-19）；验证本地内存模式提示信号来源（OQ-11）；写入 `psycopg[binary,pool]` + `langgraph-checkpoint-postgres` 锁版。
3. **Epic 2 / Story 1（Normalizer 多入口）**：实现 `normalize_ocr_result` 与 `normalize_llm_vision_result`，二者复用内部 `_to_extracted_result(raw, provenance)` helper；OCR 与 vision 字段缺失 / confidence 缺失两组单元测试必过（AD-14）。
4. **Epic 2 / Story 2（Session Historian ↔ LangGraph interrupt 序列）**：实现 `Service.session_historian` 与 LangGraph `interrupt()` / `Command(resume=ResumePayload(...))` 闭环；澄清历史严格走 `AssistantClarificationContent` / `UserTextContent`（AD-15）；ResumePayload 字段 `{ answer, image_id?, intent_hint? }` 双向共享同一 Pydantic 模型。
5. **Epic 2 / Story 3（RequestContext 跨层传递）**：`RequestContext` 定义为 Pydantic 模型，所有字段显式 `Optional` 默认；`MCPClient.invoke` 写入 MCP request metadata；contract test 拦截跨 LangGraph / MCP 边界的 contextvars 误用（AD-16）。
6. **Epic 2 / Story 4（LangGraph checkpoint ↔ messages 对账）**：`Command(resume=...)` 注入前必须 `SessionRepository.load_messages(ctx, session_id)` 重新加载并对账；checkpoint serializer 不持久化完整 messages（AD-17）。
7. **Epic 1 / Story 3（图片存储与可用性）**：`image_store.read` 读时校验文件存在；缺失按 `IMAGE_UNAVAILABLE` 错误码处理并写 `SystemEventContent`；生产部署需配置日级备份 / ≥30 天保留 / 季度演练（AD-18）。
8. **Epic 0 / Story 1（性能基线标定）**：单独拆 Story 收集 SM-3 / SM-4 / SM-5 实测值，回填 PRD 的 `[ASSUMPTION/待确认]`；与测试集建设并行（Deferred #9、OQ-10）。
