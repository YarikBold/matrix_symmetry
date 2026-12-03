"""Реляционная модель истории проверки симметрии."""

import os
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint, DateTime, Double, ForeignKey, Index, String, create_engine,
    event, func, select,
)
from sqlalchemy.orm import (
    DeclarativeBase, Mapped, joinedload, mapped_column, relationship,
)

from src.processing_module import is_symmetric


class Base(DeclarativeBase):
    pass


class Matrix(Base):
    __tablename__ = "matrices"
    __table_args__ = (CheckConstraint("size > 0", name="ck_matrix_size"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    size: Mapped[int]
    cells: Mapped[list["Cell"]] = relationship(
        cascade="all, delete-orphan",
        order_by=lambda: (Cell.row_index, Cell.col_index),
    )

    def grid(self):
        grid = [[] for _ in range(self.size)]
        for cell in self.cells:
            grid[cell.row_index].append(cell.value)
        return grid


class Cell(Base):
    __tablename__ = "matrix_cells"
    __table_args__ = (
        CheckConstraint(
            "row_index >= 0 AND col_index >= 0", name="ck_cell_position"
        ),
    )

    matrix_id: Mapped[int] = mapped_column(
        ForeignKey("matrices.id", ondelete="CASCADE"), primary_key=True,
    )
    row_index: Mapped[int] = mapped_column(primary_key=True)
    col_index: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[float] = mapped_column(Double)


class SymmetryCheck(Base):
    __tablename__ = "symmetry_checks"
    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 1 AND 100", name="ck_check_title"),
        Index("ix_symmetry_checks_created_at", "created_at", "id"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    matrix_id: Mapped[int] = mapped_column(
        ForeignKey("matrices.id", ondelete="CASCADE"), unique=True,
    )
    title: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.current_timestamp(),
    )
    matrix: Mapped[Matrix] = relationship()


def make_engine(url=None):
    address = url or os.environ.get(
        "SYMMETRY_DB_URL", "sqlite:///matrix_history.sqlite3"
    )
    engine = create_engine(address)

    @event.listens_for(engine, "connect")
    def configure_sqlite(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()
        dbapi_connection.create_function("py_casefold", 1, str.casefold,
                                         deterministic=True)

    return engine


def make_check(title, grid):
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
        raise ValueError("Название должно содержать от 1 до 100 символов.")
    try:
        is_symmetric(grid)
    except OverflowError as error:
        raise ValueError("Число превышает диапазон вещественного типа.") from error
    if any(value != float(value) for row in grid for value in row):
        raise ValueError("Число нельзя точно сохранить в типе DOUBLE.")
    cells = [
        Cell(row_index=row, col_index=column, value=float(value))
        for row, values in enumerate(grid)
        for column, value in enumerate(values)
    ]
    return SymmetryCheck(title=title.strip(), matrix=Matrix(size=len(grid), cells=cells))


def checks_with_matrices():
    return select(SymmetryCheck).options(
        joinedload(SymmetryCheck.matrix).joinedload(Matrix.cells)
    )


def find_check(session, check_id):
    query = checks_with_matrices().where(SymmetryCheck.id == check_id)
    return session.scalars(query).unique().one_or_none()


def check_details(check):
    grid = check.matrix.grid()
    return {
        "id": check.id,
        "title": check.title,
        "created_at": check.created_at.replace(tzinfo=timezone.utc).isoformat(),
        "size": check.matrix.size,
        "matrix": grid,
        "symmetric": is_symmetric(grid),
    }
