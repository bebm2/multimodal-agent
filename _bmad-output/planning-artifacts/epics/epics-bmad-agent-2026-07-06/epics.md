---
stepsCompleted: [1, 2, 3, 4]
inputDocuments:
  - ../prds/prd-bmad-agent-2026-07-06/prd.md
  - ../architecture/architecture-bmad-agent-2026-07-06/ARCHITECTURE-SPINE.md
  - ../ux-designs/ux-bmad-agent-2026-07-06/DESIGN.md
  - ../ux-designs/ux-bmad-agent-2026-07-06/EXPERIENCE.md
  - ../briefs/brief-bmad-agent-2026-07-06/brief.md
---

# bmad-agent 多模态智能体 - Epic Breakdown

## Overview

This document provides the complete epic and story breakdown for **bmad-agent 多模态智能体**, decomposing the requirements from the PRD, UX Design, and Architecture into implementable stories organized by user value. The MVP focuses on an internal enterprise image-understanding agent built on top of agent-service-toolkit with rule-first intent routing, MCP-based OCR, and structured JSON output.

## Epic 0: 项目基线初始化

**目标:** 从 `agent-service-toolkit` 主分支初始化项目基线，锁定依赖栈，建立最小可运行的代码骨架，为后续 Epic 提供一致的开发基础。

**FRs covered:** 无（基础设施前置）
**架构/额外约束:** AD-4 路径约定、AD-11 `MessageContent` discriminator union、AD-16 `RequestContext` Pydantic 模型、Stack 验证清单

### Story 0.1: 从 agent-service-toolkit 初始化基线项目并锁定依赖栈

As a 开发团队，
I want 从 agent-service-toolkit 主分支初始化项目并锁定所有关键依赖，
So that 后续功能开发有一个稳定、可复现的运行时基础。

**Acceptance Criteria:**

- **Given** 项目目录为空或仅含占位文件
  **When** 执行基线初始化时
  **Then** 克隆/引用 `agent-service-toolkit` 主分支，合并到 `src/` 目录结构（`service/`, `agents/`, `schema/`, `core/` 等），并保留其 FastAPI + LangGraph + Streamlit 运行方式
- **And** 更新 `pyproject.toml` 锁定以下依赖：Python ≥3.13、Pydantic ≥2.x、`psycopg[binary,pool] ~=3.3.4`、`langgraph-checkpoint-postgres ~=3.1.0`、pgvector ≥0.8.0、`mcp` ≥1.28.1；生成 `uv.lock`
- **And** 创建 `settings.yaml` 骨架，包含 `SESSION_MODE`、`LLM_PROVIDER`、`OCR_MCP_URL`、`RULES_DIR`、`IMAGE_STORAGE_ROOT` 等配置键（NFR-4）
- **And** 初始化 `schema/messages.py` 中的 `MessageContent` Pydantic discriminated union，discriminator tag = `type`，role ∈ {user, assistant, system}，覆盖 `UserTextContent`、`UserImageContent`、`AssistantTextContent`、`AssistantResultContent`、`AssistantClarificationContent`、`SystemEventContent`（AD-11）
- **And** 创建 `core/context.py` 中的 `RequestContext` Pydantic 模型，字段 `{ session_id: UUID, image_id: UUID | None = None, trace_id: UUID, user_id: str | None = None }`（AD-16）
- **And** 创建 `image_storage_root` 目录并确保服务启动时可写
- **And** 基线项目可通过 `uv run python src/run.py`（或 toolkit 等价命令）启动，页面可正常加载空对话界面

---

## Requirements Inventory

### Functional Requirements

