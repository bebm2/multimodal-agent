# Deferred Work

## Deferred from: code review of 0-1-init-agent-service-toolkit-baseline (2026-07-07)

- **lazy Settings 工厂** [src/core/settings.py:300]：lazy settings 需要全局重构 import 路径，所有调用方从 `from core import settings` 改为 `from core.settings import get_settings`。风险大于收益，留待后续 story（建议纳入 Epic 1 重构窗口）。

## Deferred from: code review of 0-1-init-agent-service-toolkit-baseline (Round 2, 2026-07-07)

- **Windows 盘符路径处理** [src/core/settings.py:214-218]：`Path("C:/data").is_absolute()` 在 POSIX 上返回 False 而在 Windows 上返回 True，导致跨平台部署时相对路径解析语义不一致。MVP target macOS/POSIX；Windows 部署时统一处理路径语义。
