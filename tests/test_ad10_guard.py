"""AD-10 grep 守卫（Story 1.1 AC-5 / C3.2）。

SessionRepository.append_message() **仅**允许在 ``src/service/`` 下被调用。
本测试通过 ``pathlib`` + ``re`` 扫描 ``src/`` 下的 Python 文件，
断言非白名单目录中不得出现 ``.append_message(`` 调用。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest


# AD-10 白名单：唯一允许持有 Repository 实例并调用 append_message() 的位置
_ALLOWED_DIRS = {"service"}

# append_message 既可能是 Repository 方法，也可能是 list/其他类型的同名方法；
# 通过前缀收紧匹配：必须是 `.append_message(` 调用形态，避免误报。
_APPEND_CALL_PATTERN = re.compile(r"\.append_message\s*\(")


def _iter_src_python_files(src_root: Path) -> list[Path]:
    """列出 src/ 下所有 .py 文件（跳过 __pycache__）。"""
    return [
        p
        for p in src_root.rglob("*.py")
        if "__pycache__" not in p.parts
    ]


def test_append_message_only_in_service_layer() -> None:
    """C3.2: 仅 src/service/ 允许调用 .append_message(。"""
    src_root = Path(__file__).resolve().parents[1] / "src"
    assert src_root.is_dir(), f"src root not found: {src_root}"

    violations: list[tuple[Path, int, str]] = []
    for py_file in _iter_src_python_files(src_root):
        # 白名单：src/service/ 下的所有 .py 文件均允许
        relative = py_file.relative_to(src_root)
        if relative.parts[0] in _ALLOWED_DIRS:
            continue

        text = py_file.read_text(encoding="utf-8")
        for line_no, line in enumerate(text.splitlines(), start=1):
            if _APPEND_CALL_PATTERN.search(line):
                violations.append((py_file, line_no, line.strip()))

    if violations:
        msg_lines = [
            "AD-10 violation: .append_message( called outside src/service/:",
        ]
        for path, line_no, line in violations:
            msg_lines.append(f"  {path}:{line_no}: {line}")
        pytest.fail("\n".join(msg_lines))