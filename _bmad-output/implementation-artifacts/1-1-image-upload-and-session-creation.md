---
baseline_commit: NO_VCS
status: review
---

# Story 1.1: 图片上传与会话创建

Status: review

## Story

As a 企业内部员工，
I want 在 Streamlit 对话页面使用 `st.file_uploader` 上传一张图片（可选附带文字指令），
So that 系统生成 `image_id` 与 `session_id`，将图片保存到本地文件系统，并在消息流中保留上传记录。

## 背景与上下文

本 Story 是 Epic 1（多模态会话初始化）的第一站，建立"用户上传图片 → 创建/绑定会话 → 写入消息"的端到端最小闭环。后续 Story 1.2（会话恢复）与 1.3（内存/PG 模式切换）将在此基础上扩展会话生命周期与 Repository 抽象。

前置依赖（已由 Story 0.1 完成）：
- `pyproject.toml` / `uv.lock` / `settings.yaml` 已锁定，依赖栈可重现。
- `IMAGE_STORAGE_ROOT`（settings.yaml + env）已就绪；`_resolve_relative_paths()` 已基于项目根解析相对路径（settings.py:212-230）。
- `image_storage_root` 启动期通过 `ImageStore.ensure_root()` 自动创建并验证可写（run.py:40-46）。
- `src/schema/messages.py` 中 `MessageContent` discriminated union 已实现，`UserImageContent` / `UserTextContent` / `split_user_turn()` 均已可用。
- `src/core/context.py` 中 `RequestContext`（session_id / image_id / trace_id / user_id）已实现（AD-16）。
- `src/storage/image_store.py` 中 `ImageStore.image_path()` 已实现路径沙箱与扩展名白名单（含路径遍历二次防御），但**尚未实现实际写盘方法**。

本 Story 实现范围严格限定于"上传 → 保存 → 持久化消息"这一最小闭环：
- **不**实现 RuleEngine / OCR / LLM 兜底（Epic 2 范围）。
- **不**实现多轮澄清交互（Epic 3 范围）。
- **不**实现 PG 向量模式（Story 1.3 范围）；但 AD-8 抽象必须一次性落地，使 Story 1.3 只需新增 `PostgresSessionRepository` 即可，无需再次重构接口。
- **不**实现 AD-19（单进程守卫）的完整启动期拒绝逻辑（Story 1.3 范围），但 `InMemorySessionRepository` 必须以**进程内单例**方式持有，以便 Story 1.3 接入时无需改动现有调用方。

## Acceptance Criteria

### AC-1 基线项目就绪 + 图片上传成功

- **Given** Story 0.1 已完成（`pyproject.toml` / `uv.lock` / `settings.yaml` 已锁定；`MessageContent` discriminated union 已初始���；`image_storage_root` 目录已创建且可写）
- **When** 用户通过 `st.file_uploader`（位于输入区域上方）选择一张 ≤ 10 MB 的 JPG / PNG / WebP / GIF 图片
- **Then** 服务端接口生成 `image_id: UUID` 与 `session_id: UUID`（若调用方未提供则新建；提供则沿用）
- **And** 图片按 `{image_storage_root}/{session_id}/{image_id}.{ext}` 写入本地文件系统（AD-4）
- **And** 在 `messages` 表中写入一条 `UserImageContent`（discriminator `type="user_image"`），其 `storage_path` 等于上一步写入的实际路径
- **And** 接口返回 `{ session_id: UUID, image_id: UUID, storage_path: str, mime_type: str }`，HTTP 200

### AC-2 文本+图片拆分为两条消息（AD-11）

- **Given** 用户在上传时同时填写了文字指令（非空、非纯空白）
- **When** 图片保存成功后
- **Then** 在 `messages` 表中**额外**写入一条 `UserTextContent`（discriminator `type="user_text"`），与图片消息**不合并为单行**（AD-11）
- **And** 调用 `schema.messages.split_user_turn(text, image)` 实现拆分；纯空白文本（`text.strip() == ""`）不产生 `UserTextContent`
- **And** 两条消息的写入顺序：先 `UserImageContent`，后 `UserTextContent`（图片在前、文本在���，与 EXPERIENCE.md Key Flow 1 一致）

### AC-3 格式与大小校验失败统一返回错误

