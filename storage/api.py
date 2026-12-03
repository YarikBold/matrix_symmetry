"""REST API и веб-панель проверки симметрии."""

from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictFloat, StrictInt
from sqlalchemy import delete, func, text
from sqlalchemy.orm import Session

from storage.analytics import history_summary
from storage.models import (
    Matrix, SymmetryCheck, check_details, checks_with_matrices, find_check,
    make_check, make_engine,
)

FILES = Path(__file__).with_name("static")
API = "/api/checks"


class CheckInput(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    matrix: list[list[StrictInt | StrictFloat]]

    model_config = {
        "json_schema_extra": {
            "example": {"title": "Пример 2 × 2", "matrix": [[2, -1], [-1, 4]]}
        }
    }


class CheckSummary(BaseModel):
    id: int
    title: str
    created_at: datetime
    size: int
    symmetric: bool


class CheckDetail(CheckSummary):
    matrix: list[list[float]]


def prepared(payload):
    try:
        return make_check(payload.title, payload.matrix)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def required_check(session, check_id):
    check = find_check(session, check_id)
    if check is None:
        raise HTTPException(404, "Проверка не найдена.")
    return check


def create_app(engine=None):
    if engine is None:
        engine = make_engine()
    app = FastAPI(title="История проверки симметрии", version="1.2.0")
    app.mount("/static", StaticFiles(directory=FILES), name="static")

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(FILES / "index.html")

    @app.get("/api/analytics", summary="Статистика истории и прогноз")
    def analytics():
        with Session(engine) as session:
            return history_summary(session)

    @app.get(API, response_model=list[CheckSummary])
    def list_checks(
        q: str = "", size: int | None = Query(None, ge=1, le=2147483647),
        sort: Literal["newest", "oldest", "title"] = "newest",
    ):
        order = {
            "newest": (SymmetryCheck.created_at.desc(), SymmetryCheck.id.desc()),
            "oldest": (SymmetryCheck.created_at, SymmetryCheck.id),
            "title": (func.py_casefold(SymmetryCheck.title), SymmetryCheck.id),
        }
        query = checks_with_matrices().join(SymmetryCheck.matrix).order_by(*order[sort])
        if q.strip():
            query = query.where(
                func.py_casefold(SymmetryCheck.title).contains(q.strip().casefold(),
                                                               autoescape=True)
            )
        if size is not None:
            query = query.where(Matrix.size == size)
        with Session(engine) as session:
            return [
                check_details(check) for check in session.scalars(query).unique()
            ]

    @app.post(API, response_model=CheckDetail, status_code=201)
    def create_check(payload: CheckInput, response: Response):
        check = prepared(payload)
        with Session(engine) as session, session.begin():
            session.add(check)
            session.flush()
            response.headers["Location"] = f"{API}/{check.id}"
            return check_details(check)

    @app.get(API + "/{check_id}", response_model=CheckDetail)
    def read_check(check_id: int):
        with Session(engine) as session:
            return check_details(required_check(session, check_id))

    @app.put(API + "/{check_id}", response_model=CheckDetail)
    def replace_check(check_id: int, payload: CheckInput):
        candidate = prepared(payload)
        with Session(engine) as session, session.begin():
            session.execute(text("BEGIN IMMEDIATE"))
            check = required_check(session, check_id)
            previous_id = check.matrix_id
            check.title = candidate.title
            check.matrix = candidate.matrix
            session.flush()
            session.execute(delete(Matrix).where(Matrix.id == previous_id))
            return check_details(check)

    @app.delete(API + "/{check_id}", status_code=204)
    def remove_check(check_id: int):
        with Session(engine) as session, session.begin():
            session.execute(text("BEGIN IMMEDIATE"))
            check = required_check(session, check_id)
            session.execute(delete(Matrix).where(Matrix.id == check.matrix_id))
        return Response(status_code=204)

    return app


app = create_app()