- **FR-1**: 用户可以上传一张图片到当前会话。系统接受常见图片格式（JPG、PNG、WebP、GIF），单张图片大小上限为 10 MB。上传后系统保存图片引用并显示在对话流中。
- **FR-2**: 用户上传图片时可以同时输入一段自然语言指令，说明希望从图片中获取什么信息。该指令作为意图路由的辅助信号。
- **FR-3**: 系统对上传的图片进行基础预处理，包括格式校验、大小限制、文件命名或 ID 生成，并将图片与当前会话绑定。
- **FR-4**: 系统从 YAML 文件加载意图规则。规则文件支持热重载，修改后无需重启服务即可生效。每条规则至少包含：规则 ID、触发条件、对应意图、字段抽取模板。
- **FR-5**: 当用户输入与某条 YAML 规则的触发条件匹配时，系统将该意图作为路由结果，并进入对应模板的内容抽取流程。
- **FR-6**: 当规则未命中时，系统将图片内容概述与用户文字指令发送给可配置的 LLM，由 LLM 判断意图；意图不在已配置列表则进入多轮澄清。
- **FR-7**: 当规则与 LLM 均无法以足够置信度确定意图时，系统向用户输出图片内容概述，并主动发起澄清问题。
- **FR-8**: 系统通过 MCP 协议调用配置文件中指定的 OCR 服务（MVP 默认为 hehe ocr MCP），传入图片引用 ID，获取图片中的文字内容。
- **FR-9**: 当配置的 OCR MCP 调用失败或返回异常时，系统可配置是否将图片直接发送给 LLM 进行视觉理解。
- **FR-10**: 当意图命中规则时，系统根据 YAML 中配置的字段抽取模板，从 OCR 结果中提取结构化字段。
- **FR-11**: 当规则未命中时，系统将图片、OCR 结果与用户文字指令发送给可配置的 LLM，由 LLM 自主判断意图并抽取结构化字段，遵循 `ExtractedResult` Schema。
- **FR-12**: 系统在处理完成后返回一段自然语言摘要，向用户说明识别到的意图、关键字段与需要确认的内容。
- **FR-13**: 系统在处理完成后返回结构化 JSON。规则命中时 JSON 结构由规则模板决定；规则未命中时 JSON 结构由 LLM 兜底抽取决定。
- **FR-14**: 当某个字段置信度低或无法抽取时，系统在该字段旁标记“待确认”，并在自然语言摘要中提示用户补充或重传图片。
- **FR-15**: 用户打开对话页面时，系统创建新会话或恢复用户最近一次的会话。恢复后，用户可以看到历史消息并继续交互。
- **FR-16**: 同一会话中，用户多次上传图片或发送消息时，系统保留全部上下文，并在意图路由、LLM 兜底与多轮澄清中参考历史信息。
- **FR-17**: 当系统对意图或字段信息不确定时，主动向用户发起澄清问题，并将用户回答纳入上下文后重新处理。
- **FR-18**: 系统支持通过配置文件在本地内存模式与 PG 向量模式之间切换。
- **FR-19**: 内部系统可以通过 HTTP API 上传图片并（可选）附带文字指令，接收与对话页面一致的自然语言摘要和结构化 JSON。

### NonFunctional Requirements

- **SM-1**: 关键字段抽取正确率 ≥ 0.8。Validates FR-10, FR-11.
- **SM-2**: 意图分类正确率 ≥ 0.8。Validates FR-5, FR-6, FR-7.
- **SM-3**: 图片识别成功率 ≥ `[ASSUMPTION/待确认]`。Validates FR-8, FR-9.
- **SM-4**: 单次图片理解 P95 响应时长 ≤ 8 秒。Validates FR-1 ~ FR-14.
- **SM-5**: 平均对话澄清轮数 ≤ 2 轮。Validates FR-17.
- **NFR-1 (A11Y)**: 页面交互组件需满足 WCAG 2.1 AA 基础要求（label、aria、对比度）。Validates FR-1, FR-2, FR-13.
- **NFR-2 (Observability)**: 所有外部调用（OCR MCP、LLM、MCP discovery）需记录 trace_id、session_id、image_id、调用时延、失败原因。Validates FR-8, FR-9.
- **NFR-3 (Error UX)**: OCR 不可用、Schema 异常、未知错误等场景必须有明确的统一错误文案（见 EXPERIENCE.md Error Messages）。Validates FR-9, FR-11.
- **NFR-4 (Configurability)**: LLM Provider / OCR MCP / 存储模式 / 规则目录均通过配置文件 + 环境变量切换，代码不硬编码。Validates FR-4, FR-6, FR-8, FR-18.
- **NFR-5 (Hot reload)**: YAML 规则修改后无需重启服务即可生效；加载失败保留上一次有效规则并记录告警。Validates FR-4.

### Additional Requirements