- **Given** 用户尝试上传一张图片
- **When** 出现以下任一情况时
  - 文件扩展名不在白名单（`png | jpg | jpeg | webp | gif | bmp | tiff | heic | heif`）
  - 文件 MIME 类型与扩展名不匹配（例如声称 `.png` 但 `Content-Type` 为 `image/svg+xml`）
  - 文件大小 > 10 MB
- **Then** 接口返回 HTTP 400 + 统一错误信封 `{ "error_code": "UPPER_SNAKE", "message": "human readable", "detail": {...} }`
- **And** **不**生成 `image_id`，**不**创建会话，**不**在文件系统写入任何文件
- **And** `error_code` 取值固定为 `INVALID_IMAGE_FORMAT` / `MIME_MISMATCH` / `IMAGE_TOO_LARGE` 之一

### AC-4 SessionRepository 抽象（AD-8）+ InMemory 实现

- **Given** 本 Story 需要持久化消息
- **When** 引入会话存储层时
- **Then** 创建 `src/memory/session_repository.py`，定义抽象基类 `SessionRepository`，至少包含以下方法（每个方法第一个参数均为 `RequestContext`，AD-16）：
  - `async get_or_create_session(ctx: RequestContext) -> Session`
  - `async append_message(ctx: RequestContext, content: MessageContentUnion) -> None`
  - `async load_messages(ctx: RequestContext) -> list[MessageContentUnion]`
- **And** 在同一文件内提供 `InMemorySessionRepository` 实现，使用 `dict[UUID, list[MessageContentUnion]]` 存储
- **And** `InMemorySessionRepository` 必须以**进程内单例**方式持有（`get_in_memory_session_repository()`），多 worker 共享同一字典（Story 1.3 引入 AD-19 单进程守卫，本 Story 仅保证单例语义正确）
- **And** `PostgresSessionRepository` 在本 Story 内**仅声明占位 stub**（继承 `SessionRepository`、每个方法 `raise NotImplementedError("Story 1.3")`），供 Story 1.3 实现
- **And** 在 `src/memory/__init__.py` 暴露 `build_session_repository(settings: Settings) -> SessionRepository` 工厂，按 `settings.SESSION_MODE` 选择实现

### AC-5 Service 层是唯一 `append_message` 调用方（AD-10）

- **Given** 上传接口需调用 `SessionRepository.append_message()`
- **When** 设计调用边界时
- **Then** `src/service/service.py` 中的上传 endpoint 是唯一持有 `SessionRepository` 实例并调用 `append_message()` 的位置
- **And** RuleEngine / LangGraph 节点（当前尚未引入，本 Story 不实现）在本 Story 范围内不直接访问 Repository
- **And** `append_message()` 的调用顺序为：先 `UserImageContent`、后 `UserTextContent`（与 AC-2 一致）

### AC-6 Streamlit UI 集成（UX-DR8 + UX-DR9）

- **Given** 后端 upload endpoint 已就绪
- **When** 用户在 Streamlit 对话页面操作时
- **Then** `st.file_uploader` 出现在输入区域上方（与 `st.chat_input` 配合），支持 JPG/PNG/WebP/GIF + 上限 10 MB（Streamlit 原生 `type` 与 `accept` 参数）
- **And** 上传控件带 `label` 参数说明用途（a11y，UX-DR9）
- **And** 用户选择文件后，先在对话流中显示该图片的 user 消息（含缩略图），同时在输入区保留引用
- **And** 用户按 Enter 发送时，文件字节流 + session_id 一起提交到后端 endpoint
- **And** 当后端返回格式/大小错误时，在对话流中显示统一错误提示（assistant 消息或 `st.toast`），不丢失已选文件引用

### AC-7 路径安全与扩展名白名单复用 Story 0.1 防御

- **Given** Story 0.1 已在 `ImageStore.image_path()` 中实现 UUID 校验 + 扩展名白名单 + 路径遍历二次防御
- **When** 本 Story 实现 `ImageStore.save()` 写盘方法时
- **Then** **复用** `image_path()` 完成路径生成与所有防御（不绕过、不重写校验）
- **And** `save()` 在写盘前再次调用 `image_path()`，并捕获 `OSError` 转为 `RuntimeError`，与 Story 0.1 风格一致（image_store.py:25-31）
- **And** 写盘采用**非原子但安全**的策略���写入临时文件 `.tmp` 后 `os.replace()` 到目标路径，避免半写文件被读（防御并发读崩溃）
- **And** 单元测试覆盖：合法写入、UUID 不合法拒绝、扩展名不在白名单拒绝、大小超限拒绝（由 Service 层把关，不在 ImageStore 内重做大小校验以避免重复）

