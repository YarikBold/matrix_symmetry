"""Логическая модель для проверки симметричности матриц."""

import json
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

from src.processing_module import is_symmetric


RULES_PATH = Path(__file__).resolve().parent.parent / "rules.json"


def is_finite_number(value):
    """Проверяет, что элемент подходит для вычислений проекта."""
    if type(value) not in (int, float):
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


def collect_facts(matrix):
    """Вычисляет факты, необходимые для проверки правил."""
    if not isinstance(matrix, list) or not matrix:
        return {"has_rows": False}
    size = len(matrix)
    facts = {"has_rows": True, "size": size}
    facts["square"] = all(isinstance(row, list) and len(row) == size for row in matrix)
    if not facts["square"]:
        return facts
    facts["finite"] = all(is_finite_number(value) for row in matrix for value in row)
    if not facts["finite"]:
        return facts
    facts["zero"] = all(value == 0 for row in matrix for value in row)
    facts["diagonal"] = all(
        value == 0
        for i, row in enumerate(matrix)
        for j, value in enumerate(row)
        if i != j
    )
    facts["symmetric"] = is_symmetric(matrix)
    return facts


def load_rules(path=RULES_PATH):
    return json.loads(path.read_text(encoding="utf-8"))


def analyze(matrix, rules):
    """Возвращает первое правило, условие которого выполнено."""
    facts = collect_facts(matrix)
    for rule in rules:
        if all(facts.get(key) == value for key, value in rule["when"].items()):
            return rule
    raise ValueError("Для этих фактов в базе знаний нет подходящего правила.")


def add_rule(base_id, size, advice, path=RULES_PATH):
    """Сохраняет уточняющее правило для выбранного порядка матрицы."""
    if base_id not in ("R5", "R6", "R7", "R8"):
        raise ValueError("Выберите одно из правил R5–R8.")
    if size < 2 or not advice.strip():
        raise ValueError("Порядок должен быть от 2, а рекомендация — непустой.")

    rules = load_rules(path)
    rule_id = f"{base_id}-{size}"
    if any(rule["id"] == rule_id for rule in rules):
        raise ValueError(f"Правило {rule_id} уже существует.")

    # Уточняющее правило проверяется раньше общего правила.
    index = next(i for i, rule in enumerate(rules) if rule["id"] == base_id)
    base_rule = rules[index]
    rule = {
        "id": rule_id,
        "when": {**base_rule["when"], "size": size},
        "advice": advice.strip(),
        "reason": f'{base_rule["reason"]} Порядок матрицы равен {size}.',
    }
    rules.insert(index, rule)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temp_path = Path(temp.name)
        json.dump(rules, temp, ensure_ascii=False, indent=2)
        temp.write("\n")
    try:
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)
    return rule_id


def show_result(matrix):
    rule = analyze(matrix, load_rules())
    print("Рекомендация:", rule["advice"])
    print(f'Сработало правило {rule["id"]}: {rule["reason"]}')


def analyze_saved(check_id):
    """Читает исходную матрицу сохранённой проверки из SQLite ЛР № 5."""
    from sqlalchemy import inspect
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.orm import Session
    from storage.models import find_check, make_engine

    engine = make_engine()
    try:
        database = engine.url.database
        if not database or not Path(database).is_file():
            raise ValueError("Файл SQLite ЛР № 5 не найден.")
        if not inspect(engine).has_table("symmetry_checks"):
            raise ValueError("База ЛР № 5 не подготовлена. Проверьте файл SQLite.")
        with Session(engine) as session:
            check = find_check(session, check_id)
            if check is None:
                raise ValueError(f"Проверка № {check_id} отсутствует.")
            matrix = check.matrix.grid()
            print(f"Запись № {check.id} из SQLite: {check.title}")
            print("Матрица:", matrix)
            show_result(matrix)
    except SQLAlchemyError as error:
        raise ValueError("Не удалось прочитать проверку из SQLite.") from error
    finally:
        engine.dispose()


def main():
    print("Экспертная система проверки симметричности матриц")
    print("1 — ввести матрицу")
    print("2 — прочитать запись из SQLite")
    print("3 — добавить правило")
    print("0 — выйти")
    while True:
        try:
            choice = input("\nВыберите действие: ").strip()
            if choice == "0":
                break
            if choice == "1":
                matrix = json.loads(input("Матрица в JSON: "))
                show_result(matrix)
            elif choice == "2":
                analyze_saved(int(input("Номер проверки: ")))
            elif choice == "3":
                print("R5 — нулевая, R6 — диагональная, R7 — симметричная, R8 — несимметричная.")
                base_id = input("Какое правило уточнить: ").strip().upper()
                size = int(input("Порядок матрицы: "))
                advice = input("Новая рекомендация: ")
                rule_id = add_rule(base_id, size, advice)
                print(f"Правило {rule_id} сохранено в rules.json.")
            else:
                print("Доступные действия: 1, 2, 3, 0.")
        except (ValueError, OSError) as error:
            print("Ошибка:", error)
        except ModuleNotFoundError:
            print("Для чтения SQLite нужны зависимости ЛР № 5.")
        except (EOFError, KeyboardInterrupt):
            break


if __name__ == "__main__":
    main()
