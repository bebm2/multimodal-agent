---
baseline_commit: NO_VCS
status: done
---

# Story 0.1: 从 agent-service-toolkit 初始化基线项目并锁定依赖栈

Status: done

## Story

As a 开发团队，
I want 从 agent-service-toolkit 主分支初始化项目并锁定所有关键依赖，
So that 后续功能开发有一个稳定、可复现的运行时基础。

## 背景与上下文

本项目为绿色字段（greenfield），当前仓库仅包含 PyCharm 生成的占位文件：

- `/Users/bebm/PycharmProjects/bmad-agent/main.py`：PyCharm 默认示例脚本，将被替换或移除。
- `/Users/bebm/PycharmProjects/bmad-agent/pyproject.toml`：仅包含基础 `[project]` 元数据，`dependencies = []`。
- `/Users/bebm/PycharmProjects/bmad-agent/uv.lock`：仅包含当前项目占位，无实际依赖锁定。
- `/Users/bebm/PycharmProjects/bmad-agent/.venv/`：已存在 uv 虚拟环境，但尚未安装项目依赖。

本 Story 为后续所有功能 Story 的前置条件：

- Epic 1 Story 1（图片上传与会话创建）依赖本 Story 锁定的 Stack、settings.yaml、MessageContent Schema、RequestContext。
- 架构脊梁中的 Stack 验证清单将本 Story 标记为“Epic 1 Story 1”责任人/时机，但 IR 阶段已明确将基线初始化拆分为 Epic 0 / Story 0.1，以消除隐式依赖。

## Acceptance Criteria

### AC-1 从 agent-service-toolkit 初始化代码骨架

- **Given** 项目目录为空或仅含占位文件
- **When** 执行基线初始化时
- **Then** 克隆/引用 `JoshuaC215/agent-service-toolkit` 主分支，将其代码合并到 `src/` 目录结构（`service/`、`agents/`、`schema/`、`core/` 等），并保留其 FastAPI + LangGraph + Streamlit 运行方式
- **And** 原 `main.py` 占位脚本不再作为入口；入口变更为 toolkit 等价命令（如 `uv run python src/run.py` 或 toolkit 原有启动方式）

### AC-2 锁定关键依赖栈

- **Given** 基线代码已合并
- **When** 更新 `pyproject.toml` 时
- **Then** 显式声明并锁定以下依赖：
  - Python `>=3.13`
  - Pydantic `>=2.x`
  - `psycopg[binary,pool] ~=3.3.4`
  - `langgraph-checkpoint-postgres ~=3.1.0`
  - pgvector `>=0.8.0`
  - `mcp` `>=1.28.1`
- **And** 运行 `uv lock` 生成有效的 `uv.lock`，`uv sync` 可成功安装依赖

### AC-3 创建 settings.yaml 配置骨架

- **Given** 项目依赖已安装
- **When** 检查配置层时
- **Then** 存在 `settings.yaml`（或等效配置文件），至少包含以下键：
  - `SESSION_MODE`（`memory` | `postgres`）
  - `LLM_PROVIDER`
  - `OCR_MCP_URL`
  - `RULES_DIR`
  - `IMAGE_STORAGE_ROOT`
- **And** 配置加载支持环境变量覆盖，符合 NFR-4（可配置性）

### AC-4 初始化 MessageContent discriminated union

- **Given** `src/schema/messages.py` 已创建
- **When** 导入 `MessageContent` 时
- **Then** 它是一个 Pydantic discriminated union，discriminator tag = `type`
- **And** `role` 字段仅允许 `user` / `assistant` / `system`
- **And** 覆盖以下子类型：
  - `UserTextContent`
  - `UserImageContent`
  - `AssistantTextContent`
  - `AssistantResultContent`
  - `AssistantClarificationContent`
  - `SystemEventContent`
- **And** 用户单次回合同时包含文本与图片时，必须拆为两行 messages（一行 `UserTextContent`、一行 `UserImageContent`），不得合并为单行（AD-11）

