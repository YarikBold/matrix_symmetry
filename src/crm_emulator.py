"""Учебный приёмник файлов обмена. Не является установленной 1С:CRM."""

import json
import math
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path


APP_ID = 0x4C523731  # Помечает SQLite лабораторной №7, не исходную БД.
PREFIX = "matrix_symmetry:check:"
MAX_FILE_BYTES = 8 * 1024 * 1024


def _validate_request(request):
    if (not isinstance(request, dict)
            or type(request.get("schema_version")) is not int
            or request["schema_version"] != 1):
        raise ValueError("Поддерживается только schema_version = 1")

    operation = request.get("operation")
    key = request.get("external_id")
    if operation not in ("create_card", "find_card"):
        raise ValueError("Допустимы только create_card и find_card")
    if not isinstance(key, str) or not key.startswith(PREFIX):
        raise ValueError("Некорректный внешний идентификатор")
    suffix = key[len(PREFIX):]
    if (not suffix.isascii() or not suffix.isdigit() or suffix.startswith("0")
            or len(suffix) > 19 or int(suffix) >= 2**63):
        raise ValueError("Внешний идентификатор должен содержать положительный ID")

    expected = {"schema_version", "operation", "external_id"}
    if operation == "find_card":
        if set(request) != expected:
            raise ValueError("Для поиска не нужно передавать карточку")
        return operation, key, None

    card = request.get("card")
    fields = {"source_id", "title", "created_at", "size", "symmetric", "matrix"}
    if set(request) != expected | {"card"} or not isinstance(card, dict) or set(card) != fields:
        raise ValueError("Неполная или неожиданная структура карточки")
    if type(card["source_id"]) is not int or card["source_id"] != int(suffix):
        raise ValueError("ID карточки не совпадает с внешним ключом")
    if not isinstance(card["title"], str) or not card["title"].strip():
        raise ValueError("Не задано название проверки")
    stamp = card["created_at"]
    if not isinstance(stamp, str) or len(stamp) < 16 or stamp[10] not in "T ":
        raise ValueError("Ожидается дата и время проверки в ISO 8601")
    datetime.fromisoformat(stamp[:-1] + "+00:00" if stamp.endswith("Z") else stamp)
    if type(card["symmetric"]) is not bool:
        raise ValueError("symmetric должно быть true или false")
    size, matrix = card["size"], card["matrix"]
    if type(size) is not int or size < 1 or not isinstance(matrix, list) or len(matrix) != size:
        raise ValueError("Размер матрицы не соответствует карточке")
    for row in matrix:
        if not isinstance(row, list) or len(row) != size:
            raise ValueError("Ожидается квадратная матрица")
        for value in row:
            if type(value) not in (int, float):
                raise ValueError("Элементы матрицы должны быть числами")
            try:
                finite = math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite:
                raise ValueError("Элементы матрицы должны быть конечными числами")
    return operation, key, card


def _prepare_registry(db):
    app_id = db.execute("PRAGMA application_id").fetchone()[0]
    if app_id == APP_ID:
        return
    if app_id != 0 or db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
        raise ValueError("Указана чужая SQLite. Выберите отдельную БД эмулятора.")
    db.execute(
        "CREATE TABLE crm_cards ("
        "id INTEGER PRIMARY KEY, external_id TEXT NOT NULL UNIQUE, "
        "payload TEXT NOT NULL)"
    )
    db.execute(f"PRAGMA application_id = {APP_ID}")


def _transact(db, operation, key, card):
    # Захватываем запись до проверки, чтобы два импорта не создали дубликат.
    db.execute("BEGIN IMMEDIATE")
    _prepare_registry(db)
    saved = db.execute(
        "SELECT id, payload FROM crm_cards WHERE external_id = ?", (key,)
    ).fetchone()
    if saved is not None:
        card_id, previous = saved[0], json.loads(saved[1])
        if operation == "find_card":
            status = "found"
        elif card == previous:
            status = "skipped_duplicate"
        else:
            status = "conflict"
        card = previous
    elif operation == "find_card":
        status, card_id = "not_found", None
    else:
        card_id = db.execute(
            "INSERT INTO crm_cards(external_id, payload) VALUES (?, ?)",
            (key, json.dumps(card, ensure_ascii=False, allow_nan=False)),
        ).lastrowid
        status = "created"
    return {
        "status": status, "operation": operation, "external_id": key,
        "card_id": card_id, "card": card,
    }


def _process_request(request, database):
    operation, key, card = _validate_request(request)
    with closing(sqlite3.connect(database, timeout=5)) as db, db:
        return _transact(db, operation, key, card)


def process_exchange(exchange_path, database):
    """Читает запрос из JSON и возвращает квитанцию приёмника."""
    with Path(exchange_path).open("rb") as stream:
        raw = stream.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError("Файл обмена превышает 8 МБ")
    return _process_request(json.loads(raw.decode("utf-8-sig")), database)

