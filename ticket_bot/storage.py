import csv
import json
import sqlite3
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    chat_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    priority TEXT NOT NULL,
    department TEXT NOT NULL,
    issue TEXT NOT NULL,
    object_name TEXT NOT NULL,
    messages TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new'
);
CREATE TABLE IF NOT EXISTS drafts (
    chat_id INTEGER PRIMARY KEY,
    messages TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS processed (
    update_id INTEGER PRIMARY KEY,
    reply TEXT NOT NULL,
    outcome TEXT NOT NULL,
    ticket_id INTEGER
);
"""


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def get_draft(db, chat_id):
        row = db.execute("SELECT messages FROM drafts WHERE chat_id=?", (chat_id,)).fetchone()
        return json.loads(row["messages"]) if row else []

    @staticmethod
    def save_draft(db, chat_id, messages):
        db.execute(
            "INSERT INTO drafts VALUES (?, ?) ON CONFLICT(chat_id) DO UPDATE SET messages=excluded.messages",
            (chat_id, json.dumps(messages, ensure_ascii=False)),
        )

    @staticmethod
    def clear_draft(db, chat_id):
        db.execute("DELETE FROM drafts WHERE chat_id=?", (chat_id,))

    @staticmethod
    def create_ticket(db, chat_id, analysis, department, messages):
        cursor = db.execute(
            """INSERT INTO tickets (chat_id, category, priority, department, issue, object_name, messages)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (chat_id, analysis.category, analysis.priority, department, analysis.issue,
             analysis.object_name, json.dumps(messages, ensure_ascii=False)),
        )
        return cursor.lastrowid

    def tickets(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM tickets ORDER BY id")]

    def export_csv(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fields = ["id", "created_at", "chat_id", "category", "priority", "department",
                  "issue", "object_name", "messages", "status"]
        rows = self.tickets()
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fields, delimiter=";")
            writer.writeheader()
            for row in rows:
                # Безопасное открытие пользовательского текста в электронных таблицах.
                for field in ("issue", "object_name"):
                    if row[field].startswith(("=", "+", "-", "@", "\t", "\r")):
                        row[field] = "'" + row[field]
                writer.writerow(row)
        return len(rows)