- 基于 **agent-service-toolkit** 主分支深度二次开发（FastAPI + LangGraph + Streamlit），不在 MVP 范围重新实现对话框架。
- **RuleEngine** 必须位于 LangGraph 外部，先对请求做确定性匹配（AD-1）；命中后不走 LLM，不消耗 token。
- 外部能力（OCR、未来生图/生视频）必须通过 **MCP Client** 接入；OCR 失败时允许直接调用 LLM 原生 vision 作为内部回退例外（AD-2）。
- **LLM Provider** 通过 `core/llm.py` 工厂统一加载；配置集中在 `settings.yaml` / 环境变量（AD-3）。
- 图片二进制与会话元数据分离存储：PG 只保存 `image_id` + `storage_path`，二进制文件按 `{image_storage_root}/{session_id}/{image_id}.{ext}` 存于本地文件系统（AD-4）。
- 单一 `messages` 表承载文本/图片/结果/澄清，结构由 Pydantic `MessageContent` discriminated union 强制约束（AD-5, AD-11）。
- 所有结构化输出必须遵循 `ExtractedResult` Pydantic Schema：`{ intent, summary, fields:[{key,value,status,confidence}], metadata }`（AD-6）。
- YAML 规则热重载由 RuleEngine 负责（文件 mtime/哈希校验），加载失败保留上次有效规则（AD-7）。
- 会话存储通过 `SessionRepository` 抽象切换 `InMemorySessionRepository` / `PostgresSessionRepository`（AD-8）。
- 所有工具/LLM 输出必须经 `normalizer/` 归一化为 `ExtractedResult`，系统内部不允许跨模块传递原始输出（AD-9）。
- 只有 `src/service/` 可调用 `SessionRepository.append_message()`；RuleEngine / LangGraph 节点返回不可变结果对象（AD-10）。
- `core/context.py` 中定义 `RequestContext`（session_id, image_id, trace_id, user_id）；跨层公共方法必须显式携带该上下文；`contextvars` 仅作只读镜像（AD-12）。
- 多轮澄清通过 LangGraph `interrupt()` + `Command(resume=...)` 实现；澄清历史作为消息写入会话（AD-13）。
- 测试集：MVP 验收前需建设至少 200 条人工标注测试集，覆盖发票抽取、关键字提取、意图不明确三类场景。
- 项目基础设施：Python ≥ 3.13、uv 包管理、Pydantic ≥ 2.x、PostgreSQL 15+ + pgvector 0.7+。

### UX Design Requirements

- **UX-DR1 (Result Card 组件)**: 复用 agent-service-toolkit Streamlit UI，扩展一个 Result Card 组件：自然语言摘要 + `st.expander(label="查看结构化结果")` 折叠区域，默认折叠。
- **UX-DR2 (字段状态标签)**: 每个字段旁展示状态标签 `confirmed`（绿色对勾/"已确认"）或 `pending_confirmation`（黄色警告/"待确认"）。
- **UX-DR3 (待确认字段交互)**: 对 `pending_confirmation` 字段，字段旁渲染 `st.text_input` 或 `st.number_input`，预填为空或系统猜测值；按 Enter 或点击“确认”按钮提交；提交后该值作为新 user 消息触发重新处理。
- **UX-DR4 (重新上传入口)**: 当 `pending_confirmation` 由图片模糊或字段缺失导致时，字段旁同时提供“重新上传”按钮；新图片作为 `UserImageContent` 加入会话并基于最新图片重新识别。
- **UX-DR5 (置信度展示)**: 字段 `confidence` 数值仅在 expander 展开后以 small caption 展示（保留两位小数）；摘要与折叠标题不展示；`pending_confirmation` 且低置信度时附加“置信度低”提示。
- **UX-DR6 (本地内存模式提示)**: 当后端配置为 `InMemorySessionRepository` 时，页面冷启动后展示 `st.info`：“当前为本地验证模式，刷新页面或重启服务后会话将丢失。”
- **UX-DR7 (错误文案)**: 为 OCR 不可用、OCR+LLM vision 回退失败、ExtractedResult schema 异常、通用错误四类场景定义统一文案，分别在 assistant 消息或 `st.toast` 中展示。
- **UX-DR8 (图片上传控件)**: 使用 `st.file_uploader`，单张图片、格式 JPG/PNG/WebP/GIF、上限 10 MB；上传后图片作为 `UserImageContent` 消息持久化到会话。
- **UX-DR9 (可访问性 - 上传)**: 图片上传控件需有 `label` 说明用途；pending_confirmation 输入框需有 aria-label 关联字段名与状态；错误 toast 确保屏幕阅读器可播报；“重新上传”入口需明确按钮文本或 aria-label。
- **UX-DR10 (可访问性 - 状态语义)**: 本地内存模式提示需带 `role="status"`；置信度数值仅作为辅助信息，不替代状态标签成为字段主要说明。
- **UX-DR11 (Key Flow - 发票抽取)**: 复刻 EXPERIENCE.md Flow 1：上传发票图片 + 文字指令 → 命中发票规则 → 返回结果卡片 → 失败路径下用户可在 pending 字段旁输入修正值或重新上传。
- **UX-DR12 (Key Flow - 关键字提取)**: 复刻 EXPERIENCE.md Flow 2：上传截图 + “提取关键字” → 命中通用规则 → 返回 keywords 数组结果卡片。
- **UX-DR13 (Key Flow - 多轮澄清)**: 复刻 EXPERIENCE.md Flow 3：模糊图片无文字 → LLM 兜底意图仍不明 → assistant 展示图片概述+澄清问题 → 用户回复后继续处理。
- **UX-DR14 (会话恢复)**: 页面加载时自动恢复最近一次会话（PG 模式下），展示历史消息并允许继续交互。

