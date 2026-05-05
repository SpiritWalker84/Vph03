"""Flask UI: вызовы к FastAPI мини-CRM."""

from __future__ import annotations

import os
import traceback
from datetime import datetime
from typing import Any, Callable

import httpx
from flask import Flask, flash, redirect, render_template, request, url_for
from markupsafe import Markup

from web_crm.api_client import ApiError, CrmApiClient
from web_crm import labels as ru_labels
from web_crm.google_settings import (
    effective_google_settings,
    ensure_files_readable,
    load_settings as load_google_ui_settings,
    save_settings as save_google_ui_settings,
    validation_errors as google_ui_validation_errors,
)
from web_crm.report_publish import (
    publish_clients_report,
    publish_deals_report,
    publish_tasks_report,
)


def _opt_int(name: str) -> int | None:
    raw = (request.form.get(name) or "").strip()
    return int(raw) if raw else None


def _str(name: str, *, optional_blank_to_none: bool = False) -> str | None:
    raw = request.form.get(name)
    if raw is None:
        return None
    s = raw.strip()
    if optional_blank_to_none and not s:
        return None
    return s


def create_app() -> Flask:
    try:
        from pathlib import Path

        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass

    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    static_dir = os.path.join(pkg_dir, "static")
    app = Flask(
        __name__,
        template_folder=os.path.join(pkg_dir, "templates"),
        static_folder=static_dir if os.path.isdir(static_dir) else None,
    )
    app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "dev-crm-change-me")

    app.add_template_global(ru_labels.ru_deal_status, "ru_deal_status")
    app.add_template_global(ru_labels.ru_client_status, "ru_client_status")

    @app.context_processor
    def _inject_globals() -> dict[str, Any]:
        return {"current_year": datetime.now().year}

    def api() -> CrmApiClient:
        return CrmApiClient()

    def run_api(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> tuple[bool, Any]:
        try:
            return True, fn(*args, **kwargs)
        except ApiError as exc:
            flash(f"Ошибка API ({exc.status_code or '?'}): {exc.message}", "error")
            return False, None
        except httpx.ConnectError:
            flash(
                "Не удалось подключиться к API. Запущен ли сервис FastAPI "
                "и верен ли CRM_API_BASE_URL?",
                "error",
            )
            return False, None
        except Exception:
            flash(traceback.format_exc(), "error")
            return False, None

    @app.route("/")
    def index():
        dash: dict[str, Any] = {
            "clients": None,
            "deals": None,
            "tasks": None,
            "tasks_open": None,
            "capped": False,
            "api_error": False,
        }
        try:
            c = api()
            clients = c.list_clients(limit=500, include_archived=True)
            deals = c.list_deals(limit=500)
            tasks = c.list_tasks(limit=500)
            dash["clients"] = len(clients)
            dash["deals"] = len(deals)
            dash["tasks"] = len(tasks)
            dash["tasks_open"] = sum(1 for t in tasks if not t.get("done"))
            dash["capped"] = (
                len(clients) >= 500 or len(deals) >= 500 or len(tasks) >= 500
            )
        except (ApiError, httpx.RequestError):
            dash["api_error"] = True
        return render_template("index.html", dash=dash)

    # --- Клиенты ---
    @app.route("/clients")
    def clients_list():
        q = (request.args.get("q") or "").strip() or None
        include_archived = request.args.get("include_archived") == "1"
        params: dict[str, Any] = {"limit": 500}
        if q:
            params["q"] = q
        if include_archived:
            params["include_archived"] = True
        ok, rows = run_api(api().list_clients, **params)
        if not ok or rows is None:
            rows = []
        return render_template(
            "clients_list.html",
            clients=rows,
            q=q or "",
            include_archived=include_archived,
        )

    @app.route("/clients/new", methods=["GET", "POST"])
    def clients_new():
        if request.method == "POST":
            payload = {
                "name": (_str("name") or "").strip(),
                "email": _str("email", optional_blank_to_none=True),
                "phone": _str("phone", optional_blank_to_none=True),
                "company": _str("company", optional_blank_to_none=True),
                "status": request.form.get("status") or "active",
                "notes": _str("notes", optional_blank_to_none=True),
            }
            if not payload["name"]:
                flash("Имя клиента обязательно.", "error")
                return render_template("client_form.html", client=None, mode="create")
            ok, created = run_api(api().create_client, payload)
            if ok and created:
                flash("Клиент создан.", "success")
                return redirect(url_for("clients_list"))
            return render_template("client_form.html", client=None, mode="create")
        return render_template("client_form.html", client=None, mode="create")

    @app.route("/clients/<int:cid>/edit", methods=["GET", "POST"])
    def clients_edit(cid: int):
        if request.method == "POST":
            payload: dict[str, Any] = {}
            if _str("name"):
                payload["name"] = _str("name")
            if request.form.get("email") is not None:
                payload["email"] = _str("email", optional_blank_to_none=True)
            if request.form.get("phone") is not None:
                payload["phone"] = _str("phone", optional_blank_to_none=True)
            if request.form.get("company") is not None:
                payload["company"] = _str("company", optional_blank_to_none=True)
            if request.form.get("status"):
                payload["status"] = request.form.get("status")
            if request.form.get("notes") is not None:
                payload["notes"] = _str("notes", optional_blank_to_none=True)
            if not payload:
                flash("Нечего сохранять — заполните поля.", "error")
                ok_g, client = run_api(api().get_client, cid)
                return render_template(
                    "client_form.html",
                    client=client if ok_g and client else {},
                    mode="edit",
                )
            ok, updated = run_api(api().update_client, cid, payload)
            if ok and updated:
                flash("Клиент сохранён.", "success")
                return redirect(url_for("clients_list"))
            ok_g, client = run_api(api().get_client, cid)
            return render_template(
                "client_form.html",
                client=client if ok_g else {},
                mode="edit",
            )
        ok, client = run_api(api().get_client, cid)
        if not ok or not client:
            return redirect(url_for("clients_list"))
        return render_template("client_form.html", client=client, mode="edit")

    @app.route("/clients/<int:cid>/archive", methods=["POST"])
    def clients_archive(cid: int):
        ok, _ = run_api(api().archive_client, cid)
        if ok:
            flash("Клиент архивирован.", "success")
        return redirect(url_for("clients_list"))

    # --- Сделки ---
    @app.route("/deals")
    def deals_list():
        params: dict[str, Any] = {"limit": 500}
        if (request.args.get("client_id") or "").strip():
            params["client_id"] = int(request.args["client_id"])
        if (request.args.get("status") or "").strip():
            params["status"] = request.args["status"].strip()
        if (request.args.get("q") or "").strip():
            params["q"] = request.args["q"].strip()
        ok, deals = run_api(api().list_deals, **params)
        if not ok or deals is None:
            deals = []
        ok_c, clients = run_api(api().list_clients, limit=500, include_archived=True)
        if not ok_c or clients is None:
            clients = []
        return render_template(
            "deals_list.html",
            deals=deals,
            clients=clients,
            filters=dict(request.args),
        )

    @app.route("/deals/new", methods=["GET", "POST"])
    def deals_new():
        ok_c, clients = run_api(api().list_clients, limit=500, include_archived=True)
        clients = clients if ok_c and clients else []
        if request.method == "POST":
            payload = {
                "client_id": _opt_int("client_id"),
                "title": (_str("title") or "").strip(),
                "amount": float((_str("amount") or "0").replace(",", ".") or 0),
                "currency": (_str("currency") or "RUB").strip() or "RUB",
                "status": request.form.get("status") or "new",
                "expected_close": _str("expected_close", optional_blank_to_none=True),
                "notes": _str("notes", optional_blank_to_none=True),
            }
            if not payload["title"]:
                flash("Название сделки обязательно.", "error")
                return render_template("deal_form.html", deal=None, clients=clients, mode="create")
            ok, created = run_api(api().create_deal, payload)
            if ok and created:
                flash("Сделка создана.", "success")
                return redirect(url_for("deals_list"))
            return render_template("deal_form.html", deal=None, clients=clients, mode="create")
        return render_template("deal_form.html", deal=None, clients=clients, mode="create")

    @app.route("/deals/<int:did>/edit", methods=["GET", "POST"])
    def deals_edit(did: int):
        ok_c, clients = run_api(api().list_clients, limit=500, include_archived=True)
        clients = clients if ok_c and clients else []
        if request.method == "POST":
            payload: dict[str, Any] = {}
            if request.form.get("client_id") is not None:
                payload["client_id"] = _opt_int("client_id")
            if _str("title"):
                payload["title"] = _str("title")
            if request.form.get("amount") is not None:
                payload["amount"] = float(
                    (_str("amount") or "0").replace(",", ".") or 0
                )
            if request.form.get("currency"):
                payload["currency"] = _str("currency")
            if request.form.get("status"):
                payload["status"] = request.form.get("status")
            if request.form.get("expected_close") is not None:
                payload["expected_close"] = _str("expected_close", optional_blank_to_none=True)
            if request.form.get("notes") is not None:
                payload["notes"] = _str("notes", optional_blank_to_none=True)
            if not payload:
                flash("Нечего сохранять.", "error")
                ok_d, deal = run_api(api().get_deal, did)
                return render_template(
                    "deal_form.html",
                    deal=deal if ok_d else {},
                    clients=clients,
                    mode="edit",
                )
            ok, updated = run_api(api().update_deal, did, payload)
            if ok and updated:
                flash("Сделка сохранена.", "success")
                return redirect(url_for("deals_list"))
            ok_d, deal = run_api(api().get_deal, did)
            return render_template(
                "deal_form.html",
                deal=deal if ok_d else {},
                clients=clients,
                mode="edit",
            )
        ok, deal = run_api(api().get_deal, did)
        if not ok or not deal:
            return redirect(url_for("deals_list"))
        return render_template("deal_form.html", deal=deal, clients=clients, mode="edit")

    @app.route("/deals/<int:did>/delete", methods=["POST"])
    def deals_delete(did: int):
        ok, _ = run_api(api().delete_deal, did)
        if ok:
            flash("Сделка удалена.", "success")
        return redirect(url_for("deals_list"))

    # --- Задачи ---
    @app.route("/tasks")
    def tasks_list():
        params: dict[str, Any] = {"limit": 500}
        if (request.args.get("client_id") or "").strip():
            params["client_id"] = int(request.args["client_id"])
        if (request.args.get("deal_id") or "").strip():
            params["deal_id"] = int(request.args["deal_id"])
        if request.args.get("done") == "1":
            params["done"] = True
        elif request.args.get("done") == "0":
            params["done"] = False
        ok, tasks = run_api(api().list_tasks, **params)
        if not ok or tasks is None:
            tasks = []
        ok_c, clients = run_api(api().list_clients, limit=500, include_archived=True)
        ok_d, deals = run_api(api().list_deals, limit=500)
        clients = clients if ok_c and clients else []
        deals = deals if ok_d and deals else []
        return render_template(
            "tasks_list.html",
            tasks=tasks,
            clients=clients,
            deals=deals,
            filters=dict(request.args),
        )

    @app.route("/tasks/new", methods=["GET", "POST"])
    def tasks_new():
        ok_c, clients = run_api(api().list_clients, limit=500, include_archived=True)
        ok_d, deals = run_api(api().list_deals, limit=500)
        clients = clients if ok_c and clients else []
        deals = deals if ok_d and deals else []
        if request.method == "POST":
            payload = {
                "client_id": _opt_int("client_id"),
                "deal_id": _opt_int("deal_id"),
                "title": (_str("title") or "").strip(),
                "description": _str("description", optional_blank_to_none=True),
                "due_date": _str("due_date", optional_blank_to_none=True),
                "done": request.form.get("done") == "1",
            }
            if not payload["title"]:
                flash("Заголовок задачи обязателен.", "error")
                return render_template(
                    "task_form.html",
                    task=None,
                    clients=clients,
                    deals=deals,
                    mode="create",
                )
            ok, created = run_api(api().create_task, payload)
            if ok and created:
                flash("Задача создана.", "success")
                return redirect(url_for("tasks_list"))
            return render_template(
                "task_form.html",
                task=None,
                clients=clients,
                deals=deals,
                mode="create",
            )
        return render_template(
            "task_form.html",
            task=None,
            clients=clients,
            deals=deals,
            mode="create",
        )

    @app.route("/tasks/<int:tid>/edit", methods=["GET", "POST"])
    def tasks_edit(tid: int):
        ok_c, clients = run_api(api().list_clients, limit=500, include_archived=True)
        ok_d, deals = run_api(api().list_deals, limit=500)
        clients = clients if ok_c and clients else []
        deals = deals if ok_d and deals else []
        if request.method == "POST":
            payload: dict[str, Any] = {}
            if request.form.get("client_id") is not None:
                payload["client_id"] = _opt_int("client_id")
            if request.form.get("deal_id") is not None:
                payload["deal_id"] = _opt_int("deal_id")
            if _str("title"):
                payload["title"] = _str("title")
            if request.form.get("description") is not None:
                payload["description"] = _str("description", optional_blank_to_none=True)
            if request.form.get("due_date") is not None:
                payload["due_date"] = _str("due_date", optional_blank_to_none=True)
            payload["done"] = request.form.get("done") == "1"
            ok, updated = run_api(api().update_task, tid, payload)
            if ok and updated:
                flash("Задача сохранена.", "success")
                return redirect(url_for("tasks_list"))
            ok_t, task = run_api(api().get_task, tid)
            return render_template(
                "task_form.html",
                task=task if ok_t else {},
                clients=clients,
                deals=deals,
                mode="edit",
            )
        ok, task = run_api(api().get_task, tid)
        if not ok or not task:
            return redirect(url_for("tasks_list"))
        return render_template(
            "task_form.html",
            task=task,
            clients=clients,
            deals=deals,
            mode="edit",
        )

    @app.route("/tasks/<int:tid>/delete", methods=["POST"])
    def tasks_delete(tid: int):
        ok, _ = run_api(api().delete_task, tid)
        if ok:
            flash("Задача удалена.", "success")
        return redirect(url_for("tasks_list"))

    @app.route("/settings/google", methods=["GET", "POST"])
    def google_settings():
        if request.method == "POST":
            save_google_ui_settings(dict(request.form))
            flash("Настройки Google сохранены в data/crm_google_settings.json.", "success")
            return redirect(url_for("google_settings"))
        return render_template("google_settings.html", settings=load_google_ui_settings())

    def _google_report_prep():
        s = load_google_ui_settings()
        errs = google_ui_validation_errors(s)
        for err in errs:
            flash(err, "error")
        if errs:
            return None
        try:
            ensure_files_readable(s)
        except (FileNotFoundError, ValueError) as exc:
            flash(str(exc), "error")
            return None
        return effective_google_settings(s)

    @app.route("/reports/clients", methods=["POST"])
    def report_clients():
        s = _google_report_prep()
        if not s:
            return redirect(url_for("google_settings"))
        ok, rows = run_api(api().list_clients, limit=500, include_archived=True)
        if not ok:
            return redirect(url_for("clients_list"))
        try:
            url = publish_clients_report(s, rows or [])
            flash(
                Markup(
                    f'<strong>Отчёт по клиентам готов.</strong> '
                    f'<a class="alert-link" href="{url}" target="_blank" rel="noopener">Открыть таблицу</a>'
                ),
                "html",
            )
        except Exception as exc:  # noqa: BLE001 — показываем пользователю
            flash(
                f"Не удалось создать отчёт: {exc}. Проверьте OAuth (token.pickle или GOOGLE_OAUTH_REFRESH_TOKEN), "
                f"пути JSON и доступ сервисного аккаунта к таблице.",
                "error",
            )
        return redirect(url_for("clients_list"))

    @app.route("/reports/deals", methods=["POST"])
    def report_deals():
        s = _google_report_prep()
        if not s:
            return redirect(url_for("google_settings"))
        ok, rows = run_api(api().list_deals, limit=500)
        if not ok:
            return redirect(url_for("deals_list"))
        try:
            url = publish_deals_report(s, rows or [])
            flash(
                Markup(
                    f'<strong>Отчёт по сделкам готов.</strong> '
                    f'<a class="alert-link" href="{url}" target="_blank" rel="noopener">Открыть таблицу</a>'
                ),
                "html",
            )
        except Exception as exc:  # noqa: BLE001
            flash(
                f"Не удалось создать отчёт: {exc}. Проверьте OAuth (token.pickle или GOOGLE_OAUTH_REFRESH_TOKEN), "
                f"пути JSON и доступ сервисного аккаунта к таблице.",
                "error",
            )
        return redirect(url_for("deals_list"))

    @app.route("/reports/tasks", methods=["POST"])
    def report_tasks():
        s = _google_report_prep()
        if not s:
            return redirect(url_for("google_settings"))
        ok, rows = run_api(api().list_tasks, limit=500)
        if not ok:
            return redirect(url_for("tasks_list"))
        try:
            url = publish_tasks_report(s, rows or [])
            flash(
                Markup(
                    f'<strong>Отчёт по задачам готов.</strong> '
                    f'<a class="alert-link" href="{url}" target="_blank" rel="noopener">Открыть таблицу</a>'
                ),
                "html",
            )
        except Exception as exc:  # noqa: BLE001
            flash(
                f"Не удалось создать отчёт: {exc}. Проверьте OAuth (token.pickle или GOOGLE_OAUTH_REFRESH_TOKEN), "
                f"пути JSON и доступ сервисного аккаунта к таблице.",
                "error",
            )
        return redirect(url_for("tasks_list"))

    return app


app = create_app()
