"""Статистика проверок и линейный прогноз количества проверок."""

import argparse
import json

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sqlalchemy.orm import Session

from storage.models import check_details, checks_with_matrices, make_engine


def summarize(records):
    if not records:
        return {
            "total": 0, "symmetric": 0, "asymmetric": 0,
            "symmetric_percent": None, "average_size": None,
            "daily": [], "forecast": None,
        }

    data = pd.DataFrame(records)
    dates = pd.to_datetime(data["created_at"], utc=True).dt.floor("D")
    empirical = dates.value_counts().sort_index()
    latest = empirical.index[-1]
    first = max(empirical.index[0], latest - pd.Timedelta(days=29))
    calendar = pd.date_range(first, latest, freq="D")
    daily = empirical.reindex(calendar, fill_value=0)
    forecast = None

    if (daily > 0).sum() >= 3:
        days = np.arange(len(daily), dtype=float).reshape(-1, 1)
        model = LinearRegression().fit(days, daily.to_numpy(dtype=float))
        next_checks = float(model.predict([[len(daily)]])[0])
        forecast = {
            "date": (latest + pd.Timedelta(days=1)).date().isoformat(),
            "estimated_checks": round(max(0.0, next_checks), 2),
        }

    symmetric = int(data["symmetric"].sum())
    return {
        "total": len(data),
        "symmetric": symmetric,
        "asymmetric": len(data) - symmetric,
        "symmetric_percent": round(100 * symmetric / len(data), 2),
        "average_size": round(float(np.mean(data["size"])), 2),
        "daily": [
            {"date": day.date().isoformat(), "checks": int(count)}
            for day, count in daily.items()
        ],
        "forecast": forecast,
    }


def history_summary(session):
    return summarize([
        check_details(check)
        for check in session.scalars(checks_with_matrices()).unique()
    ])


def demo_summary():
    records = [
        {"created_at": f"2026-12-0{day}T12:00:00Z", "size": 2, "symmetric": i % 2 == 0}
        for day in (1, 2, 3)
        for i in range(day)
    ]
    return summarize(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true",
                        help="Использовать демонстрационные данные за три дня")
    args = parser.parse_args()
    if args.demo:
        print("Учебный набор за три дня")
        report = demo_summary()
    else:
        with Session(make_engine()) as session:
            report = history_summary(session)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
