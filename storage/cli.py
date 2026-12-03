"""Управление учебным хранилищем SQLite."""

import argparse
import json

from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from storage.models import Base, SymmetryCheck, check_details, find_check, make_check, make_engine


EXAMPLES = (
    ("Симметричная 2 × 2", [[2, -1], [-1, 4]]),
    ("Несимметричная 2 × 2", [[1, 7], [3, 4]]),
    ("Одна ячейка", [[7.5]]),
)


def show_schema(engine):
    schema = inspect(engine)
    with engine.connect() as connection:
        foreign_keys = connection.scalar(text("PRAGMA foreign_keys"))
        print(f"SQLite: foreign_keys = {foreign_keys}")
    for table in sorted(Base.metadata.tables):
        if not schema.has_table(table):
            print(f"{table}: таблица ещё не создана")
            continue
        print(f"\n{table}")
        for column in schema.get_columns(table):
            print(f"  {column['name']}: {column['type']}")
        keys = schema.get_pk_constraint(table)["constrained_columns"]
        print("  PK:", ", ".join(keys))
        for key in schema.get_foreign_keys(table):
            origin = ", ".join(key["constrained_columns"])
            target = ", ".join(key["referred_columns"])
            print(f"  FK: {origin} -> {key['referred_table']}({target})")


def show_checks(session):
    for check in session.scalars(select(SymmetryCheck).order_by(SymmetryCheck.id)):
        saved = find_check(session, check.id)
        data = check_details(saved)
        status = "симметрична" if data["symmetric"] else "несимметрична"
        print(f'{check.id}. {check.title}: {data["matrix"]} — {status}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "schema", "demo", "list"):
        commands.add_parser(name)
    add = commands.add_parser("add")
    add.add_argument("title")
    add.add_argument("matrix", type=json.loads)
    args = parser.parse_args()
    engine = make_engine()
    if args.command == "init":
        Base.metadata.create_all(engine)
        print("SQLite готова:", ", ".join(Base.metadata.tables))
        return
    if args.command == "schema":
        show_schema(engine)
        return
    with Session(engine) as session, session.begin():
        if args.command == "demo":
            for title, matrix in EXAMPLES:
                present = session.scalar(select(SymmetryCheck.id).where(
                    SymmetryCheck.title == title
                ))
                if present is None:
                    session.add(make_check(title, matrix))
            print("Три контрольных примера записаны в SQLite.")
        elif args.command == "add":
            session.add(make_check(args.title, args.matrix))
        else:
            show_checks(session)


if __name__ == "__main__":
    main()
