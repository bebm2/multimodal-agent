"""bmad-agent 统一入口脚本（Story 0.1 新增）。

默认单命令同时启动 FastAPI Service 与 Streamlit UI（AC-7）。
若需单独启动其中任一进程，可通过环境变量禁用对应服务：
    BMAD_DISABLE_STREAMLIT=1
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys

from dotenv import load_dotenv

# 必须在导入项目内模块之前加载 .env，避免 Settings() 实例化时拿不到 env var。
load_dotenv()

import uvicorn

from core import settings
from storage.image_store import ImageStore


def _configure_logging() -> None:
    """根据 settings.LOG_LEVEL 配置根 logger，重复调用时优雅合并。"""
    root_logger = logging.getLogger()
    if root_logger.handlers:
        for handler in root_logger.handlers:
            handler.setLevel(settings.LOG_LEVEL.to_logging_level())
        return
    logging.basicConfig(
        level=settings.LOG_LEVEL.to_logging_level(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _init_image_storage_root() -> None:
    """启动期初始化图片存储根目录，失败时输出明确信息并以非零退出码终止。"""
    try:
        ImageStore(settings.IMAGE_STORAGE_ROOT).ensure_root()
    except (RuntimeError, OSError) as exc:
        logging.error("Failed to initialize IMAGE_STORAGE_ROOT=%s: %s", settings.IMAGE_STORAGE_ROOT, exc)
        sys.exit(2)


def _spawn_streamlit() -> subprocess.Popen | None:
    """以子进程拉起 Streamlit UI；可通过 BMAD_DISABLE_STREAMLIT 关闭。

    启动后立即 poll() 一次：若子进程已退出（端口冲突、依赖缺失等），
    通过 logging 输出明确错误而非留下僵尸进程；同时把子进程 stderr 接入
    当前 logger，便于运行期排错。
    """
    flag = os.environ.get("BMAD_DISABLE_STREAMLIT", "").strip().lower()
    if flag in {"1", "true", "yes"}:
        logging.info("Streamlit disabled via BMAD_DISABLE_STREAMLIT=%s", flag)
        return None
    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "src/streamlit_app.py",
        "--server.address",
        settings.HOST,
        "--server.port",
        "8501",
    ]
    logging.info("Starting Streamlit UI: %s", " ".join(cmd))
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    # 短时探测：若 Streamlit 启动后立即退出（端口占用 / 缺依赖），
    # 把 stderr 末行打到 ERROR，避免父进程继续忽略一个已死的子进程。
    import time as _time

    _time.sleep(0.5)
    if proc.poll() is not None:
        stderr_tail = ""
        try:
            if proc.stderr is not None:
                stderr_tail = proc.stderr.read().strip().splitlines()[-1]
        except Exception:  # pragma: no cover - 排错时容错
            pass
        logging.error(
            "Streamlit exited immediately (code=%s). Last stderr line: %s",
            proc.returncode,
            stderr_tail or "<no stderr captured>",
        )
    return proc


if __name__ == "__main__":
    _configure_logging()
    _init_image_storage_root()

    streamlit_proc = _spawn_streamlit()
    try:
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        uvicorn.run(
            "service:app",
            host=settings.HOST,
            port=settings.PORT,
            reload=settings.is_dev(),
            timeout_graceful_shutdown=settings.GRACEFUL_SHUTDOWN_TIMEOUT,
        )
    finally:
        if streamlit_proc is not None:
            logging.info("Stopping Streamlit UI (pid=%s)", streamlit_proc.pid)
            streamlit_proc.terminate()
            try:
                streamlit_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                logging.warning("Streamlit did not exit on SIGTERM; sending SIGKILL")
                streamlit_proc.kill()
                try:
                    streamlit_proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    logging.error("Streamlit did not exit even on SIGKILL")
