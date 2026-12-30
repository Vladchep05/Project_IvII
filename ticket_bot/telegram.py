import logging
import time

import requests


class TelegramError(Exception):
    def __init__(self, message, permanent=False, retry_after=0):
        super().__init__(message)
        self.permanent = permanent
        self.retry_after = retry_after


class Telegram:
    def __init__(self, token):
        self.url = f"https://api.telegram.org/bot{token}"

    def call(self, method, params=None, timeout=15):
        try:
            response = requests.post(f"{self.url}/{method}", json=params or {}, timeout=timeout)
            data = response.json()
        except (requests.RequestException, ValueError):
            raise TelegramError(f"Telegram недоступен ({method})") from None
        if not data.get("ok"):
            code = data.get("error_code", response.status_code)
            raise TelegramError(
                f"Telegram: {method}, код {code}",
                permanent=code in (400, 401, 403, 404),
                retry_after=data.get("parameters", {}).get("retry_after", 0),
            )
        return data["result"]

    def run(self, workflow):
        bot = self.call("getMe")
        print(f"Бот @{bot['username']} запущен. Для остановки нажмите Ctrl+C.")
        offset = None
        while True:
            try:
                options = {"timeout": 35, "allowed_updates": ["message"]}
                if offset is not None:
                    options["offset"] = offset
                updates = self.call("getUpdates", options, timeout=45)
                for update in updates:
                    message = update.get("message", {})
                    chat = message.get("chat", {})
                    if chat.get("type") == "private":
                        result = workflow.process(update["update_id"], chat["id"], message.get("text"))
                        try:
                            self.call("sendMessage", {"chat_id": chat["id"], "text": result.reply})
                        except TelegramError as exc:
                            if not exc.permanent:
                                raise
                            logging.warning("Не удалось отправить ответ: %s", exc)
                        logging.info("update=%s outcome=%s", update["update_id"], result.outcome)
                    offset = update["update_id"] + 1
            except TelegramError as exc:
                logging.warning("%s", exc)
                if exc.permanent:
                    raise
                time.sleep(max(3, exc.retry_after))