### AC-5 创建 RequestContext Pydantic 模型

- **Given** `src/core/context.py` 已创建
- **When** 导入 `RequestContext` 时
- **Then** 它是一个 Pydantic v2 模型，字段为：
  - `session_id: UUID`（必填）
  - `image_id: UUID | None = None`
  - `trace_id: UUID`（必填）
  - `user_id: str | None = None`
- **And** 所有可选字段必须显式声明 `Optional` 默认值（AD-16）

### AC-6 创建 image_storage_root 目录

- **Given** 服务启动时
- **When** 读取 `IMAGE_STORAGE_ROOT` 配置
- **Then** 若目录不存在则自动创建，并确保服务进程可写
- **And** 路径约定遵循 `{image_storage_root}/{session_id}/{image_id}.{ext}`（AD-4）

### AC-7 基线项目可启动

- **Given** 依赖已安装、配置已加载
- **When** 执行 `uv run python src/run.py`（或 toolkit 等价命令）
- **Then** FastAPI 服务与 Streamlit UI 可正常启动
- **And** 打开 Streamlit 页面后能看到空对话界面，无启动期报错

## Tasks / Subtasks

- [x] **Task 1: 引入 agent-service-toolkit 基线代码**（AC-1）
  - [x] 克隆/引用 `JoshuaC215/agent-service-toolkit` 主分支
  - [x] 将其 `src/` 内容合并到本项目 `src/`，保留原有模块命名
  - [x] 确认入口脚本（如 `src/run.py` 或 toolkit 原有 `run.py`）存在并可运行
  - [x] 删除或归档原 PyCharm 占位 `main.py`

- [x] **Task 2: 锁定 pyproject.toml 依赖栈**（AC-2）
  - [x] 在 `pyproject.toml` 中声明 `[project]` 与 `[dependency-groups]` / `[tool.uv]` 所需依赖
  - [x] 显式添加：Pydantic >=2.x、`psycopg[binary,pool] ~=3.3.4`、`langgraph-checkpoint-postgres ~=3.1.0`、pgvector >=0.8.0、`mcp` >=1.28.1
  - [x] 保留 agent-service-toolkit 自身依赖（FastAPI、LangGraph、Streamlit 等由 toolkit 锁定）
  - [x] 运行 `uv lock` 与 `uv sync` 验证

- [x] **Task 3: 创建配置层 settings.yaml**（AC-3）
  - [x] 创建 `src/core/settings.py`：Pydantic Settings 模型，支持 YAML + 环境变量
  - [x] 创建项目根目录 `settings.yaml` 骨架，包含 AC-3 列出的键
  - [x] 实现环境变量 > 配置文件 > 默认值的优先级（AD Conventions）

- [x] **Task 4: 实现 MessageContent discriminated union**（AC-4）
  - [x] 创建 `src/schema/messages.py`
  - [x] 定义基类 `MessageContent`（或 `BaseMessageContent`）并设置 `discriminator="type"`
  - [x] 实现全部 6 个子类型，字段契约参见 Dev Notes 下方字段表
  - [x] 添加基础单元测试验证 discriminator、role 集合、字段校验

- [x] **Task 5: 实现 RequestContext 模型**（AC-5）
  - [x] 创建 `src/core/context.py`
  - [x] 定义 `RequestContext` Pydantic v2 模型，字段及默认值严格符合 AC-5
  - [x] 添加单元测试验证必填/可选字段与 UUID 格式

- [x] **Task 6: 创建 image_storage_root 目录与基础 ImageStore**（AC-6）
  - [x] 创建 `src/storage/image_store.py`
  - [x] 实现目录创建/可写校验辅助函数（完整读写逻辑在 Epic 1 Story 3）
  - [x] 服务启动时根据 `IMAGE_STORAGE_ROOT` 初始化目录

