import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from service import app


def pytest_addoption(parser):
    parser.addoption(
        "--run-docker", action="store_true", default=False, help="run docker integration tests"
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "docker: mark test as requiring docker containers")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--run-docker"):
        skip_docker = pytest.mark.skip(reason="need --run-docker option to run")
        for item in items:
            if "docker" in item.keywords:
                item.add_marker(skip_docker)


@pytest.fixture
def mock_env():
    """Fixture to ensure environment is clean for each test."""
    with patch.dict(os.environ, {}, clear=True):
        yield


@pytest.fixture
def client(mock_env):
    """Global FastAPI TestClient fixture (Story 1.1 F2).

    复用 lifespan 与 settings，供 endpoint 测试挂载 app。
    注意：此处使用 ``TestClient(app)`` 而不进入 ``with`` 上下文，避免触发 lifespan
    中的数据库/Agent 加载（测试层通过局部 fixture 或 patch 控制依赖）。
    """
    return TestClient(app)