## Tasks / Subtasks

### 任务组 A：ImageStore 写盘方法（AC-7）

- [x] A1（AC-7）在 `src/storage/image_store.py` 新增 `save(session_id, image_id, ext, data: bytes) -> Path`
  - [x] A1.1 复用 `image_path()` 生成目标路径（含 UUID + 扩展名校验 + 路径防御）
  - [x] A1.2 写入临时文件 `target.with_suffix(target.suffix + ".tmp")` 后 `os.replace()` 到目标路径
  - [x] A1.3 `data` 为空时拒绝（`ValueError("empty data")`），避免 0 字节文件
  - [x] A1.4 捕获 `OSError` 转 `RuntimeError`，与 `__init__` 风格一致

### 任务组 B：SessionRepository 抽象与 InMemory 实现（AC-4）

- [x] B1（AC-4）创建 `src/memory/session_repository.py`
  - [x] B1.1 定义 `Session` Pydantic 模型：`{ session_id: UUID, created_at: datetime, messages: list[MessageContentUnion] }`
  - [x] B1.2 定义 `SessionRepository` ABC，含 AC-4 三个抽象方法（每个方法第一参数为 `RequestContext`）
  - [x] B1.3 实现 `InMemorySessionRepository`，使用 `dict[UUID, list[MessageContentUnion]]` 存储
  - [x] B1.4 实现 `get_in_memory_session_repository() -> InMemorySessionRepository` 单例工厂
  - [x] B1.5 提供 `PostgresSessionRepository` stub（继承 ABC，每个方法 `raise NotImplementedError("Story 1.3")`）
- [x] B2（AC-4）在 `src/memory/__init__.py` 暴露 `build_session_repository(settings) -> SessionRepository`
  - [x] B2.1 按 `settings.SESSION_MODE` 选择实现：memory → 单例 InMemory；postgres → PostgresSessionRepository stub
  - [x] B2.2 在 `__all__` 列表中导出新符号

### 任务组 C：Service 层 upload endpoint（AC-1 / AC-2 / AC-3 / AC-5）

- [x] C1（AC-3）在 `src/service/utils.py` 新增校验函数
  - [x] C1.1 `validate_image_upload(filename: str, content_type: str, size_bytes: int) -> tuple[str, str]`：返回 `(canonical_ext, mime_type)`，失败时抛 `InvalidImageFormatError` / `MimeMismatchError` / `ImageTooLargeError`
  - [x] C1.2 错误类继承同一基类 `UploadValidationError`，携带 `error_code` 与 `detail` 字段以构造 AC-3 错误信封
  - [x] C1.3 `MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024` 常量（10 MB，UX-DR8）
  - [x] C1.4 MIME ↔ ext 映射表：`.png ↔ image/png`、`.jpg/.jpeg ↔ image/jpeg`、`.webp ↔ image/webp`、`.gif ↔ image/gif` 等
- [x] C2（AC-1/AC-2/AC-3/AC-5）在 `src/service/service.py` 新增 `POST /sessions/{session_id}/upload-image` endpoint
  - [x] C2.1 接受 `multipart/form-data`：字段 `file`（UploadFile）+ `text`（可选 form 字段）+ `session_id`（路径参数）
  - [x] C2.2 调用 C1 校验函数；失败时返回 HTTP 400 + 统一错误信封
  - [x] C2.3 通过 `build_session_repository(settings)` 获取 Repository 实例（Service 层单例，复用 lifespan 中的实例）
  - [x] C2.4 生成 `trace_id = uuid4()`，构造 `RequestContext` 并调用 `repo.get_or_create_session(ctx)`
  - [x] C2.5 调用 `ImageStore(...).save(ctx.session_id, image_id, ext, data)`（image_id 现生成）
  - [x] C2.6 构造 `UserImageContent` 并调用 `repo.append_message(ctx, image_content)`
  - [x] C2.7 当 `text` 非空非纯空白时，调用 `split_user_turn(text, None)` 并对每条 `UserTextContent` 依次 `append_message`
  - [x] C2.8 返回 `{ session_id, image_id, storage_path, mime_type }` JSON，HTTP 200
