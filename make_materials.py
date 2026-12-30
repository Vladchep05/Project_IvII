"""Собирает PDF-презентацию и архив проекта из результатов выполненных проверок."""
import argparse
import json
import shutil
import zipfile
from pathlib import Path

import fitz


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "submission"
FONT = Path("C:/Windows/Fonts/arial.ttf")
BOLD = Path("C:/Windows/Fonts/arialbd.ttf")
BG = (0.055, 0.09, 0.14)
INK = (0.94, 0.96, 0.99)
MUTED = (0.66, 0.75, 0.82)
TEAL = (0.35, 0.88, 0.73)
BLUE = (0.42, 0.68, 0.98)
PANEL = (0.10, 0.16, 0.23)
GOLD = (0.98, 0.78, 0.40)
W, H = 960, 540
OUTCOMES = {
    "created": "Зарегистрирована", "clarification": "Уточнение",
    "not_request": "Посторонний текст", "invalid": "Отклонён",
    "error": "Черновик сохранён", "cancelled": "Отменена",
}


def read_report(path):
    return json.loads(path.read_text(encoding="utf-8"))


class Slides:
    def __init__(self):
        self.doc = fitz.open()
        self.fonts = {"Arial": fitz.Font(fontfile=str(FONT)), "ArialBold": fitz.Font(fontfile=str(BOLD))}

    def page(self, title, subtitle=None):
        p = self.doc.new_page(width=W, height=H)
        p.draw_rect(p.rect, color=None, fill=BG)
        p.insert_font(fontname="Arial", fontfile=str(FONT))
        p.insert_font(fontname="ArialBold", fontfile=str(BOLD))
        self.text(p, 54, 28, "ПРОЕКТ 4   /   АВТОМАТИЗАЦИЯ", 12, TEAL, True)
        self.text(p, 54, 63, title, 32, INK, True)
        if subtitle:
            self.text(p, 55, 104, subtitle, 15, MUTED)
        p.draw_line((54, 500), (906, 500), color=PANEL, width=1)
        self.text(p, 54, 513, "IT Support Bot   /   Python + Ollama + SQLite", 11, MUTED)
        self.text(p, 875, 511, f"{len(self.doc):02}", 14, TEAL, True)
        return p

    def text(self, p, x, y, content, size, color=INK, bold=False, width=850, line_height=None):
        face = "ArialBold" if bold else "Arial"
        font = self.fonts[face]
        line_height = line_height or size * 1.25
        lines = []
        for paragraph in str(content).split("\n"):
            current = ""
            for word in paragraph.split():
                trial = (current + " " + word).strip()
                if current and font.text_length(trial, fontsize=size) > width:
                    lines.append(current)
                    current = word
                else:
                    current = trial
            lines.append(current)
        for i, line in enumerate(lines):
            p.insert_text((x, y + size + i * line_height), line, fontsize=size,
                          fontname=face, color=color)
        return y + len(lines) * line_height

    def panel(self, p, x, y, w, h, heading, body, accent=TEAL):
        p.draw_rect(fitz.Rect(x, y, x + w, y + h), color=None, fill=PANEL)
        p.draw_rect(fitz.Rect(x, y, x + 4, y + h), color=None, fill=accent)
        self.text(p, x + 18, y + 14, heading, 22, accent, True, w-36)
        self.text(p, x + 18, y + 49, body, 16, INK, width=w-36)

    def node(self, p, x, y, w, h, label, accent=BLUE):
        p.draw_rect(fitz.Rect(x, y, x+w, y+h), color=accent, fill=PANEL, width=1.4)
        self.text(p, x+12, y+9, label, 15, INK, True, w-24)

    @staticmethod
    def arrow(p, x1, y1, x2, y2, accent=MUTED):
        import math
        p.draw_line((x1, y1), (x2, y2), color=accent, width=1.6)
        a = math.atan2(y2-y1, x2-x1)
        for side in (-0.45, 0.45):
            p.draw_line((x2, y2), (x2-9*math.cos(a+side), y2-9*math.sin(a+side)),
                        color=accent, width=1.6)


