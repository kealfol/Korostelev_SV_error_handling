import gzip
import json
from datetime import timedelta

import pytest
from loguru import logger

from app.config import settings
from app.main import app

pytestmark = pytest.mark.anyio


@pytest.fixture
async def rotation_log(log_file, monkeypatch):
    monkeypatch.setattr(settings, "log_file", str(log_file))
    # Suppress the large test payload in the console, keeping the real ERROR file sink.
    monkeypatch.setattr(settings, "log_level", "CRITICAL")
    async with app.router.lifespan_context(app):
        yield log_file


def read_records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def read_archive(path):
    with gzip.open(path, "rt", encoding="utf-8") as archive:
        return [json.loads(line) for line in archive]


async def test_rotation_at_ten_megabytes_creates_gzip_archive(rotation_log):
    payload = "x" * 100_000
    for index in range(60):
        logger.error("size-record {} {}", index, payload)
        await logger.complete()
        archives = list(rotation_log.parent.glob("*.gz"))
        if archives:
            break
        assert rotation_log.stat().st_size < 10_000_000
    else:
        pytest.fail("No archive was created after exceeding 10 MB")

    assert len(archives) == 1
    assert rotation_log.stat().st_size < 10_000_000
    archived = read_archive(archives[0])
    active = read_records(rotation_log)
    assert archived
    assert len(active) == 1
    assert active[0]["record"]["message"].startswith(f"size-record {index} ")
    assert archived[-1]["record"]["message"].startswith(f"size-record {index - 1} ")


async def test_daily_rotation_still_works_below_size_limit(rotation_log):
    logger.error("before daily interval")
    await logger.complete()
    assert not list(rotation_log.parent.glob("*.gz"))
    assert rotation_log.stat().st_size < 10_000_000

    def future_time(record):
        record["time"] += timedelta(days=2)

    logger.patch(future_time).error("after daily interval")
    await logger.complete()

    archives = list(rotation_log.parent.glob("*.gz"))
    assert len(archives) == 1
    archived = read_archive(archives[0])
    active = read_records(rotation_log)
    assert [entry["record"]["message"] for entry in archived] == ["before daily interval"]
    assert [entry["record"]["message"] for entry in active] == ["after daily interval"]
