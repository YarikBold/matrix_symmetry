"""Проверки аналитики и миграций базы SQLite."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Index, inspect
from sqlalchemy.orm import Session

from storage.analytics import demo_summary, summarize
from storage.api import create_app
from storage.models import Base, SymmetryCheck, find_check, make_check, make_engine

CONFIG = Path(__file__).resolve().parents[1] / "alembic.ini"


def test_demo_statistics_and_forecast():
    result = demo_summary()
    assert result["total"] == 6
    assert result["symmetric_percent"] == 66.67
    assert [day["checks"] for day in result["daily"]] == [1, 2, 3]
    assert result["forecast"] == {"date": "2026-12-04", "estimated_checks": 4.0}


def test_no_forecast_for_empty_or_single_day():
    assert summarize([])["forecast"] is None
    checks = [
        {"created_at": "2026-12-02T08:00:00Z", "size": 2, "symmetric": True},
        {"created_at": "2026-12-02T13:00:00Z", "size": 4, "symmetric": False},
    ]
    result = summarize(checks)
    assert result["forecast"] is None
    assert result["average_size"] == 3
    assert result["symmetric_percent"] == 50


def configured_database(path):
    address = f"sqlite:///{path.as_posix()}"
    config = Config(str(CONFIG))
    config.attributes["database_url"] = address
    return config, make_engine(address)


def test_fresh_upgrade_and_api_statistics(tmp_path):
    config, engine = configured_database(tmp_path / "fresh.db")
    command.upgrade(config, "head")
    assert {"matrices", "matrix_cells", "symmetry_checks", "alembic_version"} == set(
        inspect(engine).get_table_names()
    )
    with TestClient(create_app(engine)) as client:
        posted = client.post("/api/checks", json={"title": "Проверка", "matrix": [[1]]})
        assert posted.status_code == 201
        stats = client.get("/api/analytics").json()
        assert stats["total"] == 1
        assert stats["symmetric"] == 1
    engine.dispose()


def test_upgrade_legacy_schema_keeps_existing_check(tmp_path):
    config, engine = configured_database(tmp_path / "legacy.db")
    index = next(
        item for item in SymmetryCheck.__table__.indexes
        if item.name == "ix_symmetry_checks_created_at"
    )
    assert isinstance(index, Index)
    Base.metadata.create_all(engine)
    index.drop(engine)
    with Session(engine) as session, session.begin():
        check = make_check("До миграции", [[7.5]])
        session.add(check)
        session.flush()
        check_id = check.id
    command.stamp(config, "0001")
    command.upgrade(config, "head")
    assert any(item["name"] == index.name
               for item in inspect(engine).get_indexes("symmetry_checks"))
    with Session(engine) as session:
        assert find_check(session, check_id).matrix.grid() == [[7.5]]
    command.downgrade(config, "0001")
    assert not inspect(engine).get_indexes("symmetry_checks")
    with Session(engine) as session:
        assert find_check(session, check_id).title == "До миграции"
    engine.dispose()