def create_pdf(report, fixture, author, cloud_url):
    s = Slides()
    p = s.page("IT Support Bot")
    s.text(p, 54, 152, "ИИ помогает разобраться\nв заявке пользователя", 44, INK, True, 570, 55)
    s.text(p, 56, 298, "Telegram-бот для приёма, классификации и регистрации обращений в ИТ-службу.",
           22, MUTED, width=535)
    s.panel(p, 650, 152, 256, 177, "Рабочий процесс",
            "Сообщение в Telegram\n↓\nЛокальная модель Qwen\n↓\nЗапись в SQLite")
    s.text(p, 56, 437, author or "Автор и группа — указать перед сдачей", 16, TEAL, True)

    p = s.page("Задача и полезный результат",
               "Повторяющийся процесс приёма заявок от сотрудников")
    s.panel(p, 54, 153, 412, 138, "Вход", "Свободный текст: «Не включается принтер в кабинете 204».")
    s.panel(p, 484, 153, 422, 138, "Обработка", "Проверка текста, анализ смысла, категория, приоритет и ответственная группа.")
    s.panel(p, 54, 308, 412, 138, "Результат", "Новая запись в SQLite, номер заявки и подтверждение в Telegram.")
    s.panel(p, 484, 308, 422, 138, "Повторяемость", "Очередные сообщения обрабатываются автоматически. Черновики переживают перезапуск.")

    p = s.page("Схема workflow", "Пять этапов между входом и уведомлением")
    for x, y, w, h, label, color in [
        (55,155,150,55,"Telegram\nсообщение",TEAL),
        (232,155,150,55,"1. Проверка\nвхода",BLUE),
        (409,155,150,55,"2. Контекст\nчерновика",BLUE),
        (586,155,150,55,"3. Ollama\nклассификация",TEAL),
        (763,155,143,55,"4. Правила\nмаршрутизации",BLUE),
        (763,277,143,57,"5. Запись\nв SQLite",BLUE),
        (763,394,143,57,"Ответ\nв Telegram",TEAL),
        (409,277,260,57,"Недостаточно данных\nсохранить черновик",GOLD),
        (409,394,260,57,"Запрос уточнения\nили команда /retry",GOLD),
        (55,277,260,57,"Неверный ввод\nсообщение об ошибке",GOLD),
    ]:
        s.node(p,x,y,w,h,label,color)
    for x1,x2 in [(205,232),(382,409),(559,586),(736,763)]:
        s.arrow(p,x1,182,x2,182)
    s.arrow(p,834,210,834,277); s.arrow(p,834,334,834,394)
    s.arrow(p,795,210,669,291,GOLD); s.arrow(p,538,334,538,394,GOLD)
    s.arrow(p,307,210,240,277,GOLD)
    s.text(p, 847, 235, "готово", 11, TEAL)
    s.text(p, 670, 236, "неполно", 11, GOLD)
    s.text(p, 55, 464, "Ошибка модели → сохранить контекст и предложить /retry", 14, MUTED)

    p = s.page("Что выполняет ИИ", "Модель Qwen2.5 через Ollama возвращает пять полей в JSON")
    s.panel(p, 54, 151, 405, 310, "Семантический анализ",
            "• Заявка или постороннее сообщение\n• Категория\n• Приоритет\n• Описание проблемы\n• Объект заявки\n\nМодель учитывает уточнения, отсутствующие сведения возвращает как null.")
    s.panel(p, 478, 151, 428, 310, "Обычная логика",
            "• Проверка JSON и допустимых значений\n• Проверка обязательных полей\n• Назначение ответственной группы\n• Сохранение черновика или заявки\n• Защита от повторной регистрации", BLUE)

    kind = "Реальная Ollama" if report["mode"] == "live" else "Контрольные ответы API"
    p = s.page("Результаты запусков", f"{kind} / {report['passed']} из {report['total']} проверок прошли")
    headings = ("Сценарий", "Фактический результат", "Проверка")
    for x, label in zip((62, 398, 785), headings):
        s.text(p, x, 143, label, 15, TEAL, True)
    top = 173
    for idx, case in enumerate(report["cases"][:8]):
        y = top + idx*37
        p.draw_rect(fitz.Rect(54,y,906,y+34),color=None,fill=PANEL)
        s.text(p, 62, y+7, case["case"], 15, INK, width=325)
        s.text(p, 398, y+7, OUTCOMES.get(case["actual"],case["actual"]),15,INK,width=365)
        s.text(p, 785, y+7, "Пройдено" if case["passed"] else "Ошибка", 15,
               TEAL if case["passed"] else GOLD, True, 110)
    s.text(p, 55, 470, f"Заявок в тестовой базе: {report['ticket_count']}    /    Полные данные в results.json и tickets.csv",
           14, MUTED)

    p = s.page("Проблемный сценарий", "Неполная заявка и восстановление после ошибки")
    a = next((x for x in report["cases"] if x["case"] == "Нет информации"), None)
    b = next((x for x in report["cases"] if x["case"] == "Уточнение"), None)
    s.panel(p, 54, 150, 410, 146, "Первое сообщение", f"«{a['input']}»\nРезультат: {OUTCOMES.get(a['actual'], a['actual'])}.", GOLD)
    s.panel(p, 482, 150, 424, 146, "Уточнение", f"«{b['input']}»\nРезультат: {OUTCOMES.get(b['actual'], b['actual'])}.")
    s.panel(p, 54, 312, 852, 152, "Отказ внешнего сервиса",
            f"Контрольные испытания: {fixture['passed']}/{fixture['total']}. При имитации недоступности Ollama черновик сохранён. Команда /retry зарегистрировала заявку после восстановления. Некорректная категория модели отклонена.")

    telegram_proof = OUT / "telegram-complete.png"
    if telegram_proof.exists():
        p = s.page("Сквозная проверка в Telegram", "Фактическая переписка с @ItSupportTaskBot")
        p.insert_image(fitz.Rect(54, 148, 436, 475), filename=str(telegram_proof), keep_proportion=True)
        s.panel(p, 456, 148, 450, 97, "Заявка №1", "Wi-Fi, сеть и связь, обычный приоритет.")
        s.panel(p, 456, 258, 450, 97, "Неполная заявка", "Бот запросил описание проблемы и объект.", GOLD)
        s.panel(p, 456, 368, 450, 97, "Заявка №2", "После уточнения зарегистрирована в SQLite.")

    p = s.page("Материалы и декларация", "Исходный код, выгрузка тестов и видеодемонстрация")
    s.panel(p, 54, 151, 852, 125, "Ссылка на материалы",
            cloud_url or "Облачная папка: добавить публичную ссылку перед загрузкой PDF в Moodle.")
    if cloud_url:
        p.insert_link({"kind":fitz.LINK_URI, "from":fitz.Rect(67,200,890,262), "uri":cloud_url})
    s.panel(p, 54, 294, 852, 167, "Использование ИИ",
            "Ollama/Qwen2.5 — извлечение смысла и классификация обращений. ChatGPT/Codex — помощь с проектированием, Python-кодом, тестами и подготовкой материалов. Автору необходимо указать свой фактический вклад и самостоятельно проверить демонстрацию перед сдачей.")
    s.doc.save(OUT / "project.pdf", deflate=True, garbage=4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--author", default="")
    parser.add_argument("--cloud-url", default="")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    fixtures = sorted(ROOT.glob("evidence/fixture-*/results.json"))
    lives = sorted(ROOT.glob("evidence/live-*/results.json"))
    if not fixtures:
        parser.error("Сначала выполните python verify.py")
    selected = args.report or (lives or fixtures)[-1]
    OUT.mkdir(exist_ok=True)
    report, fixture = read_report(selected), read_report(fixtures[-1])
    create_pdf(report, fixture, args.author, args.cloud_url)
    shutil.copy2(selected, OUT / "results.json")
    shutil.copy2(selected.parent / "tickets.csv", OUT / "tickets.csv")
    shutil.copy2(fixtures[-1], OUT / "control-results.json")
    with zipfile.ZipFile(OUT / "source.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        files = [ROOT / f for f in ("bot.py","verify.py","make_materials.py","make_demo.py",
                                    "README.md","requirements.txt",".env.example",".gitignore")]
        files += list((ROOT / "ticket_bot").glob("*.py"))
        for file in files:
            archive.write(file, file.relative_to(ROOT))
    print(f"Материалы собраны: {OUT}")


if __name__ == "__main__":
    main()