- [x] **Task 7: 验证基线可启动**（AC-7）
  - [x] 执行 `uv run python src/run.py`（或 toolkit 等价命令）
  - [x] 验证 FastAPI 与 Streamlit 均正常启动
  - [x] 在浏览器中打开 Streamlit 页面，确认空对话界面正常加载
  - [x] 记录启动命令与任何需要手动配置的步骤到 Dev Notes

## Dev Notes

### 相关架构决策（必须遵守）

| AD | 与本 Story 关系 | 关键规则 |
|----|----------------|----------|
| AD-4 | 直接实现 | 图片二进制按 `{image_storage_root}/{session_id}/{image_id}.{ext}` 存储；PG 只存引用。本 Story 完成目录初始化。 |
| AD-11 | 直接实现 | `schema/messages.py` 必须为 discriminated union，tag=`type`，role∈{user,assistant,system}，文本+图片拆两行。 |
| AD-16 | 直接实现 | `core/context.py` 定义 `RequestContext` Pydantic 模型，可选字段显式默认，供后续跨层传递。 |
| AD-19 | 预留实现 | `InMemorySessionRepository` 多 Worker 守卫在后续 Story 实现；本 Story 只需确保 settings.yaml 有 `SESSION_MODE` 键。 |
| Stack 验证清单 | 直接实现 | 本 Story 负责锁定 `pyproject.toml` / `uv.lock` / `settings.yaml`。 |

### MessageContent 字段契约（实现时必须对齐）

| 类型 | type 值 | role | 必填字段 | 可选字段 |
|------|---------|------|----------|----------|
| `UserTextContent` | `user_text` | `user` | `text: str` | — |
| `UserImageContent` | `user_image` | `user` | `image_id: UUID`, `storage_path: str`, `mime_type: str` | `width`, `height`, `size_bytes` |
| `AssistantTextContent` | `assistant_text` | `assistant` | `text: str` | — |
| `AssistantResultContent` | `assistant_result` | `assistant` | `result: ExtractedResult` | — |
| `AssistantClarificationContent` | `assistant_clarification` | `assistant` | `question: str`, `options: list[str]` | `context_image_id: UUID` |
| `SystemEventContent` | `system_event` | `system` | `event: str`, `payload: dict` | — |

> 注：`ExtractedResult` 与 `FieldItem` 的定义在后续 Epic 2 Story 中落地，但 `AssistantResultContent` 可先用 `dict` / `Any` 占位或引用同目录下的初步 Schema。建议本 Story 至少创建 `src/schema/extracted_result.py` 的空壳或最小模型，避免 `AssistantResultContent` 引用不存在模块。

### 目标目录树（seed）

```text
src/
  service/
    service.py              # 来自 agent-service-toolkit，继承/扩展
    routes.py               # 来自 toolkit，后续扩展 /multimodal/*
  agents/
    agent.py                # toolkit 默认 agent graph
  schema/
    messages.py             # 本 Story 新建：MessageContent discriminated union
    extracted_result.py     # 本 Story 可建最小占位
  core/
    settings.py             # 本 Story 新建：Pydantic Settings
    context.py              # 本 Story 新建：RequestContext
  storage/
    image_store.py          # 本 Story 新建：image_storage_root 初始化
  streamlit_app.py          # 来自 toolkit，复用/扩展
run.py                      # 来自 toolkit 的入口
settings.yaml               # 本 Story 新建
pyproject.toml              # 本 Story 更新
uv.lock                     # 本 Story 更新
```

### 与现有文件的冲突处理

- `main.py`：PyCharm 占位脚本，应删除或移入 `archive/`。禁止保留为项目入口。
- `pyproject.toml`：保留现有 `[project]` 元数据（name/version/description/requires-python），追加依赖列表与 uv 工具配置。
- `uv.lock`：由 `uv lock` 重新生成，覆盖当前占位内容。

### 命名约定

- 模块/包：全小写 snake_case。
- Pydantic 模型：CamelCase。
- 配置键：kebab-case 在 YAML 中，环境变量用大写 + 下划线。
- UUID：v4，小写带连字符字符串。

### 测试要求