- [x] C3（AC-5）确保 endpoint 是 Service 层中**唯一**调用 `append_message` 的位置
  - [x] C3.1 在 `src/service/service.py` 顶部添加注释明确 AD-10 约束
  - [x] C3.2 在 `tests/` 加 `grep` 守卫测试：禁止 `src/agents/`、`src/storage/`、`src/memory/` 等模块调用 `append_message`（白名单仅 `src/service/`）

### 任务组 D：Streamlit UI 集成（AC-6）

- [x] D1（AC-6）在 `src/streamlit_app.py` 中加入图片上传控件
  - [x] D1.1 在 `main()` 中、初始化 thread_id 之后、聊天流之前，调用 `st.file_uploader(label="上传图片（可选）", type=["jpg","jpeg","png","webp","gif"], accept_multiple_files=False)`
  - [x] D1.2 上传成功后立即在 `st.session_state.messages` 中插入一条本地 `UserImageContent` 占位（仅含 image_id + storage_path，等后端返回后回填）
  - [x] D1.3 在 `st.chat_input` 提交时：若有图片，先 `POST /sessions/{session_id}/upload-image`；再用返回的 `image_id` 调用 `AgentClient` 发起会话
  - [x] D1.4 后端返回 400 时，在对话流中以 assistant 消息展示错误信息（文案与 EXPERIENCE.md 统一错误文案对齐；本 Story 仅展示通用“图片处理失败，请检查格式或大小”）
- [x] D2（AC-6）UX-DR6 提示（仅当后端 `SESSION_MODE=memory` 时显示）
  - [x] D2.1 Streamlit 启动时调用 `agent_client.info` 获取 SESSION_MODE 提示
  - [x] D2.2 当 SESSION_MODE=memory 时在对话流顶部插入 `st.info("当前为本地验证模式，刷新页面或重启服务后会话将丢失。", icon="⚠️")`
  - [x] D2.3 提示需带 `role="status"` 语义（Streamlit `st.info` 默认满足）

### 任务组 E：测试覆盖

- [x] E1 在 `tests/storage/test_image_store.py` 扩展
  - [x] E1.1 `test_save_writes_bytes`：写入 PNG 字节后文件存在且大小一致
  - [x] E1.2 `test_save_uses_atomic_replace`：写盘后无 `.tmp` 文件残留
  - [x] E1.3 `test_save_rejects_empty_data`：空 bytes 抛 `ValueError`
  - [x] E1.4 `test_save_rejects_invalid_uuid`：沿用 `image_path()` 防御
  - [x] E1.5 `test_save_rejects_unknown_extension`：沿用 `_ALLOWED_EXTS` 白名单
- [x] E2 在 `tests/memory/test_session_repository.py` 新增
  - [x] E2.1 `test_in_memory_get_or_create_returns_same_session`：同 session_id 两次调用返回同一对象
  - [x] E2.2 `test_in_memory_append_message_persists`：`append_message` 后 `load_messages` 能取回
  - [x] E2.3 `test_in_memory_append_message_order_preserved`：顺序与追加��序一致
  - [x] E2.4 `test_in_memory_is_singleton`：两次调用 `get_in_memory_session_repository()` 拿到同一实例
  - [x] E2.5 `test_postgres_stub_raises_not_implemented`：每个方法调用抛 `NotImplementedError`，错误信息含 "Story 1.3"
  - [x] E2.6 `test_build_session_repository_returns_in_memory_for_memory_mode`
  - [x] E2.7 `test_build_session_repository_returns_postgres_stub_for_postgres_mode`
