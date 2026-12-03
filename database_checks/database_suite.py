"""Проверки SQLite и REST API, запускаемые отдельно от тестов ЛР № 4."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from storage.api import create_app
from storage.models import Base, Cell, Matrix, SymmetryCheck, make_engine

URL = "/api/checks"
GRID = [[2, -1], [-1, 4]]


@pytest.fixture
def engine(tmp_path):
    db = make_engine(f"sqlite:///{(tmp_path / 'checks.db').as_posix()}")
    Base.metadata.create_all(db)
    yield db
    db.dispose()


@pytest.fixture
def client(engine):
    with TestClient(create_app(engine)) as http:
        yield http


def save(client, title="Проверка", grid=GRID):
    return client.post(URL, json={"title": title, "matrix": grid})


def counts(engine):
    with Session(engine) as session:
        return tuple(
            session.scalar(select(func.count()).select_from(model))
            for model in (SymmetryCheck, Matrix, Cell)
        )


def test_create_and_read(client, engine):
    response = save(client)
    assert response.status_code == 201
    result = client.get(response.headers["location"])
    assert result.status_code == 200
    assert result.json()["matrix"] == GRID
    assert result.json()["symmetric"] is True
    assert counts(engine) == (1, 1, 4)


def test_filter_and_sort(client):
    save(client, "Бета")
    save(client, "Альфа 1", [[2]])
    save(client, "Альфа 2")
    response = client.get(URL, params={"q": "АЛЬФА", "size": 2})
    assert [row["title"] for row in response.json()] == ["Альфа 2"]
    response = client.get(URL, params={"sort": "title"})
    assert [row["title"] for row in response.json()] == ["Альфа 1", "Альфа 2", "Бета"]


def test_update_replaces_matrix(client, engine):
    initial = save(client)
    path = initial.headers["location"]
    response = client.put(path, json={"title": "Обновлено", "matrix": [[1, 7], [3, 4]]})
    assert response.status_code == 200
    assert response.json()["id"] == initial.json()["id"]
    assert response.json()["created_at"] == initial.json()["created_at"]
    assert client.get(path).json()["symmetric"] is False
    assert counts(engine) == (1, 1, 4)


def test_delete_is_cascading(client, engine):
    path = save(client).headers["location"]
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404
    assert client.delete(path).status_code == 404
    assert counts(engine) == (0, 0, 0)


@pytest.mark.parametrize("grid", [[[1, 2], [3]], [[True]], [[9007199254740993]]])
def test_rejects_bad_matrix_without_writing(client, engine, grid):
    assert save(client, grid=grid).status_code == 422
    assert counts(engine) == (0, 0, 0)


def test_orphan_cell_fails(engine):
    with pytest.raises(IntegrityError):
        with Session(engine) as session, session.begin():
            session.add(Cell(matrix_id=99, row_index=0, col_index=0, value=1))
    assert counts(engine) == (0, 0, 0)


def test_dashboard_and_schema(client):
    assert client.get("/").status_code == 200
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert {"get", "post"} <= paths[URL].keys()
    assert {"get", "put", "delete"} <= paths[f"{URL}/{{check_id}}"].keys()