### FR Coverage Map

| FR | 归属 Epic | 说明 |
|----|----------|------|
| FR-1 图片上传 | Epic 1 | 上传与文件保存 |
| FR-2 附带文字指令 | Epic 1 | 上传时同时输入文本 |
| FR-3 预处理与绑定 | Epic 1 | 格式/大小校验、ID 生成 |
| FR-4 YAML 规则热重载 | Epic 2 | 规则引擎加载与刷新 |
| FR-5 规则触发匹配 | Epic 2 | 意图路由 |
| FR-6 规则未命中走 LLM | Epic 2 | LLM 兜底分类 |
| FR-7 意图不明时澄清 | Epic 3 | 主动发起澄清 |
| FR-8 OCR MCP 调用 | Epic 2 | OCR 工具接入 |
| FR-9 OCR 失败 vision 回退 | Epic 2 | 内部回退例外 |
| FR-10 规则命中字段抽取 | Epic 2 | 模板化抽取 |
| FR-11 LLM 兜底字段抽取 | Epic 2 | LLM 自主抽取 |
| FR-12 自然语言摘要 | Epic 2 | 结果摘要 |
| FR-13 结构化 JSON 输出 | Epic 2 | ExtractedResult |
| FR-14 低置信度“待确认” | Epic 2 / Epic 3 | 标记与摘要提示（Epic 2）；字段修正/重新上传交互（Epic 3） |
| FR-15 创建/恢复会话 | Epic 1 | 会话生命周期 |
| FR-16 保留全部上下文 | Epic 3 | 多轮历史 |
| FR-17 澄清后重新处理 | Epic 3 | 闭环处理 |
| FR-18 本地内存/PG 模式切换 | Epic 1 | Repository 配置切换 |
| FR-19 内部 HTTP API | Epic 4 | 后端 API |

## Epic List

### Epic 1：多模态会话初始化
企业员工可以在对话页面上传一张图片（可附带文字指令），系统自动创建或恢复会话，并在消息流中保留上传记录；同时支持在本地内存模式与 PG 模式之间切换。

**FRs covered:** FR-1, FR-2, FR-3, FR-15, FR-18
**UX-DRs covered:** UX-DR6, UX-DR8, UX-DR14
**架构/额外约束:** AD-4, AD-8, AD-19

### Epic 2：意图路由与结构化字段抽取
系统自动识别发票、关键字等意图：命中 YAML 规则时按模板抽取字段，未命中时由 LLM 兜底；OCR MCP 失败后可内部回退到 LLM vision；最终统一返回自然语言摘要 + 结构化 JSON 结果卡片，并对低置信度字段标记“待确认”。

**FRs covered:** FR-4, FR-5, FR-6, FR-8, FR-9, FR-10, FR-11, FR-12, FR-13, FR-14
**UX-DRs covered:** UX-DR1, UX-DR2, UX-DR4, UX-DR5, UX-DR7, UX-DR9, UX-DR10, UX-DR11, UX-DR12
**架构/额外约束:** AD-1, AD-2, AD-3, AD-6, AD-7, AD-9, AD-14, AD-16, AD-18