- [x] E3 在 `tests/service/test_upload_endpoint.py` 新增
  - [x] E3.1 `test_upload_happy_path`：JPG + text 同时上传 → 200 + 返回正确字段
  - [x] E3.2 `test_upload_image_only`：仅图片 → 仅写入 1 条 `UserImageContent`
  - [x] E3.3 `test_upload_text_only_or_whitespace`：`text` 纯空白 → 不写入 `UserTextContent`
  - [x] E3.4 `test_upload_rejects_invalid_extension`：`.exe` → 400 + `INVALID_IMAGE_FORMAT`
  - [x] E3.5 `test_upload_rejects_mime_mismatch`：声明 `.png` 但 `Content-Type: image/svg+xml` → 400 + `MIME_MISMATCH`
  - [x] E3.6 `test_upload_rejects_oversized`：> 10 MB → 400 + `IMAGE_TOO_LARGE`
  - [x] E3.7 `test_upload_creates_new_session_when_no_session_id`：路径参数为空时新建
  - [x] E3.8 `test_upload_reuses_existing_session`：路径参数已存在时复用
  - [x] E3.9 `test_upload_writes_image_to_disk`：调用后文件实���写入
  - [x] E3.10 `test_upload_atomic_no_partial_file`：上传中途失败后无半写文件
- [x] E4 在 `tests/schema/test_messages.py` 扩展（如有缺失）
  - [x] E4.1 `test_split_user_turn_returns_two_messages_for_text_and_image`
  - [x] E4.2 `test_split_user_turn_skips_whitespace_text`
  - [x] E4.3 `test_user_image_content_round_trip_via_parse_message_content`

### 任务组 F：注册与回归

- [x] F1 在 `src/memory/__init__.py` 导出新符号
- [x] F2 在 `tests/conftest.py` 增加 `client` fixture（FastAPI `TestClient`）
  - [x] F2.1 复用 lifespan 与 settings；提供 fixture 让 endpoint 测试能挂载 app
- [x] F3 运行完整测试套件：`uv run pytest tests/ -q`，要求 100% 通过且无新增警告
- [x] F4 运行 lint（如 `ruff check src/ tests/`），要求无新增 warning

## Dev Notes

### 架构约束（来自 `ARCHITECTURE-SPINE.md`）

- **AD-4**：图片路径约定 `{image_storage_root}/{session_id}/{image_id}.{ext}` —— 已在 `image_store.image_path()` 实现，本 Story 仅复用。
- **AD-8**：`SessionRepository` 抽象 + `InMemory` / `Postgres` 实现 —— 本 Story 落地抽象与 InMemory 实现，Postgres stub 留 Story 1.3。
- **AD-10**：Service 层是唯一 `append_message` 调用方 —— 任务 C3 含静态守卫测试。
- **AD-11**：`MessageContent` discriminator tag = `type`，单回合文本与图片拆分为两条消息 —— 复用 `split_user_turn()`。
- **AD-16**：`RequestContext` 跨层显式传递 —— `SessionRepository` 每个方法第一参数均为 `RequestContext`。
- **AD-19**：InMemory 模式单进程守卫 —— **本 Story 仅保证单例语义**，完整启动期拒绝逻辑由 Story 1.3 落地。

### 前置 Story 学习（来自 Story 0.1）

- **不要重写已有防御**：Story 0.1 已在 `image_path()` 实现 UUID + 白名单 + 路径遍历二次防御；本 Story 写盘必须复用，不绕过。
- **错误风格一致**：`RuntimeError` 用于"环境/IO 失败"（如 `ensure_root`、`__init__`），`ValueError` 用于"输入非法"（如 `_validate_uuid`、`_validate_ext`）。新方法遵循同样语义。
- **测试模式**：`tests/storage/test_image_store.py` 已建立 `class TestImageStore:` 风格；新测试用 `tempfile.TemporaryDirectory()` + 显式断言路径与文件存在。
- **配置可注入**：`ImageStore(root)` 接收路径字符串便于测试；`build_session_repository(settings)` 同理，便于 fixture 替换。
- **Streamlit 客户端**：`src/streamlit_app.py` 已使用 `AgentClient(base_url=agent_url)` 与后端通信；上传 endpoint 应挂载在同一 FastAPI app 上，由 `AgentClient` 通过同一 `base_url` 访问，避免跨服务。

### 关键设计选择

