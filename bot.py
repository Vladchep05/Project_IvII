"""Запуск Telegram-бота или экспорт заявок."""
import argparse
import logging
import sys

from ticket_bot.ai import AIAnalyzer
from ticket_bot.config import Config
from ticket_bot.storage import Store
from ticket_bot.telegram import Telegram, TelegramError
from ticket_bot.workflow import Workflow


def main():
    parser = argparse.ArgumentParser(description="Telegram-бот службы поддержки")
    parser.add_argument("--export", metavar="CSV", help="Экспортировать заявки из базы в CSV")
    args = parser.parse_args()
    config = Config.load()
    store = Store(config.database)
    if args.export:
        print(f"Выгружено заявок: {store.export_csv(args.export)}")
        return 0
    if not config.telegram_token:
        print("Укажите TELEGRAM_BOT_TOKEN в файле .env (см. .env.example).", file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    workflow = Workflow(AIAnalyzer(config.ai_url, config.ai_model), store)
    try:
        Telegram(config.telegram_token).run(workflow)
    except KeyboardInterrupt:
        print("\nБот остановлен.")
    except TelegramError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