### Epic 3：多轮澄清与字段确认
当意图或字段不确定时，系统主动提出澄清问题，结合历史上下文和用户回复继续处理；用户也可以修正“待确认”字段或重新上传图片，完成端到端的多轮交互闭环。

**FRs covered:** FR-7, FR-14, FR-16, FR-17
**UX-DRs covered:** UX-DR3, UX-DR13
**架构/额外约束:** AD-5, AD-10, AD-11, AD-13, AD-15, AD-17

### Epic 4：内部系统 HTTP API
内部业务系统可以不经过 Streamlit 页面，直接通过 HTTP API 上传图片并获取与对话页面一致的自然语言摘要与结构化 JSON。

**FRs covered:** FR-19
**架构/额外约束:** AD-12, AD-16

---

## Epic 1: 多模态会话初始化

**目标:** 企业员工可以在对话页面上传一张图片（可附带文字指令），系统自动创建或恢复会话，并在消息流中保留上传记录；同时支持在本地内存模式与 PG 模式之间切换。

**FRs covered:** FR-1, FR-2, FR-3, FR-15, FR-18
**UX-DRs covered:** UX-DR6, UX-DR8, UX-DR14
**架构/额外约束:** AD-4, AD-8, AD-19

### Story 1.1: 图片上传与会话创建

As an 企业内部员工，
I want 在对话页面上传一张图片并可附带文字指令，
So that 系统能保存图片并建立新的多模态会话。

**Acceptance Criteria:**

- **And** 基线项目已就绪：架构 Execution Recommendations 1 要求的 `pyproject.toml` / `uv.lock` / `settings.yaml` 已锁定，`schema/messages.py` 中的 `MessageContent` discriminated union（discriminator tag = `type`，role ∈ {user, assistant, system}）已初始化，且 `image_storage_root` 目录已创建
  **When** 用户进入 Streamlit 对话页面
  **And When** 用户使用 `st.file_uploader` 选择一张 ≤10MB 的 JPG/PNG/WebP/GIF 图片
  **Then** 系统生成 `image_id` 与会话 `session_id`，将图片按 `{image_storage_root}/{session_id}/{image_id}.{ext}` 保存到本地文件系统，并在 DB `messages` 表中写入一条 `UserImageContent`
- **And Given** 用户在上传时填写了文字指令
  **When** 图片保存成功
  **Then** 系统再写入一条 `UserTextContent`，与图片消息拆分保存（AD-11）
- **And** 如果文件格式不在白名单或大小超过 10MB，返回统一错误提示，不上传

### Story 1.2: 会话恢复

As an 企业内部员工，
I want 刷新或重新进入页面时恢复最近一次的会话，
So that 我可以继续之前的对话。

**Acceptance Criteria:**

- **Given** 同一用户已有历史会话且后端使用 PG 模式
  **When** 页面加载时
  **Then** 服务从 `PostgresSessionRepository` 加载最近会话的 `messages` 列表，并在 Streamlit 聊天界面按时间顺序渲染
- **And Given** 后端配置为 `InMemorySessionRepository`
  **When** 页面加载时
  **Then** 创建新会话，并在页面顶部展示 `st.info` 提示“当前为本地验证模式，刷新页面或重启服务后会话将丢失”（UX-DR6）
- **And** 恢复会话时文本、图片、系统事件消息均按 `MessageContent` discriminator tag = `type` 正确反序列化

### Story 1.3: 本地内存与 PG 模式切换

As a 部署/运维人员，
I want 通过配置文件切换会话存储模式，
So that MVP 本地验证与生产部署使用同一套 Repository 抽象。

**Acceptance Criteria:**

- **Given** `settings.yaml` 中 `SESSION_MODE=memory` 且启动参数 worker count = 1
  **When** 服务启动时
  **Then** 注入 `InMemorySessionRepository`，启动日志输出 `INFO session_mode=memory single_process=true`
- **And Given** `SESSION_MODE=memory` 且 worker count > 1
  **When** 服务启动时
  **Then** 拒绝启动并抛出 `RuntimeError`（AD-19）