1. **为什么 `InMemorySessionRepository` 用进程内单例？**
   - 后续 Story 1.3 引入 AD-19 单进程守卫时，所有 worker 共享同一内存字典无歧义。
   - 多进程并发场景下 `dict` 本身不是线程安全的（Python GIL 保护原子操作，但复合操作非原子）—— 本 Story 接受这一限制，Story 1.3 的单进程守卫会规避。
   - 单例通过模块级全局变量 + `get_in_memory_session_repository()` 工厂实现（与 Story 0.1 的 `_MESSAGE_CONTENT_ADAPTER` 模式一致：messages.py:117）。

2. **为什么 `save()` 用临时文件 + `os.replace()`？**
   - 防御并发读崩溃：图片被另一个请求读取时，写盘中途崩溃不会留下半写文件。
   - `os.replace()` 在 POSIX 上原子，在 Windows 上自 Python 3.3 也原子（NTFS）。
   - 与 Story 0.1 路径防御形成纵深：UUID 校验挡恶意输入、原子写盘挡写盘中途失败。

3. **为什么 MIME ↔ ext 映射表要白名单校验？**
   - 攻击者可上传 `.exe` 重命名为 `.png`，扩展名通过但实际 MIME 类型不匹配。
   - 浏览器与 Python `mimetypes.guess_type` 可能给出不一致结果；以显式映射表为权威。

4. **为什么不复用 LangGraph checkpoint？**
   - LangGraph checkpoint 设计为运行期 ephemeral 状态（AD-17），不持久化完整 messages 列表。
   - `SessionRepository` 是应用层持久化抽象，与 LangGraph 完全解耦。
   - Story 1.5 会处理 checkpoint ↔ DB 对账；本 Story 不引入 checkpoint。

5. **`PostgresSessionRepository` 为什么只写 stub？**
   - Story 1.3 才需要实际 PG 连接；本 Story 提供接口与 factory 分支，避免 Story 1.3 时再次大改。
   - stub 抛 `NotImplementedError("Story 1.3")`，错误信息明确指向后续 Story，便于维护者快速定位。

### 项目结构注意事项

- `src/memory/__init__.py` 当前只导出 LangGraph 相关符号（`initialize_database`、`initialize_store`）。本 Story 需在不破坏现有导入的前提下追加 `build_session_repository`、`SessionRepository`、`InMemorySessionRepository`、`get_in_memory_session_repository`。
- `src/service/service.py` 当前 endpoint 在 `router` 上注册；新 endpoint 加在同一 `router` 上即可享受 `verify_bearer` 鉴权。
- `tests/conftest.py` 当前仅提供 `mock_env` fixture；Task F2 需新增 `client` fixture 供 endpoint 测试使用，复用 lifespan。
- 路径全部相对项目根（`/Users/bebm/PycharmProjects/bmad-agent`）。

### Testing 标准摘要

- 单元测试：`tests/storage/`、`tests/memory/`、`tests/schema/` 已建类风格（`class TestXxx:`），保持一致。
- Endpoint 测试：`tests/service/` 已存在；用 FastAPI `TestClient` + lifespan。
- 守卫测试：Task C3.2 用 `pytest` + `pathlib.Path.glob` 扫描 `src/`，对匹配的非白名单文件 `grep append_message`，命中即 fail。
- 回归命令：`uv run pytest tests/ -q`（全量，128+ 测试当前基线）。
- Lint 命令：`uv run ruff check src/ tests/`（项目当前使用 ruff，按既有规则）。

### References

