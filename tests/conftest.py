import os
import secrets

import pytest
from fastapi.testclient import TestClient

# 测试专用密钥，必须在导入应用前设置
os.environ["JWT_SECRET_KEY"] = secrets.token_hex(32)
os.environ["JWT_ALGORITHM"] = "HS256"

from database import Base


@pytest.fixture
def auth_client(tmp_path, monkeypatch):
    # 禁用 Redis，避免影响真实缓存
    monkeypatch.delenv("REDIS_URL", raising=False)

    # 假设 FastAPI 入口文件叫 api.py
    from api import create_app

    db_path = tmp_path / "test_auth.db"

    app = create_app(db_path=db_path)

    engine = app.state.SessionLocal.kw["bind"]

    # 创建测试数据库表
    Base.metadata.create_all(engine)

    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.state.cache.close()
        engine.dispose()