- **And Given** `SESSION_MODE=postgres`
  **When** 服务启动时
  **Then** 注入 `PostgresSessionRepository`，并成功连接 PostgreSQL 15+ + pgvector ≥0.8.0

---

## Epic 2: 意图路由与结构化字段抽取

**目标:** 系统自动识别发票、关键字等意图：命中 YAML 规则时按模板抽取字段，未命中时由 LLM 兜底；OCR MCP 失败后可内部回退到 LLM vision；最终统一返回自然语言摘要 + 结构化 JSON 结果卡片，并对低置信度字段标记“待确认”。

**FRs covered:** FR-4, FR-5, FR-6, FR-8, FR-9, FR-10, FR-11, FR-12, FR-13, FR-14
**UX-DRs covered:** UX-DR1, UX-DR2, UX-DR4, UX-DR5, UX-DR7, UX-DR9, UX-DR10, UX-DR11, UX-DR12
**架构/额外约束:** AD-1, AD-2, AD-3, AD-6, AD-7, AD-9, AD-14, AD-16, AD-18

### Story 2.1: YAML 规则热重载

As an 规则维护人员，
I want 修改 YAML 规则文件后无需重启服务即可生效，
So that 业务规则可以持续迭代。

**Acceptance Criteria:**

- **Given** 规则目录下存在有效的 YAML 规则文件
  **When** 服务启动时
  **Then** `RuleEngine` 加载规则到内存，并记录 mtime/哈希
- **And Given** 文件内容被修改且校验通过
  **When** 下一次请求到达时
  **Then** `RuleEngine` 检测到变化并重新加载规则，新请求使用新规则
- **And Given** 修改后的 YAML 格式非法
  **When** 热重载触发时
  **Then** 保留上一次有效规则，并记录错误日志/告警

### Story 2.2: 规则命中与模板化字段抽取

As an 企业内部员工，
I want 上传发票/截图时系统按规则自动识别意图并抽取字段，
So that 我快速获得结构化结果。

**Acceptance Criteria:**

- **Given** 已配置“发票”规则（含触发条件与字段模板）且用户上传发票图片
  **When** `RuleEngine.match(ctx, image_id, text)` 被调用
  **Then** 规则命中，直接调用 OCR MCP 获取文字，并按模板抽取字段
- **And** 抽取结果经 `normalizer.normalize_ocr_result(...)` 归一化为 `ExtractedResult`，`status` 仅允许 `confirmed`/`pending_confirmation`
- **And** 结果写入 `messages` 表为 `AssistantResultContent`，不进入 LangGraph

### Story 2.3: LLM Provider 工厂与意图兜底分类

As a 系统管理员，
I want 通过配置文件切换 LLM Provider，
So that 不同环境可使用不同模型。

**Acceptance Criteria:**

- **Given** `settings.yaml` 中配置了 provider/model/base_url/api_key/temperature
  **When** 代码调用 `core.llm.get_llm(config)`
  **Then** 返回对应 provider 的 LLM 客户端
- **And Given** 规则未命中
  **When** 请求进入 LangGraph Agent
  **Then** Agent 将图片概述、OCR 结果与用户文字指令发给 LLM，由 LLM 判断意图；若意图在配置列表内则继续抽取

### Story 2.4: OCR MCP 接入与 LLM vision 回退

As an 企业内部员工，
I want OCR 不可用时系统仍能尝试理解图片，
So that 不因外部 OCR 服务故障而完全失败。

**Acceptance Criteria:**

- **Given** 配置中指定了 `hehe ocr` MCP Server 地址
  **When** 需要 OCR 时
  **Then** `MCPClient.invoke` 通过 MCP 协议调用 OCR，并将 `RequestContext` 写入 MCP request metadata
- **And Given** OCR MCP 调用失败且配置开启 vision 回退
  **When** 进入 LLM 兜底路径时
  **Then** Agent 直接将图片发送给 LLM 原生 vision 能力进行理解（AD-2 例外）
- **And** 无论是 OCR 还是 vision 路径，原始输出都交给 `normalizer/` 统一归一化

### Story 2.5: Result Normalizer 多入口统一归一

As a 下游模块开发者，
I want 所有工具/LLM 输出统一为 `ExtractedResult`，
So that 消费端无需关心数据来源。

