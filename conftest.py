import json

import httpx
import pytest
from loguru import logger

from app.config import settings
from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def log_file(tmp_path):
    return tmp_path / "errors.log"


@pytest.fixture
async def client(log_file, monkeypatch):
    monkeypatch.setattr(settings, "log_file", str(log_file))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver", trust_env=False,
        ) as test_client:
            yield test_client


@pytest.fixture
def read_logs(log_file):
    async def read():
        # The file sink is queued: wait until every pending record is written.
        await logger.complete()
        if not log_file.exists():
            return []
        return [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]

    return read
