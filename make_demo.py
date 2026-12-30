"""Создаёт короткое MP4 с фактическими входами и ответами проверенного workflow."""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parent
SIZE = (1280, 720)
FPS = 5
BACKGROUND = "#0e1724"
PANEL = "#18283a"
TEXT = "#f0f5fa"
MUTED = "#a5b9c8"
TEAL = "#65e3bf"
GOLD = "#f5ca66"
FONTS = Path("C:/Windows/Fonts")


def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ("arialbd.ttf" if bold else "arial.ttf")), size)


def wrap(draw, text, face, width):
    lines = []
    for part in text.split("\n"):
        line = ""
        for word in part.split():
            test = (line + " " + word).strip()
            if line and draw.textlength(test, font=face) > width:
                lines.append(line)
                line = word
            else:
                line = test
        lines.append(line)
    return "\n".join(lines)


def frame(title, mode, left_label, left, right_label, right, footer, passed=True):
    image = Image.new("RGB", SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.text((55, 43), "IT SUPPORT BOT  /  " + mode, font=font(21, True), fill=TEAL)
    draw.text((54, 91), title, font=font(42, True), fill=TEXT)
    draw.rounded_rectangle((54, 180, 596, 612), radius=16, fill=PANEL)
    draw.rounded_rectangle((618, 180, 1226, 612), radius=16, fill=PANEL)
    draw.text((79, 208), left_label, font=font(25, True), fill=MUTED)
    draw.text((642, 208), right_label, font=font(25, True), fill=TEAL if passed else GOLD)
    draw.multiline_text((79, 267), wrap(draw, left, font(29), 480),
                        font=font(29), fill=TEXT, spacing=11)
    draw.multiline_text((642, 267), wrap(draw, right, font(24), 548),
                        font=font(24), fill=TEXT, spacing=8)
    draw.text((55, 657), footer, font=font(22), fill=MUTED)
    return image


def executable():
    binary = shutil.which("ffmpeg")
    if binary:
        return binary
    sys.path.insert(0, str(ROOT / "data/video-deps"))
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def telegram_frame(title, source, explanation):
    image = Image.new("RGB", SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.text((55, 43), "IT SUPPORT BOT  /  РЕАЛЬНЫЙ TELEGRAM", font=font(21, True), fill=TEAL)
    draw.text((54, 91), title, font=font(42, True), fill=TEXT)
    proof = ImageOps.contain(Image.open(source).convert("RGB"), (740, 470), Image.Resampling.LANCZOS)
    image.paste(proof, (55+(740-proof.width)//2, 175+(470-proof.height)//2))
    draw.rounded_rectangle((825, 180, 1225, 635), radius=16, fill=PANEL)
    draw.text((850, 210), "ФАКТИЧЕСКИЙ РЕЗУЛЬТАТ", font=font(23, True), fill=TEAL)
    draw.multiline_text((850, 271), wrap(draw, explanation, font(28), 350),
                        font=font(28), fill=TEXT, spacing=12)
    draw.text((55, 657), "@ItSupportTaskBot   /   Данные проверены в SQLite", font=font(22), fill=MUTED)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / "submission/results.json")
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    mode = "ЖИВАЯ OLLAMA" if report["mode"] == "live" else "КОНТРОЛЬНАЯ ПРОВЕРКА"
    frames = [(
        frame("Как работает приём заявок", mode, "Вход", "Свободный текст пользователя",
              "Процесс", "Проверка → локальная модель Qwen → маршрутизация → SQLite",
              "Демонстрация записанных результатов python verify.py / verify.py --live"), 5
    )]
    for case in report["cases"][:8]:
        footer = f"Фактический результат: {case['actual']}   /   {case['duration_s']} c"
        frames.append((frame(case["case"], mode, "Входное сообщение",
                             case["input"].strip() or "(пустой текст)", "Ответ workflow",
                             case["reply"], footer, case["passed"]), 5))
    for name, title, description, seconds in [
        ("telegram-confirmation.png", "Заявка из Telegram",
         "Сообщение о Wi-Fi обработано моделью. Бот вернул номер 1, а запись появилась в SQLite.", 6),
        ("telegram-clarification.png", "Проверка ветвления",
         "Без описания и объекта бот сохранил черновик и запросил уточнение.", 6),
        ("telegram-complete.png", "Регистрация после уточнения",
         "Вторая заявка создана после сообщения о проекторе. В рабочей базе две записи.", 8),
    ]:
        source = ROOT / "submission" / name
        if source.exists():
            frames.append((telegram_frame(title, source, description), seconds))
    frames.append((frame(
        "Заявки сохранены", mode, "Проверка", f"Пройдено: {report['passed']}/{report['total']}\n"
        f"Модель: {report['model']}", "Данные",
        f"Записей SQLite: {report['ticket_count']}\nЭкспорт: tickets.csv\nОтчёт: results.json",
        "Исходный код: source.zip"), 5))
    out = ROOT / "submission/demo.mp4"
    cmd = [executable(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{SIZE[0]}x{SIZE[1]}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with process.stdin:
        for image, seconds in frames:
            data = image.tobytes()
            for _ in range(seconds * FPS):
                process.stdin.write(data)
    if process.wait():
        raise SystemExit("Ошибка кодирования видео")
    print(f"Видео создано: {out} ({sum(duration for _, duration in frames)} секунд)")


if __name__ == "__main__":
    main()