**Acceptance Criteria:**

- **Given** OCR 原始结果或 LLM vision 原始结果
  **When** 调用 `normalize_ocr_result(raw_ocr, rule_template)` 或 `normalize_llm_vision_result(raw_vision, intent_guess)`
  **Then** 两者都复用内部 `_to_extracted_result(raw, provenance)` helper
- **And** 字段缺失或 confidence 缺失时标记为 `pending_confirmation`，不因入口是 vision 而推断为 `confirmed`
- **And** 单元测试覆盖 OCR 与 vision 双路径的字段缺失、confidence 缺失、格式异常用例

### Story 2.6: 自然语言摘要与结果卡片

As an 企业内部员工，
I want 看到一段自然语言摘要和可折叠的结构化 JSON，
So that 我快速理解识别结果与需确认项。

**Acceptance Criteria:**

- **Given** `ExtractedResult` 已生成
  **When** 前端渲染 assistant 消息时
  **Then** 展示 Result Card 组件：顶部为自然语言摘要，下方为 `st.expander(label="查看结构化结果")` 折叠区域，默认折叠（UX-DR1）
- **And** 每个字段旁展示状态标签：`confirmed` 绿色对勾/“已确认”或 `pending_confirmation` 黄色警告/“待确认”（UX-DR2）
- **And** `pending_confirmation` 由图片模糊/字段缺失导致时，字段旁提供“重新上传”按钮；`confidence` 数值仅在 expander 展开后以小号 caption 展示两位小数（UX-DR4/UX-DR5）

### Story 2.7: 统一错误文案

As an 企业内部员工，
I want OCR 失败、vision 回退失败、Schema 异常等错误有明确提示，
So that 我知道下一步如何操作。

**Acceptance Criteria:**

- **Given** OCR MCP 不可用、OCR+vision 均失败、返回结果不符合 `ExtractedResult` Schema、或其他通用错误
  **When** 对应错误发生时
  **Then** 在 assistant 消息或 `st.toast` 中展示 EXPERIENCE.md 定义的统一文案（UX-DR7）
- **And** 错误消息对屏幕阅读器可播报，符合 a11y 要求（UX-DR9/UX-DR10）

---

## Epic 3: 多轮澄清与字段确认

**目标:** 当意图或字段不确定时，系统主动提出澄清问题，结合历史上下文和用户回复继续处理；用户也可以修正“待确认”字段或重新上传图片，完成端到端的多轮交互闭环。

**FRs covered:** FR-7, FR-14, FR-16, FR-17
**UX-DRs covered:** UX-DR3, UX-DR13
**架构/额外约束:** AD-5, AD-10, AD-11, AD-13, AD-15, AD-17

### Story 3.1: 澄清问题展示

As an 企业内部员工，
I want 在意图不明时看到系统主动提出的澄清问题，
So that 我能帮助系统确定意图。

**Acceptance Criteria:**

- **Given** 规则未命中且 LLM 兜底意图分类置信度低
  **When** LangGraph 节点调用 `interrupt(clarification_question)`
  **Then** Service 层收到 `ClarificationRequest`，立即写入一条 `AssistantClarificationContent` 到 `messages` 表（AD-10/AD-15）
- **And** 前端在聊天流中展示澄清问题与可选 options（UX-DR13）
- **And** 澄清消息以 `type=assistant_clarification` 通过 `MessageContent` discriminator tag 反序列化

### Story 3.2: 用户回复与 resume 闭环

As an 企业内部员工，
I want 回答澄清问题后系统继续处理，
So that 我能拿到最终结果。

**Acceptance Criteria:**

- **Given** 系统已展示澄清问题
  **When** 用户提交回复
  **Then** Service 层写入一条 `UserTextContent`，并构造 `Command(resume=ResumePayload(...))` 重新注入 graph
- **And** `ResumePayload` 字段为 `{ answer: str, image_id: UUID | None, intent_hint: str | None }`，Service 与 clarifier 节点共用同一 Pydantic 模型
- **And** `Command(resume=...)` 注入前必须调用 `SessionRepository.load_messages(ctx, session_id)` 重新加载并对账 checkpoint 与 DB（AD-17）

### Story 3.3: 待确认字段修正

