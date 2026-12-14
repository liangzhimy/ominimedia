"""Pytest fixtures providing isolated database, media storage, and ASGI client."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest_asyncio.fixture(scope="session")
async def test_env(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("omni_test_v2")
    db_file = tmp_dir / "test_omni.db"
    media_dir = tmp_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)

    os.environ["OMNI_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["OMNI_LOCAL_STORAGE_DIR"] = media_dir.as_posix()
    os.environ["OMNI_ENABLE_SCHEDULER"] = "false"
    os.environ["OMNI_DEV_AUTO_LOGIN"] = "true"

    from backend.app.config import get_settings
    from backend.app.core.storage import reset_storage
    from backend.app.database import configure_database, get_session_factory, init_db
    from backend.app.services.seed import ensure_bootstrap_data

    get_settings.cache_clear()
    configure_database(os.environ["OMNI_DATABASE_URL"])
    reset_storage(media_dir)
    await init_db()

    factory = get_session_factory()
    async with factory() as db:
        boot = await ensure_bootstrap_data(db)

    from backend.app.main import app

    yield {"app": app, "boot": boot, "tmp_dir": tmp_dir, "media_dir": media_dir}

    from backend.app.drivers.chrome_cdp_driver import cdp_warm_pool
    from backend.app.services.card_renderer import render_pool

    await render_pool.close()
    await cdp_warm_pool.close()


@pytest_asyncio.fixture
async def client(test_env):
    transport = ASGITransport(app=test_env["app"])
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest.fixture
def api_key(test_env) -> str:
    return test_env["boot"]["api_key"]
