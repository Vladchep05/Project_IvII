from dataclasses import dataclass
import logging

from .ai import AnalysisError, CATEGORIES, PRIORITIES


MAX_TEXT = 3000
MAX_MESSAGES = 8
WELCOME = (
    "Здравствуйте! Опишите проблему или нужное действие одним сообщением. "
    "Укажите, с какой программой, устройством или местом связана заявка.\n\n"
    "Например: «Не подключается Wi-Fi в кабинете 204».\n"
    "/cancel — отменить черновик, /retry — повторить анализ, /status — последняя заявка.\n"
    "Не отправляйте пароли и другие секретные данные."
)


@dataclass(frozen=True)
class Result:
    outcome: str
    reply: str
    ticket_id: int | None = None


class Workflow:
    def __init__(self, analyzer, store):
        self.analyzer = analyzer
        self.store = store

    def process(self, update_id, chat_id, text):
        # Один update_id создаёт максимум одну заявку, даже при повторной доставке.
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute(
                "SELECT outcome, reply, ticket_id FROM processed WHERE update_id=?", (update_id,)
            ).fetchone()
            if previous:
                return Result(**dict(previous))
            result = self._process(db, chat_id, text)
            db.execute(
                "INSERT INTO processed (update_id, reply, outcome, ticket_id) VALUES (?, ?, ?, ?)",
                (update_id, result.reply, result.outcome, result.ticket_id),
            )
            return result

    def _process(self, db, chat_id, text):
        # Этап 1. Проверка и нормализация входа.
        if not isinstance(text, str) or not text.strip():
            return Result("invalid", "Отправьте описание заявки обычным текстом.")
        text = text.strip()
        if len(text) > MAX_TEXT:
            return Result("invalid", f"Сократите сообщение до {MAX_TEXT} символов.")
        if text in ("/start", "/help"):
            return Result("help", WELCOME)
        if text == "/cancel":
            self.store.clear_draft(db, chat_id)
            return Result("cancelled", "Черновик отменён. Можно отправить новую заявку.")
        if text == "/status":
            last = db.execute(
                "SELECT id, issue, status FROM tickets WHERE chat_id=? ORDER BY id DESC LIMIT 1",
                (chat_id,),
            ).fetchone()
            if not last:
                return Result("status", "У вас пока нет зарегистрированных заявок.")
            status = {"new": "новая"}.get(last["status"], last["status"])
            return Result("status", f"Заявка №{last['id']}: {last['issue']}\nСтатус: {status}.")
        if text.startswith("/") and text != "/retry":
            return Result("invalid", "Неизвестная команда. Используйте /help.")

        # Этап 2. Восстановление контекста предыдущих уточнений.
        messages = self.store.get_draft(db, chat_id)
        if text == "/retry":
            if not messages:
                return Result("invalid", "Нет черновика для повторного анализа.")
        else:
            if len(messages) >= MAX_MESSAGES:
                return Result("invalid", "Слишком много уточнений. /retry или /cancel и новая заявка.")
            messages.append(text)

        # Этап 3. Семантический анализ и строгая проверка ответа модели.
        try:
            analysis = self.analyzer.analyze(messages)
        except AnalysisError as exc:
            logging.warning("Анализ не выполнен: %s", exc)
            self.store.save_draft(db, chat_id, messages)
            return Result("error", "Не удалось проанализировать заявку. Черновик сохранён. "
                          "Попробуйте /retry позже.")

        # Этап 4. Детерминированное ветвление и маршрутизация.
        if not analysis.is_request:
            if len(messages) > 1:
                return Result("clarification", "Уточните описание проблемы или используйте /cancel.")
            self.store.clear_draft(db, chat_id)
            return Result("not_request", "Опишите проблему или действие, с которым нужна помощь.")

        missing = []
        if not analysis.issue:
            missing.append("Что произошло или какое действие требуется?")
        if not analysis.object_name:
            missing.append("С какой программой, устройством или местом это связано?")
        if not analysis.category and not missing:
            missing.append("Уточните характер проблемы: доступ, ПО, оборудование, сеть или другое?")
        if missing:
            self.store.save_draft(db, chat_id, messages)
            return Result("clarification", "Нужно уточнение.\n" + "\n".join(missing))

        # Этап 5. Запись заявки и назначение ответственной группы.
        category, department = CATEGORIES[analysis.category]
        ticket_id = self.store.create_ticket(db, chat_id, analysis, department, messages)
        self.store.clear_draft(db, chat_id)
        reply = (
            f"Заявка №{ticket_id} зарегистрирована.\n"
            f"Категория: {category}\n"
            f"Приоритет: {PRIORITIES[analysis.priority]}\n"
            f"Ответственная группа: {department}\n"
            f"Описание: {analysis.issue}\n"
            f"Объект: {analysis.object_name}"
        )
        return Result("created", reply, ticket_id)
