"""
Простой веб-интерфейс: форма параметров отчёта и запись в Google Таблицу через report_service.

По умолчанию HTTP (TLS не настраивается). Секреты только из окружения.
"""

from __future__ import annotations

import os
import traceback
from datetime import date

from flask import Flask, flash, redirect, render_template, request, url_for

from google_sheets_crud import GoogleSheetsTableClient
from report_service import ReportParams, default_sheet_title, publish_report


def create_app() -> Flask:
    """Фабрика приложения: шаблоны из каталога web/templates."""
    app = Flask(__name__, template_folder="templates")
    app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "dev-only-insecure-key")

    @app.get("/")
    def index():
        today = date.today()
        return render_template(
            "index.html",
            default_from=today.replace(day=1).isoformat(),
            default_to=today.isoformat(),
            default_rows=10,
            spreadsheet_id=os.environ.get("GOOGLE_SPREADSHEET_ID", "").strip(),
            sheet_title=default_sheet_title(),
        )

    @app.post("/generate")
    def generate():
        sid = os.environ.get("GOOGLE_SPREADSHEET_ID", "").strip()
        if not sid:
            flash("Не задан GOOGLE_SPREADSHEET_ID в окружении.", "error")
            return redirect(url_for("index"))

        try:
            d_from = date.fromisoformat(request.form.get("date_from", "").strip())
            d_to = date.fromisoformat(request.form.get("date_to", "").strip())
        except ValueError:
            flash("Некорректный формат дат (ожидается ГГГГ-ММ-ДД).", "error")
            return redirect(url_for("index"))

        department = (request.form.get("department") or "").strip() or "Не указано"
        sheet_title = (request.form.get("sheet_title") or "").strip() or default_sheet_title()

        try:
            row_count = int(request.form.get("row_count", "10"))
        except ValueError:
            flash("«Число строк» должно быть целым числом.", "error")
            return redirect(url_for("index"))

        if d_from > d_to:
            flash("Дата «с» не может быть позже даты «по».", "error")
            return redirect(url_for("index"))

        params = ReportParams(
            date_from=d_from,
            date_to=d_to,
            department=department,
            row_count=row_count,
        )

        try:
            client = GoogleSheetsTableClient(sid)
            n = publish_report(client, sheet_title, params)
        except Exception as exc:  # noqa: BLE001 — показываем пользователю кратко, в лог полный трейс
            app.logger.error("Ошибка публикации отчёта: %s\n%s", exc, traceback.format_exc())
            flash(f"Ошибка при записи в таблицу: {exc}", "error")
            return redirect(url_for("index"))

        flash(
            f"Отчёт записан на лист «{sheet_title}»: сгенерировано строк данных: {n}.",
            "success",
        )
        return redirect(url_for("index"))

    return app


app = create_app()