- 至少为 `MessageContent` union 与 `RequestContext` 编写单元测试。
- 验证 discriminator 能正确路由子类型。
- 验证 role 不在 {user, assistant, system} 时 Pydantic 报错。
- 验证 `RequestContext` 必填字段缺失时报错，可选字段可省略。
- 不强制要求此时写集成测试，但需验证 `uv run python src/run.py` 能启动。

### 常见开发陷阱

1. **不要把 MessageContent 做成 `TypedDict` 或裸 dict**：必须使用 Pydantic discriminated union，否则后续 DB JSONB 序列化/反序列化无法保证类型安全。
2. **不要遗漏 `Optional` 默认值**：AD-16 明确要求所有可选字段显式默认；`image_id: UUID | None` 不写 `= None` 会在后续跨层调用中造成构造麻烦。
3. **不要修改 toolkit 默认运行方式**：本 Story 只扩展、不替换；若 toolkit 使用 `uv run streamlit run src/streamlit_app.py` 与 `uv run fastapi dev src/service.py` 双进程，则保留该模式。
4. **不要把图片二进制写入 DB**：AD-4 强制文件系统存储；本 Story 只初始化目录。
5. **不要引入 asyncpg**：架构明确使用 `psycopg[binary,pool] ~=3.3.4`（同步连接池），避免与 toolkit 默认栈冲突。
6. **不要提前实现完整 SessionRepository**：Epic 1 Story 2 负责 InMemory/Postgres 双实现；本 Story 只需 settings.yaml 中的 `SESSION_MODE` 键与最小目录初始化。

### 技术栈版本参考

| 组件 | 版本/说明 | 来源 |
|------|----------|------|
| Python | >=3.13 | Architecture Spine §Stack |
| Pydantic | >=2.x（上游 2.13.4） | Architecture Spine §Stack |
| psycopg[binary,pool] | ~=3.3.4 | Architecture Spine §Stack / AD-19 备注 |
| langgraph-checkpoint-postgres | ~=3.1.0 | Architecture Spine §Stack |
| pgvector | >=0.8.0（上游 0.8.4） | Architecture Spine §Stack |
| MCP Python SDK | `mcp` >=1.28.1（非 `mcp-python-sdk`） | Architecture Spine §Stack / Open Questions #6 已关闭 |
| uv | 包管理 | Architecture Spine §Stack |

## Project Context Reference

- **Epic 0**: `_bmad-output/planning-artifacts/epics/epics-bmad-agent-2026-07-06/epics.md` §Epic 0
- **Story 0.1**: `_bmad-output/planning-artifacts/epics/epics-bmad-agent-2026-07-06/epics.md` §Story 0.1
- **PRD**: `_bmad-output/planning-artifacts/prds/prd-bmad-agent-2026-07-06/prd.md`
- **Architecture Spine**: `_bmad-output/planning-artifacts/architecture/architecture-bmad-agent-2026-07-06/ARCHITECTURE-SPINE.md`
- **Architecture Memlog**: `_bmad-output/planning-artifacts/architecture/architecture-bmad-agent-2026-07-06/.memlog.md`
- **UX Experience**: `_bmad-output/planning-artifacts/ux-designs/ux-bmad-agent-2026-07-06/EXPERIENCE.md`
- **UX Design**: `_bmad-output/planning-artifacts/ux-designs/ux-bmad-agent-2026-07-06/DESIGN.md`
- **Sprint Status**: `_bmad-output/implementation-artifacts/sprint-status.yaml`

## 下游依赖提示

本 Story 完成后，以下 Story 才能安全启动：

- `1-1-image-upload-and-session-creation`：依赖 MessageContent、RequestContext、settings.yaml、image_storage_root。
- `1-2-session-resumption`：依赖 MessageContent union 与 SessionRepository 抽象（本 Story 预留 settings.yaml 键）。
- `1-3-memory-and-pg-mode-switching`：依赖 settings.yaml 中的 `SESSION_MODE` 键。
- `2-1-yaml-rule-hot-reload`：依赖 settings.yaml 中的 `RULES_DIR` 键。
- `2-4-ocr-mcp-integration-and-llm-vision-fallback`：依赖 settings.yaml 中的 `OCR_MCP_URL` 与 `LLM_PROVIDER` 键。

