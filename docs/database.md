# Хранилище и API проверки симметрии

ЛР № 5, вариант 3. Продолжен проект matrix_symmetry из ЛР № 1–4.
Используются SQLite, SQLAlchemy 2 и FastAPI. Функция из
src/processing_module.py определяет симметрию относительно главной
диагонали. Часть SQLite находится в пакете storage.

[Схема и нормализация](database_erd.md). Хранилище содержит таблицы
matrices, matrix_cells и symmetry_checks. Файл SQLite по умолчанию
создаётся в корне проекта. Адрес можно задать через SYMMETRY_DB_URL.

```bash
python -m storage.cli init
python -m storage.cli demo
python -m uvicorn storage.api:app --host 127.0.0.1 --port 8053
```

Веб-панель доступна по http://127.0.0.1:8053/, Swagger UI — по
http://127.0.0.1:8053/docs, спецификация — по /openapi.json.
Настройки фильтров хранятся в localStorage. Имена фильтруются без
учёта регистра, в том числе на кириллице.

| Метод | Маршрут | Ответ |
| --- | --- | --- |
| GET | /api/checks | 200, список проверок |
| POST | /api/checks | 201, созданная проверка и заголовок Location |
| GET | /api/checks/{check_id} | 200, матрица и результат |
| PUT | /api/checks/{check_id} | 200, полностью заменены название и матрица |
| DELETE | /api/checks/{check_id} | 204, проверка удалена |

GET списка принимает q (фрагмент названия), size (порядок матрицы)
и sort (newest, oldest или title). Неверные данные возвращают 422,
отсутствующая запись — 404. При PUT сохраняются id и дата создания.
Каскадное удаление удаляет связанную матрицу и её ячейки.

Пример POST и PUT:

```json
{"title":"Контроль 2 × 2","matrix":[[2,-1],[-1,4]]}
```

Пример ответа 201:

```json
{
  "id": 4,
  "title": "Контроль 2 × 2",
  "created_at": "2026-12-03T13:30:00Z",
  "size": 2,
  "matrix": [[2,-1],[-1,4]],
  "symmetric": true
}
```

Это квадратная матрица: элементы с индексами [0][1] и [1][0] равны,
поэтому признак symmetric имеет значение true.