- [Source: `_bmad-output/planning-artifacts/epics/epics-bmad-agent-2026-07-06/epics.md#Story 1.1`] — 用户故事与 BDD 格式 AC。
- [Source: `_bmad-output/planning-artifacts/epics/epics-bmad-agent-2026-07-06/epics.md#FR-1, FR-2, FR-3`] — AC-1/AC-2/AC-6 的需求来源。
- [Source: `_bmad-output/planning-artifacts/architecture/architecture-bmad-agent-2026-07-06/ARCHITECTURE-SPINE.md#AD-4`] — 图片路径约定。
- [Source: `_bmad-output/planning-artifacts/architecture/architecture-bmad-agent-2026-07-06/ARCHITECTURE-SPINE.md#AD-8`] — SessionRepository 抽象。
- [Source: `_bmad-output/planning-artifacts/architecture/architecture-bmad-agent-2026-07-06/ARCHITECTURE-SPINE.md#AD-10`] — Service 是唯一 append_message 调用方。
- [Source: `_bmad-output/planning-artifacts/architecture/architecture-bmad-agent-2026-07-06/ARCHITECTURE-SPINE.md#AD-11`] — 文本/图片拆分。
- [Source: `_bmad-output/planning-artifacts/architecture/architecture-bmad-agent-2026-07-06/ARCHITECTURE-SPINE.md#AD-16`] — RequestContext 跨层显式传递。
- [Source: `_bmad-output/planning-artifacts/ux-designs/ux-bmad-agent-2026-07-06/EXPERIENCE.md#图片上传`] — Streamlit 上传控件行为。
- [Source: `_bmad-output/planning-artifacts/ux-designs/ux-bmad-agent-2026-07-06/EXPERIENCE.md#存储模式提示`] — UX-DR6 本地内存提示。
- [Source: `_bmad-output/planning-artifacts/ux-designs/ux-bmad-agent-2026-07-06/EXPERIENCE.md#Flow 1`] — Key Flow 1 验证 AC-2 拆分顺序（图片→文本）。
- [Source: `src/storage/image_store.py:68-107`] — 复用的路径生成与防御。
- [Source: `src/schema/messages.py:125-141`] — 复用的 `split_user_turn()`。
- [Source: `src/core/context.py:14-29`] — `RequestContext` 已就绪。
- [Source: `src/core/settings.py:212-230`] — `IMAGE_STORAGE_ROOT` 路径解析。
- [Source: `_bmad-output/implementation-artifacts/0-1-init-agent-service-toolkit-baseline.md`] — 前置 Story 的风格与防御参考。

## Dev Agent Record

### Agent Model Used

claude-sonnet-4-6

### Debug Log References

- E3.1 初次失败：测试断言 `assert session_id in body["storage_path"]` 中 `session_id` 为 UUID，修复为 `str(session_id)` 后通过。
- `ServiceMetadata.session_mode` 初次使用 `core.settings.SessionMode` 导致循环导入；改为 `Literal["memory", "postgres"]` 后解决。
- `/info` 测试因 `mock_settings.SESSION_MODE` 为 MagicMock 失败；显式设为 `SessionMode.MEMORY` 后通过。
- Streamlit 测试在循环导入修复前表现为超时（LocalScriptRunner 未捕获 ImportError）。

### Completion Notes List

- ✅ A1：ImageStore.save() 实现原子写盘（tmp + os.replace），复用 image_path() 防御。
- ✅ B1/B2：SessionRepository 抽象 + InMemory 单例 + Postgres stub + build_session_repository 工厂。
- ✅ C1/C2/C3：Service upload endpoint 校验、写入、返回；AD-10 grep 守卫测试通过。
- ✅ D1/D2：Streamlit file_uploader + SESSION_MODE=memory 提示 + 400 错误处理。
- ✅ E1-E4：新增/扩展单元、集成、schema 测试，覆盖 7 个 AC。
- ✅ F1-F4：导出符号、client fixture、全量测试通过（196 passed, 2 skipped）、lint 无新增 warning。

### File List

新建：
- `src/memory/session_repository.py`
- `tests/memory/test_session_repository.py`
- `tests/test_ad10_guard.py`
- `tests/service/test_upload_endpoint.py`

修改：
- `src/storage/image_store.py`（新增 save()）
- `src/memory/__init__.py`（导出新符号）
- `src/service/utils.py`（新增 upload validation）
- `src/service/service.py`（新增 upload endpoint、/info 返回 session_mode）
- `src/schema/schema.py`（ServiceMetadata 增加 session_mode）
- `src/client/client.py`（新增 upload_image 方法）
- `src/streamlit_app.py`（图片上传、memory 提示）
- `tests/storage/test_image_store.py`（扩展 save 测试）
- `tests/schema/test_messages.py`（扩展 split_user_turn / round-trip 测试）
- `tests/conftest.py`（新增 client fixture）
- `tests/client/test_client.py`（适配 session_mode）
- `tests/app/conftest.py`（适配 session_mode）
- `tests/service/test_service.py`（适配 session_mode）
- `_bmad-output/implementation-artifacts/1-1-image-upload-and-session-creation.md`（本故事文件）
- `_bmad-output/implementation-artifacts/sprint-status.yaml`（状态更新）