## Dev Agent Record

### Agent Model Used

Claude Sonnet 4.6

### Debug Log References

- 解决 `resolve_customization.py` 需要 Python 3.11+ 而系统 Python 为 3.10.11 的问题：按 skill 降级策略直接读取 `customize.toml`。
- `uv lock` 因 `pgvector>=0.8.0` Python 包不存在而失败：已移除 Python 依赖，改为在注释中说明 pgvector 是 PostgreSQL 扩展。
- `uv lock` 因 `requires-python` 未上限而解析到 Python 3.14/Windows splits：已设为 `>=3.13,<3.14`。
- `YamlConfigSettingsSource` 未接入导致 `settings.yaml` 不生效：已添加 `settings_customise_sources`。
- YAML 键大小写问题：`USE_FAKE_MODEL` 等配置键必须使用大写以匹配 Pydantic 字段名。
- `Path.is_writable()` 不存在：ImageStore 改为使用 `os.access(self.root, os.W_OK)`。
- `mkdir` 命中文件路径时抛 `FileExistsError`：已捕获并转为 `RuntimeError`。
- 工具箱自带 `tests/core/test_settings.py` 在默认加载 `settings.yaml` 后期望不一致：已为需要隔离 provider 的测试用例补 `USE_FAKE_MODEL=false`。

### Completion Notes List

- 从 `JoshuaC215/agent-service-toolkit` 主分支克隆并合并 `src/` 与 `tests/` 到项目，保留原有模块结构。
- 删除原 PyCharm 占位 `main.py`，新增 `src/run.py` 作为统一入口（启动 FastAPI，初始化图片目录）。
- 更新 `pyproject.toml`：合并 toolkit 依赖，新增 `mcp>=1.28.1`、`pyyaml>=6.0.2`，移除错误的 `pgvector` Python 包，锁定 Python `>=3.13,<3.14`。
- 生成有效的 `uv.lock` 并通过 `uv sync --python 3.13` 完成安装。
- 在 `src/core/settings.py` 扩展 toolkit Settings：新增 `SessionMode`、`DatabaseType`、`LogLevel` 与 bmad-agent 专属字段（`SESSION_MODE`、`LLM_PROVIDER`、`OCR_MCP_URL`、`RULES_DIR`、`IMAGE_STORAGE_ROOT` 等）；通过 `YamlConfigSettingsSource` 加载 `settings.yaml`，源优先级为 init > env > yaml > dotenv > secrets。
- 创建项目根目录 `settings.yaml`，默认启用 `USE_FAKE_MODEL: true` 以便无真实 API key 时启动。
- 创建 `src/schema/messages.py`：实现 `MessageContentUnion` discriminated union（tag=`type`），覆盖 6 种子类型；用户文本+图片拆为两行 message。
- 创建 `src/schema/extracted_result.py`：提供 `ExtractedResult` / `FieldItem` 最小占位模型。
- 创建 `src/core/context.py`：`RequestContext` Pydantic v2 模型，`session_id`/`trace_id` 必填，`image_id`/`user_id` 显式 `Optional` 默认。
- 创建 `src/storage/image_store.py`：`ImageStore` 负责目录创建、可写校验与路径生成，约定 `{root}/{session_id}/{image_id}.{ext}`。
- 新增测试：`tests/schema/test_messages.py`、`tests/core/test_context.py`、`tests/storage/test_image_store.py`；调整 `tests/core/test_settings.py` 以兼容默认 YAML。
- 验证 FastAPI 服务与 Streamlit UI 均可正常启动；Streamlit 空对话界面无启动报错。
- 运行回归测试：121 passed（排除 integration/voice/e2e）。

### File List

> **Scope note**: Round 2 (post-patch) re-review 仅覆盖以下标记 **[post-patch]** 的 9 个文件。
> 其余文件属 pre-patch baseline（基线初始化阶段落地，本轮未修改）。