As an 企业内部员工，
I want 在结果卡片的“待确认”字段旁直接输入修正值，
So that 我无需重新发起会话即可完善结果。

**Acceptance Criteria:**

- **Given** `ExtractedResult` 中存在 `status=pending_confirmation` 的字段
  **When** 前端渲染结果卡片时
  **Then** 字段旁渲染 `st.text_input` 或 `st.number_input`，预填为空或系统猜测值，输入框带 aria-label 关联字段名与状态（UX-DR3/UX-DR9）
- **And Given** 用户按 Enter 或点击“确认”按钮
  **When** 提交修正值时
  **Then** 该值作为新的 `UserTextContent` 写入消息流，触发重新处理流程
- **And** 重新处理完成后更新该字段的 `status` 为 `confirmed`

### Story 3.4: 重新上传图片

As an 企业内部员工，
I want 当待确认字段由图片模糊导致时可以直接在字段旁重新上传图片，
So that 我无需撤回整段对话。

**Acceptance Criteria:**

- **Given** `pending_confirmation` 字段由图片模糊/缺失导致
  **When** 前端渲染结果卡片时
  **Then** 该字段旁额外提供“重新上传”按钮，按钮带明确文本与 aria-label（UX-DR4/UX-DR9）
- **And Given** 用户点击按钮并选择新图片
  **When** 新图片上传成功时
  **Then** 写入 `UserImageContent` 到消息流，并基于最新图片重新执行意图路由与抽取

### Story 3.5: 历史上下文保留

As an 企业内部员工，
I want 在多轮交互中系统保留所有历史消息，
So that 后续处理参考完整上下文。

**Acceptance Criteria:**

- **Given** 同一会话中已有 N 轮消息
  **When** 新的用户输入或澄清回复到达时
  **Then** Service 层从 `messages` 表加载全部历史，并将其作为 LangGraph 的输入上下文
- **And** LangGraph checkpoint 仅承载运行期 ephemeral 状态，不持久化完整 messages 列表（AD-17）
- **And** 会话恢复时文本、图片、澄清、结果四类消息均按 discriminator tag = `type` 正确还原

---

## Epic 4: 内部系统 HTTP API

**目标:** 内部业务系统可以不经过 Streamlit 页面，直接通过 HTTP API 上传图片并获取与对话页面一致的自然语言摘要与结构化 JSON。

**FRs covered:** FR-19
**架构/额外约束:** AD-12, AD-16

### Story 4.1: 内部系统图片上传与同步处理

As an 内部业务系统集成方，
I want 通过 HTTP API 上传图片并（可选）附带文字指令，
So that 我的系统能直接获取与对话页面一致的结构化结果。

**Acceptance Criteria:**

- **Given** 内部系统通过 `POST /multimodal/process` 上传一张图片（multipart/form-data 或 base64 均可）与可选文字指令
  **When** 接口被调用时
  **Then** Service 层在中间件构造 `RequestContext`（含 `session_id`、`trace_id`、`user_id`）并调用 `RuleEngine.match` / LangGraph Agent，最终返回 `{ "summary": str, "result": ExtractedResult, "session_id": UUID }`
- **And** 响应体与 Streamlit 页面交互结果完全一致（`ExtractedResult` Schema 不分叉）
- **And** `MCPClient.invoke`、`SessionRepository.append_message` 等跨层公共方法的第一个参数均为 `RequestContext`（AD-16），且 `MCPClient.invoke` 将 context 写入 MCP request metadata

### Story 4.2: HTTP API 错误与可观测性

As an 内部业务系统集成方，
I want HTTP API 在异常时返回结构化错误与可追溯的 trace_id，
So that 我能快速定位失败原因并反馈到服务侧日志。

**Acceptance Criteria:**

- **Given** 内部系统调用 API 时发生 OCR 不可用、Schema 异常、未知错误等失败
  **When** 异常被捕获时
  **Then** 返回统一错误信封 `{ "error_code": "UPPER_SNAKE", "message": "human readable", "detail": { ... } }`（Conventions 约定）
- **And** 响应头或 body 中带回 `trace_id`，并与 Service / LangGraph / MCP Server 三侧日志可关联
- **And** 所有外部调用（OCR MCP、LLM、MCP discovery）记录 `trace_id`、`session_id`、`image_id`、调用时延、失败原因（NFR-2）

---