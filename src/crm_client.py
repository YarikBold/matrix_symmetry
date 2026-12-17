"""ЛР7. Обмен результатами проверки симметрии через локальные JSON-файлы."""
import argparse
import http.client
import json
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from .crm_emulator import process_exchange

FIELDS = ("title", "created_at", "size", "symmetric", "matrix")


def positive_id(value):
    if isinstance(value, bool) or not str(value).isascii() or not str(value).isdecimal():
        raise ValueError("ID должен быть положительным целым числом.")
    if len(str(value)) > 19:
        raise ValueError("ID выходит за диапазон SQLite.")
    number = int(value)
    if not 0 < number < 2**63:
        raise ValueError("ID должен входить в диапазон от 1 до 2⁶³−1.")
    return number


def load_config(path):
    path = Path(path).resolve()
    cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(cfg, dict):
        raise ValueError("Конфигурация должна быть JSON-объектом.")
    for name in ("project_api_url", "exchange_directory", "emulator_database", "log_path"):
        if not isinstance(cfg.get(name), str) or not cfg[name].strip():
            raise ValueError(f"В конфигурации не заполнено поле {name}.")
        if name != "project_api_url":
            cfg[name] = path.parent / cfg[name]
    return cfg


def fetch_check(base_url, check_id):
    """Только чтение истории ЛР5. Это не HTTP-запрос к CRM."""
    number = positive_id(check_id)
    url = urlsplit(base_url)
    if (url.scheme != "http" or url.hostname not in ("127.0.0.1", "::1", "localhost")
            or url.username is not None or url.password is not None
            or url.path not in ("", "/") or url.query or url.fragment):
        raise ValueError("Нужен локальный HTTP-адрес сервера ЛР5 без пути.")
    conn = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=8)
    try:
        # HTTPConnection не переходит по редиректам и не использует системный прокси.
        conn.request("GET", f"/api/checks/{number}", headers={"Accept": "application/json"})
        reply = conn.getresponse()
        if reply.status != 200:
            raise ValueError(f"ЛР5: HTTP {reply.status} для проверки №{number}.")
        raw = reply.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError("Ответ ЛР5 превышает 8 МБ.")
        return json.loads(raw)
    finally:
        conn.close()


def make_request(action, number, row=None):
    external_id = f"matrix_symmetry:check:{number}"
    data = {"schema_version": 1, "operation": action, "external_id": external_id}
    if action == "create_card":
        if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] != number:
            raise ValueError("Ответ ЛР5 не соответствует запрошенному ID.")
        if any(key not in row for key in FIELDS) or type(row["symmetric"]) is not bool:
            raise ValueError("Неверные поля результата ЛР5.")
        # False означает «несимметрична», а не ошибку передачи.
        data["card"] = {"source_id": number, **{key: row[key] for key in FIELDS}}
    return data


def write_exchange(directory, request):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    number = request["external_id"].rsplit(":", 1)[-1]
    target = directory / f"{request['operation']}-{number}-{uuid4().hex[:12]}.json"
    # Читатель не увидит недописанный JSON: файл появляется после полной записи.
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as f:
        temp = Path(f.name)
    try:
        temp.write_text(json.dumps(request, ensure_ascii=False, indent=2, allow_nan=False),
                        encoding="utf-8")
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return target


def log_event(path, action, status, detail):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    event = {"time": datetime.now(timezone.utc).isoformat(), "operation": action,
             "status": status, "detail": detail}
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(event, ensure_ascii=False) + "\n")


def run_action(config, action, argument):
    try:
        if action == "import":
            file = Path(argument)
        elif action in ("find", "send", "export"):
            number = positive_id(argument)
            if action == "find":
                request = make_request("find_card", number)
            else:
                row = fetch_check(config["project_api_url"], number)
                request = make_request("create_card", number, row)
            file = write_exchange(config["exchange_directory"], request)
        else:
            raise ValueError("Неизвестная команда.")
        if action == "export":
            result = {"status": "exported", "file": str(file)}
        else:
            result = process_exchange(file, config["emulator_database"])
    except (OSError, ValueError, sqlite3.Error, http.client.HTTPException) as error:
        log_event(config["log_path"], action, "error", str(error))
        raise
    log_event(config["log_path"], action, result["status"],
              {"file": str(file), "external_id": result.get("external_id"),
               "card_id": result.get("card_id")})
    return result


def main():
    parser = argparse.ArgumentParser(description="Файловый обмен с учебной CRM")
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    parser.add_argument("action", choices=("send", "find", "export", "import"))
    parser.add_argument("argument", help="ID проверки либо путь к JSON для import")
    args = parser.parse_args()
    try:
        result = run_action(load_config(args.config), args.action, args.argument)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2 if result["status"] in ("conflict", "not_found") else 0
    except (OSError, ValueError, sqlite3.Error, http.client.HTTPException) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