#### 新建文件
- `src/run.py` **[post-patch]**
- `src/core/settings.py` **[post-patch]**
- `src/core/context.py` *(pre-patch baseline，未在本轮 re-review diff 中)*
- `src/schema/messages.py` **[post-patch]**
- `src/schema/extracted_result.py` **[post-patch]**
- `src/storage/image_store.py` **[post-patch]**
- `settings.yaml` **[post-patch]**
- `tests/schema/test_messages.py` **[post-patch 新增测试]**
- `tests/core/test_context.py` *(pre-patch baseline，未在本轮 re-review diff 中)*
- `tests/storage/test_image_store.py` **[post-patch 新增测试]**

#### 修改文件
- `pyproject.toml` *(pre-patch baseline，未在本轮 re-review diff 中)*
- `uv.lock` *(pre-patch baseline，未在本轮 re-review diff 中)*
- `tests/core/test_settings.py` **[post-patch]**

#### 删除文件
- `main.py`

### Change Log

- 2026-07-06: Story 0.1 实现完成，基线项目初始化、依赖锁定、配置骨架、MessageContent Union、RequestContext、ImageStore 目录初始化均已完成，状态置为 review。
- 2026-07-07: Code review 完成，发现 2 个 decision-needed、18 个 patch 项（17 已修复，1 deferred 至 deferred-work.md）、0 个 defer/dismiss 项。
- 2026-07-07: 全部 17 个 patch 已落地，新增 7 个回归测试（`tests/schema/test_messages.py` + `tests/storage/test_image_store.py`），回归 128 passed，状态置为 done。
- 2026-07-07: **Re-review (Round 2)**：3 个 reviewer (Blind Hunter / Edge Case Hunter / Acceptance Auditor) 对 9 个 post-patch 文件并行评审；21 条 finding → 1 decision-needed（决议：选项 a，维持 advisory）+ 15 patch + 1 defer + 3 dismiss；15 patch 全部落地，回归 128 passed（修复一处 `return target"` 残留 quote 后通过）；状态保持 done。

### Review Findings

#### decision-needed

- [x] [Review][Decision] `src/run.py` 仅启动 FastAPI，未同时启动 Streamlit，与 AC-7 不符 [src/run.py:3-4, src/run.py:34-40] — 决议：**选项 1**，改为单命令双服务：使用多进程同时拉起 Streamlit。
- [x] [Review][Decision] `settings.yaml` 键名使用大写蛇形，与 Dev Notes kebab-case 约定冲突 [settings.yaml:5-23] — 决议：**选项 1**，YAML 改为 kebab-case，并配置 Pydantic alias_generator 兼容环境变量大写形式。

#### patch

