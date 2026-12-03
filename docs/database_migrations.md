# Миграции SQLite и анализ истории

Alembic использует SQLite из переменной SYMMETRY_DB_URL или файл
matrix_history.sqlite3 в корне проекта. Ревизия 0001 создаёт три
таблицы. Ревизия 0002 добавляет индекс (created_at, id) для сортировки.

## Новая база

```bash
python -m alembic upgrade head
python -m alembic current
python -m alembic check
```

## База уровней 1–2

Применяй этот порядок к файлу, который был создан командой init уровня 1.
Останови сервер, проверь таблицы командой python -m storage.cli schema и
сделай резервную копию файла SQLite. Если alembic current уже выводит
ревизию, пропусти stamp и выполни upgrade.

```bash
python -m alembic stamp 0001
python -m alembic upgrade head
python -m alembic current
python -m storage.cli list
```

stamp помечает уже созданную схему, затем upgrade устанавливает индекс.
Существующие матрицы и операции сохраняются. Откат только индекса —
`python -m alembic downgrade 0001`. Откат 0001 до base удаляет таблицы.

## Анализ

`python -m storage.analytics` читает историю SQLite. В Swagger маршрут
GET /api/analytics выводит ту же статистику. Интерфейс показывает долю
симметричных и средний порядок матриц. pandas группирует проверки по
UTC-датам, NumPy подготавливает ряд, LinearRegression из scikit-learn
оценивает количество проверок на день после последней записи.
Ряд ограничен последними 30 календарными днями перед этой датой.
Для прогноза нужны как минимум три дня с записями.

`python -m storage.analytics --demo` использует контрольный ряд с 1,
2 и 3 проверками. Ожидаемый прогноз для следующего дня равен 4.
Демонстрация помечена отдельно и не добавляет строки в рабочую базу.
