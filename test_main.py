"""
Test suite for the Lowest Price microservice.

Run with:
    pytest test_main.py -v --tb=short
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Generator
from unittest.mock import MagicMock, patch, AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from sqlalchemy.pool import StaticPool
from httpx import ASGITransport

# ---------------------------------------------------------------------------
# In-memory SQLite engine (replaces Postgres for tests)
# ---------------------------------------------------------------------------

TEST_DATABASE_URL = "sqlite:///:memory:"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

# ---------------------------------------------------------------------------
# Setup Database and Models
# ---------------------------------------------------------------------------

import database
database.engine = test_engine
database.SessionLocal = TestSessionLocal

# Also patch the engine and session in any module that might have imported them already
with patch("database.engine", test_engine), patch("database.SessionLocal", TestSessionLocal):
    import orm_models
    orm_models.Base.metadata.create_all(bind=test_engine)

from main import app
from database import get_db
from auth import get_current_user
from services.price_service import PriceService
from services.ingestion_service import IngestionService
from config import settings

# Pin reference date for all tests
settings.REFERENCE_DATE = "2026-04-20"
_TODAY = date(2026, 4, 20)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def db() -> Generator[Session, None, None]:
    """Provide a fresh, rolled-back DB session per test."""
    # Since we use StaticPool, tables persist. We should clean them.
    orm_models.Base.metadata.drop_all(bind=test_engine)
    orm_models.Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()

@pytest.fixture()
def mock_redis():
    """Mocks redis.asyncio.Redis"""
    # Use MagicMock so attributes/calls are not automatically coroutines
    mock = MagicMock()
    mock.get = AsyncMock(return_value=None)
    mock.exists = AsyncMock(return_value=False)
    mock.keys = AsyncMock(return_value=[])
    mock.mget = AsyncMock(return_value=[])
    mock.setex = AsyncMock(return_value=True)
    mock.delete = AsyncMock(return_value=True)
    
    # Pipeline mock: MUST be a regular Mock returning sync commands, 
    # but execute/aclose are async.
    mock_pipe = MagicMock()
    mock_pipe.delete.return_value = None
    mock_pipe.setex.return_value = None
    mock_pipe.execute = AsyncMock(return_value=[])
    mock_pipe.aclose = AsyncMock(return_value=None)
    
    # cache.pipeline() is a sync call
    mock.pipeline.return_value = mock_pipe
    return mock

@pytest.fixture()
def client(db: Session, mock_redis) -> Generator[TestClient, None, None]:
    """TestClient with DB mocked and Auth bypassed."""
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: "test_user"

    # We need to patch the cache in the specific modules where it's imported
    with patch("api.prices.cache", mock_redis), patch("api.admin.cache", mock_redis):
        with TestClient(app) as c:
            yield c

    app.dependency_overrides.clear()

def _make_record(
    article_id: int,
    price: float,
    price_type: str = "regular",
    start_offset: int = -10,
    end_offset: int = 10,
) -> orm_models.PriceRecord:
    return orm_models.PriceRecord(
        article_id=article_id,
        price=price,
        price_type=price_type,
        start_date=_TODAY + timedelta(days=start_offset),
        end_date=_TODAY + timedelta(days=end_offset),
    )

# ---------------------------------------------------------------------------
# PriceService – unit tests
# ---------------------------------------------------------------------------

class TestPriceService:
    def test_returns_lowest_price_for_article(self, db: Session):
        db.add_all([
            _make_record(1, 10.00),
            _make_record(1, 7.50),
            _make_record(1, 12.00),
        ])
        db.commit()

        results = PriceService.get_lowest_prices(db, days_back=30)

        assert len(results) == 1
        assert results[0].article_id == 1
        assert results[0].price == pytest.approx(7.50)

    def test_excludes_expired_prices(self, db: Session):
        db.add(_make_record(1, 5.00, start_offset=-60, end_offset=-35))
        db.commit()

        results = PriceService.get_lowest_prices(db, days_back=30)
        assert results == []

    def test_excludes_future_prices(self, db: Session):
        db.add(_make_record(1, 5.00, start_offset=1, end_offset=10))
        db.commit()

        results = PriceService.get_lowest_prices(db, days_back=30)
        assert results == []

# ---------------------------------------------------------------------------
# IngestionService – unit tests
# ---------------------------------------------------------------------------

class TestIngestionService:
    def _write_tmp_csvs(self, tmp_path, prices_rows, promo_rows):
        import pandas as pd
        p = tmp_path / "prices.csv"
        pr = tmp_path / "promos.csv"
        pd.DataFrame(prices_rows).to_csv(p, index=False)
        pd.DataFrame(promo_rows).to_csv(pr, index=False)
        return str(p), str(pr)

    def test_seeds_regular_prices(self, db: Session, tmp_path):
        prices = [{"ArtikelNummer": 1, "IngangsDatumPrijs": "2026-04-01",
                   "EindDatumPrijs": "2026-04-30", "Prijs": 9.99}]
        p, pr = self._write_tmp_csvs(tmp_path, prices, [])

        count = IngestionService.seed_db_from_csv(db, p, pr)
        assert count == 1
        assert db.query(orm_models.PriceRecord).count() == 1

# ---------------------------------------------------------------------------
# API – integration tests
# ---------------------------------------------------------------------------

class TestPriceAPI:
    def test_get_single_price(self, client: TestClient, db: Session):
        db.add(_make_record(1, 9.99))
        db.commit()
        
        resp = client.get("/prices/lowest/1")
        assert resp.status_code == 200
        assert resp.json()["article_id"] == 1
        assert resp.json()["lowest_price"] == 9.99

    def test_get_all_prices(self, client: TestClient, db: Session):
        db.add_all([_make_record(1, 10.0), _make_record(2, 20.0)])
        db.commit()
        
        resp = client.get("/prices/lowest")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_admin_seed(self, client: TestClient, db: Session, tmp_path):
        # Setup real CSVs for the seed call
        prices = [{"ArtikelNummer": 1, "IngangsDatumPrijs": "2026-04-01", "EindDatumPrijs": "2026-04-30", "Prijs": 9.99}]
        import pandas as pd
        pd.DataFrame(prices).to_csv("prices.csv", index=False)
        pd.DataFrame([]).to_csv("promos.csv", index=False)

        resp = client.post("/admin/seed")
        assert resp.status_code == 201
        assert "seeded" in resp.json()["message"]

class TestHealthEndpoint:
    def test_health_ok(self, client: TestClient):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