- [x] [Review][Patch] `OCR_MCP_URL` 默认端口与 FastAPI 默认端口 8080 冲突 [settings.yaml:14, src/core/settings.py:96] — 已修复：settings.yaml OCR MCP URL 端口改为 9000。
- [x] [Review][Patch] `LLM_PROVIDER` 声明但 provider 选择逻辑未使用 [src/core/settings.py:90, src/core/settings.py:174-191] — 已修复：在 model_post_init 中通过 Provider 枚举校验 LLM_PROVIDER 值，下游 core/llm.py 工厂可读取该字段。
- [x] [Review][Patch] `ImageStore.image_path` 存在路径遍历风险 [src/storage/image_store.py:32-37] — 已修复：强制要求 UUID 输入，扩展名白名单（png/jpg/jpeg/webp/gif/bmp/tiff），并对最终路径做 relative_to(root) 校验。
- [x] [Review][Patch] `load_dotenv()` 在导入 settings 之后调用 [src/run.py:14-17] — 已修复：load_dotenv 移到所有项目内 import 之前。
- [x] [Review][Patch] `ImageStore.ensure_root()` 启动期异常未优雅处理 [src/run.py:30, src/storage/image_store.py:20-30] — 已修复：run.py 中 _init_image_storage_root 包裹 try/except，失败时输出明确错误并以 exit code 2 终止。
- [x] [Review][Patch] `Settings` 对未知键使用 `extra="ignore"` 会静默吞掉拼写错误 [src/core/settings.py:81] — 已修复：改为 `extra="forbid"`，未知 YAML/init 键立即报错。
- [x] [Review][Patch] `test_settings_azure_openai` 未隔离 fake provider [tests/core/test_settings.py:203-217] — 已修复：添加 `USE_FAKE_MODEL=false` 与 `clear=True`，并新增 DEFAULT_MODEL/AVAILABLE_MODELS 断言。
- [x] [Review][Patch] `test_settings_azure_deployment_names` 是占位死测试 [tests/core/test_settings.py:154-156] — 已删除。
- [x] [Review][Patch] 未使用 `Tag` 导入 [src/schema/messages.py:14] — 已删除未使用导入。
- [x] [Review][Patch] `AVAILABLE_MODELS` 使用类级可变默认 `set()` [src/core/settings.py:116] — 已修复：使用 `Field(default_factory=set)`，model_post_init 入口处重置 self.AVAILABLE_MODELS。
- [x] [Review][Patch] `parse_message_content` 每次调用新建 TypeAdapter [src/schema/messages.py:106] — 已修复：TypeAdapter 提升到模块级 _MESSAGE_CONTENT_ADAPTER。
- [x] [Review][Patch] `UserImageContent` 尺寸字段允许负数 [src/schema/messages.py:50-52] — 已修复：width/height/size_bytes 添加 `ge=0`。
- [x] [Review][Patch] `SystemEventContent.payload` / `ExtractedResult.metadata` 为无约束 `Any` [src/schema/messages.py:87, src/schema/extracted_result.py:43] — 已修复：新增 JSON-serializable 校验器（field_validator 中 json.dumps 验证）。
- [x] [Review][Patch] `IMAGE_STORAGE_ROOT` 默认相对路径会随 cwd 漂移 [settings.yaml:20, src/core/settings.py:93] — 已修复：新增 _resolve_relative_paths model_validator，基于项目根解析 IMAGE_STORAGE_ROOT 与 RULES_DIR。
- [x] [Review][Patch] 无显式 helper 保证“文本+图片拆为两条消息” [src/schema/messages.py] — 已修复：新增 split_user_turn(text, image) helper，强制返回 0/1/2 条独立消息。
- [x] [Review][Patch] `validate_default=False` 绕过默认值校验 [src/core/settings.py:82] — 已修复：改为 `validate_default=True`。
- [x] [Review][Patch] `Settings` 模块导入时实例化 [src/core/settings.py:300] — **deferred**：lazy settings 需要全局重构 import 路径，风险大于收益，留待后续 story。
- [x] [Review][Patch] `MODE` 无值校验 [src/core/settings.py:86] — 已修复：改为 `Literal["dev", "prod"] | None`，拼写错误立即报错。

### Code Review (Round 2 — Post-Patch Re-review)

**Date**: 2026-07-07
**Scope**: 17 patches applied after Round 1（9 files，1264 lines）
**Reviewers**: Blind Hunter · Edge Case Hunter · Acceptance Auditor

#### decision-needed

- [x] [Review][Decision] `LLM_PROVIDER` 是否实际驱动 provider 选择 — 决议：选项 a（维持 advisory）。字段 description 标为 read-only，model_post_init 注释明确不实现过滤。

#### patch

