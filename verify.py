"""Проверка workflow на наборе входов с реальной моделью или контрольными ответами."""
import argparse
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import requests

from ticket_bot.ai import AIAnalyzer
from ticket_bot.config import Config
from ticket_bot.storage import Store
from ticket_bot.workflow import Workflow


def answer(category, issue, object_name, priority="normal", is_request=True):
    return {
        "is_request": is_request, "category": category, "priority": priority,
        "issue": issue, "object_name": object_name,
    }


CASES = [
    ("Доступ", "Не могу войти в корпоративную почту, пишет «доступ запрещён».",
     "created", answer("access", "Отказано во входе в почту", "Корпоративная почта")),
    ("Оборудование", "Принтер в кабинете 204 зажевал бумагу.",
     "created", answer("hardware", "Принтер зажевал бумагу", "Принтер, кабинет 204")),
    ("ПО", "При запуске Excel появляется ошибка, файл не открывается.",
     "created", answer("software", "Ошибка при запуске Excel", "Excel")),
    ("Сеть, высокий приоритет", "Во всём офисе пропал интернет, 30 сотрудников не могут работать.",
     "created", answer("network", "Нет интернета у 30 сотрудников", "Интернет в офисе", "high")),
    ("Нет информации", "Помогите, не работает.",
     "clarification", answer(None, None, None)),
    ("Уточнение", "Не включается проектор в переговорной 3.",
     "created", answer("hardware", "Не включается проектор", "Проектор, переговорная 3")),
    ("Постороннее сообщение", "Спасибо, хорошего дня!",
     "not_request", answer(None, None, None, is_request=False)),
    ("Пустое сообщение", "   ", "invalid", None),
]


def mock_response(data):
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps({
        "done": True, "done_reason": "stop",
        "message": {"content": json.dumps(data, ensure_ascii=False)},
    }).encode("utf-8")
    return response


def run(live=False):
    config = Config.load()
    mode = "live" if live else "fixture"
    folder = Path("evidence") / f"{mode}-{datetime.now():%Y%m%d-%H%M%S-%f}"
    folder.mkdir(parents=True)
    store = Store(folder / "verification.sqlite3")
    engine = Workflow(AIAnalyzer(config.ai_url, config.ai_model), store)
    rows = []

    def check(index, name, text, expected, model_data, chat_id, forced_error=None):
        begin = time.monotonic()
        if forced_error is not None:
            with patch("ticket_bot.ai.requests.post", side_effect=forced_error):
                result = engine.process(index, chat_id, text)
        elif not live or model_data is None:
            with patch("ticket_bot.ai.requests.post", return_value=mock_response(model_data)) as post:
                result = engine.process(index, chat_id, text)
                if model_data is None:
                    assert not post.called, "Невалидный вход дошёл до ИИ"
        else:
            result = engine.process(index, chat_id, text)
        ticket = next((t for t in store.tickets() if t["id"] == result.ticket_id), None)
        passed = result.outcome == expected
        if expected == "created":
            passed = passed and bool(
                ticket and ticket["category"] == model_data["category"]
                and ticket["priority"] == model_data["priority"]
            )
        item = {
            "case": name, "input": text, "expected": expected,
            "actual": result.outcome, "passed": passed, "reply": result.reply,
            "ticket_id": result.ticket_id, "category": ticket["category"] if ticket else None,
            "expected_category": model_data["category"] if expected == "created" else None,
            "priority": ticket["priority"] if ticket else None,
            "expected_priority": model_data["priority"] if expected == "created" else None,
            "duration_s": round(time.monotonic() - begin, 2),
            "mode": "fixture" if forced_error is not None or not live else "live",
        }
        rows.append(item)
        print(f"{'PASS' if passed else 'FAIL'} {index:02} {name} -> {result.outcome}", flush=True)

    for index, (name, text, expected, data) in enumerate(CASES, 1):
        chat_id = 105 if index == 6 else 100 + index
        check(index, name, text, expected, data, chat_id)

    if not live:
        check(9, "Отказ API", "Не работает сканер на ресепшене.", "error", None, 109,
              requests.ConnectionError("test"))
        check(10, "Повтор после отказа", "/retry", "created",
              answer("hardware", "Не работает сканер", "Сканер на ресепшене"), 109)
        check(11, "Некорректная категория модели", "Сломалась мышь.", "error",
              answer("unknown", "Сломалась мышь", "Мышь"), 111)
        count_before = len(store.tickets())
        with patch("ticket_bot.ai.requests.post") as post:
            replay = engine.process(1, 101, CASES[0][1])
            assert replay.ticket_id == rows[0]["ticket_id"] and not post.called
            assert len(store.tickets()) == count_before
        print("PASS повторная доставка update_id без дублирования")

    store.export_csv(folder / "tickets.csv")
    report = {
        "mode": mode, "model": config.ai_model,
        "cases": rows, "passed": sum(row["passed"] for row in rows),
        "total": len(rows), "ticket_count": len(store.tickets()),
    }
    (folder / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Результат: {report['passed']}/{report['total']}, заявок: {report['ticket_count']}")
    print(f"Материалы: {folder.resolve()}")
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Использовать запущенную Ollama")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    raise SystemExit(run(args.live))
