import json
import shutil
import socket

import httpx
import pytest

from deep_research import config
from deep_research.db import DB

PAGE = (
    "The Zorvex bridge opened to traffic in 1932 after six years of construction work. "
    "Engineers chose a steel arch design because the river bed could not support piers. "
    "It was not closed to vehicles during the 1987 repairs, according to the city archive. "
) * 3


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Keep tests away from the real database, reports, local config and .env keys."""
    monkeypatch.setenv("DEEP_RESEARCH_DATA", str(tmp_path / "data"))
    defaults = tmp_path / "config"
    defaults.mkdir()
    for path in config.CONFIG_DIR.glob("*.default.toml"):
        shutil.copy(path, defaults)
    monkeypatch.setattr(config, "CONFIG_DIR", defaults)
    for name in ("BRAVE_API_KEY", "TAVILY_API_KEY", "OPENALEX_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def db(tmp_path):
    return DB(tmp_path / "test.db")


def public_resolver(host, port, **_):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]


def json_response(data):
    return httpx.Response(
        200, content=json.dumps(data), headers={"content-type": "application/json"}
    )