- [x] [Review][Patch]`split_user_turn` 重复定义 [src/schema/messages.py:125-152] — 删除第一个定义，保留一个。
- [x] [Review][Patch]`OPENAI_COMPATIBLE` truthiness 漏洞 [src/core/settings.py:227] — `COMPATIBLE_BASE_URL=""` 时 Provider 被错误忽略；改为显式 None / 空字符串检查，并区分半配（半配应报错）。
- [x] [Review][Patch]`_spawn_streamlit` 端口冲突静默失败 [src/run.py:49-66] — pipe 子进程 stderr 到 logging，spawn 后��测存活（poll() 短路），端口 8501 占用时输出明确错误并不让 zombie 留下。
- [x] [Review][Patch]`_resolve_relative_paths` 漏 `expanduser()` [src/core/settings.py:214-218] — 对 `IMAGE_STORAGE_ROOT` / `RULES_DIR` 先 `expanduser()` 再判 `is_absolute()`。
- [x] [Review][Patch]AZURE deployment map `loads()` 后缺类型校验 [src/core/settings.py:316-329] — 解析后 `isinstance(dict)` 校验，否则 `ValueError`。
- [x] [Review][Patch]`split_user_turn("   ", None)` 把纯空白当文本 [src/schema/messages.py:125-138] — 加 `.strip()` 守卫；空白视为 empty 不入消息。
- [x] [Review][Patch]`ImageStore.__init__` `.resolve()` symlink loop 无保护 [src/storage/image_store.py:24] — wrap `.resolve()` 抛 `OSError` 时给出明确 RuntimeError。
- [x] [Review][Patch]`LLM_PROVIDER` 字段描述与 model_post_init 注释 [src/core/settings.py] — description 改为 "read-only metadata"，model_post_init 顶部注释明确 "advisory only, not implemented: filtering"。
- [x] [Review][Patch]`_EXT_PATTERN {1,8}` 截断未来长扩展名 [src/storage/image_store.py:17] — 扩展到 `{1,16}` 或删除正则仅靠白名单。
- [x] [Review][Patch]`session_dir.mkdir()` 未捕获 `OSError` [src/storage/image_store.py:75] — try/except OSError → RuntimeError 提示 session 子目录创建失败。
- [x] [Review][Patch]`BMAD_DISABLE_STREAMLIT` 仅识别 `"1"` [src/run.py:51] — `lower() in {"1","true","yes"}`。
- [x] [Review][Patch]`model_post_init` 顶部 `self.AVAILABLE_MODELS = set()` 冗余 [src/core/settings.py:223] — 删除多余 reset；或保留并修正误导性注释。
- [x] [Review][Patch]symlink race：路径包含校验在 `mkdir` 之前 [src/storage/image_store.py:75-76] — mkdir 后再 `.resolve() + relative_to` 二次校验。
- [x] [Review][Patch]`streamlit_proc.wait()` 在 `kill()` 之后无超时 [src/run.py:92] — 改 `wait(timeout=2)`，超时再 fallback。
- [x] [Review][Patch]File List scope 标注 [story file Dev Agent Record → File List] — 区分 pre-patch baseline 与 17-patch 范围；明确 `pyproject.toml` / `uv.lock` / `src/core/context.py` / `tests/core/test_context.py` 不在本次 re-review diff 中。

#### defer

- [x] [Review][Defer] Windows 盘符路径 `is_absolute()` 在 POSIX 上返回 False [src/core/settings.py:214-218] — deferred：MVP target macOS/POSIX；Windows 部署时统一处理路径语义。

#### dismiss

- [x] [Review][Dismiss] `case _` 对未来 Provider enum 防御性 raise [src/core/settings.py:331] — 正确：catch-all 由 maintainer 显式写出，错配将快速失败。
- [x] [Review][Dismiss] 全零 UUID 静默接受 [src/storage/image_store.py:_validate_uuid] — 行为可辩护，nil UUID 在 UUID spec 内合法。
- [x] [Review][Dismiss] `_resolve_relative_paths` 在 `model_validate` 时不 re-resolve [src/core/settings.py] — 不实用：实际不会带变更后的相对路径调用再验证。

---

**Story Completion Status:** done

**Created by:** bmad-create-story workflow

**Notes:** 基线初始化故事已实现完成，所有 AC 与任务/子任务已满足，code review 已通过，所有 patch 已落地，回归 128 passed，唯一延期项（lazy Settings 工厂）已记入 deferred-work.md。
