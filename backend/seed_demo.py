"""Заполнение SQLite тестовыми случайными, но правдоподобными данными (CLI).

Запуск из корня репозитория::

    python3 -m backend.seed_demo

В Docker (сервис api)::

    docker compose exec api python -m backend.seed_demo

База должна существовать или будет создана через ``init_db()``. По умолчанию данные **добавляются**
к уже имеющимся записям. Флаг ``--fresh`` сначала очищает таблицы CRM (клиенты, сделки, задачи).
"""

from __future__ import annotations

import argparse
import random
import sqlite3
import string
import sys
from datetime import date, timedelta
from typing import Sequence

from backend.crud import CrmRepository
from backend.database import ensure_database_writable, get_connection, init_db
from backend.settings import get_database_path
from backend.schemas import ClientCreate, DealCreate, TaskCreate

# Полные имена (род имени и фамилии согласован — без «Дмитрий Петрова»).
CLIENT_DISPLAY_NAMES: tuple[str, ...] = (
    "Александр Иванов",
    "Мария Петрова",
    "Дмитрий Соколов",
    "Елена Кузнецова",
    "Игорь Новиков",
    "Ольга Морозова",
    "Сергей Волков",
    "Анна Лебедева",
    "Павел Семёнов",
    "Наталья Егорова",
    "Андрей Орлов",
    "Татьяна Романова",
    "Михаил Фёдоров",
    "Екатерина Николаева",
    "Николай Васильев",
    "Ирина Алексеева",
    "Владимир Михайлов",
    "Светлана Григорьева",
    "Алексей Захаров",
    "Юлия Павлова",
    "Максим Степанов",
    "Оксана Никитина",
    "Роман Белов",
    "Людмила Комарова",
)

COMPANY_PREFIXES = ("ООО", "АО", "ИП", "ООО «", "АО «")
COMPANY_CORES = (
    "ТехноПром",
    "СеверЛогистик",
    "МедиаГрупп",
    "СтройИнвест",
    "АльфаСофт",
    "ДельтаТрейд",
    "ОмегаПласт",
    "ВегаФуд",
    "Кронос IT",
    "НордСервис",
    "Ромашка",
    "ГранитМонтаж",
)

DEAL_TEMPLATES = (
    "Лицензии {product} на {n} мест",
    "Поставка {product} ({n} ед.)",
    "Сопровождение {product}, {n} мес.",
    "Внедрение {product}",
    "Аренда {product}, квартал",
    "Обучение персонала: {product}",
    "Интеграция с ERP: {product}",
)

PRODUCTS = (
    "1С:Бухгалтерия",
    "Microsoft 365",
    "CRM Bitrix24",
    "контроллеры доступа",
    "серверное оборудование",
    "СКУД и видеонаблюдение",
    "облачное хранилище",
    "антивирус корп.",
)

CLIENT_NOTES = (
    None,
    None,
    "Предпочитает связь по email.",
    "Запросить акт сверки до 15 числа.",
    "Работает по безналу, НДС 20%.",
    "Контактное лицо — бухгалтерия.",
    "Переносили срок поставки по согласованию.",
)

DEAL_NOTES = (
    None,
    None,
    "Нужен счёт на юрлицо.",
    "Ждём подписание допника.",
    "Конкурент предложил ниже на 8%.",
)

TASK_TITLES = (
    "Перезвонить по договору",
    "Отправить КП",
    "Согласовать сроки поставки",
    "Подготовить счёт",
    "Напомнить об оплате",
    "Запросить реквизиты",
    "Согласовать демо",
    "Передать в отдел логистики",
    "Уточнить состав лицензий",
    "Отправить акт выполненных работ",
)

TASK_DESCRIPTIONS = (
    None,
    None,
    "До конца недели.",
    "Клиент на связи до 14:00.",
    "Приложить типовой шаблон из базы знаний.",
)

DEAL_STATUSES: Sequence[str] = ("new", "negotiation", "won", "lost", "cancelled")
DEAL_STATUS_WEIGHTS = (0.22, 0.28, 0.28, 0.14, 0.08)

CURRENCIES = ("RUB", "RUB", "RUB", "RUB", "USD", "EUR")


def _pick_company(rng: random.Random) -> str:
    prefix = rng.choice(COMPANY_PREFIXES)
    core = rng.choice(COMPANY_CORES)
    if prefix.endswith("«"):
        return f"{prefix}{core}»"
    if prefix == "ИП":
        return f"ИП {_person_name(rng)}"
    return f"{prefix} {core}"


def _person_name(rng: random.Random) -> str:
    return rng.choice(CLIENT_DISPLAY_NAMES)


def _email_local(rng: random.Random, name: str) -> str:
    ascii_parts = []
    for word in name.lower().replace("ё", "е").split():
        translit = {
            "а": "a",
            "б": "b",
            "в": "v",
            "г": "g",
            "д": "d",
            "е": "e",
            "ж": "zh",
            "з": "z",
            "и": "i",
            "й": "y",
            "к": "k",
            "л": "l",
            "м": "m",
            "н": "n",
            "о": "o",
            "п": "p",
            "р": "r",
            "с": "s",
            "т": "t",
            "у": "u",
            "ф": "f",
            "х": "h",
            "ц": "ts",
            "ч": "ch",
            "ш": "sh",
            "щ": "sch",
            "ы": "y",
            "э": "e",
            "ю": "yu",
            "я": "ya",
        }
        buf = []
        for ch in word:
            buf.append(translit.get(ch, ch if ch in string.ascii_lowercase else ""))
        ascii_parts.append("".join(buf) or "user")
    base = ".".join(ascii_parts)[:40]
    suffix = rng.randint(1, 99) if rng.random() < 0.35 else ""
    return f"{base}{suffix}"


def _phone(rng: random.Random) -> str:
    return f"+7 ({rng.randint(900, 999)}) {rng.randint(100, 999):03d}-{rng.randint(10, 99):02d}-{rng.randint(10, 99):02d}"


def _deal_title(rng: random.Random) -> str:
    tpl = rng.choice(DEAL_TEMPLATES)
    return tpl.format(product=rng.choice(PRODUCTS), n=rng.randint(2, 48))


def _amount(rng: random.Random, currency: str) -> float:
    if currency == "RUB":
        base = rng.uniform(35_000, 4_200_000)
        return round(base, -2 if base > 100_000 else -1)
    if currency == "USD":
        return round(rng.uniform(800, 85_000), 0)
    return round(rng.uniform(700, 72_000), 0)


def _iso_date(rng: random.Random, start: date, end: date) -> str:
    delta = (end - start).days
    d = start + timedelta(days=rng.randint(0, max(delta, 1)))
    return d.isoformat()


def _iso_datetime(rng: random.Random, start: date, end: date) -> str:
    d = start + timedelta(days=rng.randint(0, max((end - start).days, 1)))
    h, m = rng.randint(9, 18), rng.choice((0, 15, 30, 45))
    return f"{d.isoformat()}T{h:02d}:{m:02d}:00"


def _weighted_choice(rng: random.Random, items: Sequence[str], weights: Sequence[float]) -> str:
    return rng.choices(items, weights=weights, k=1)[0]


def _clear_crm_tables(conn: sqlite3.Connection) -> None:
    """Удаляет все строки CRM и сбрасывает AUTOINCREMENT (если есть sqlite_sequence)."""
    try:
        conn.execute("DELETE FROM tasks")
        conn.execute("DELETE FROM deals")
        conn.execute("DELETE FROM clients")
    except sqlite3.OperationalError as exc:
        if "readonly" in str(exc).lower():
            path = get_database_path()
            raise PermissionError(
                f"SQLite не может писать в базу ({path}). "
                'Часто файл создан Docker от root — на хосте: sudo chown -R "$USER:$USER" data/'
            ) from exc
        raise
    try:
        conn.execute(
            "DELETE FROM sqlite_sequence WHERE name IN ('tasks', 'deals', 'clients')"
        )
    except sqlite3.OperationalError:
        pass


def seed_demo(
    *,
    num_clients: int,
    max_deals_per_client: int,
    orphan_deals: int,
    num_tasks: int,
    seed_value: int | None,
    clear_existing: bool = False,
) -> dict[str, int]:
    rng = random.Random(seed_value)
    ensure_database_writable()
    init_db()
    conn = get_connection()
    deals_added = 0
    try:
        if clear_existing:
            _clear_crm_tables(conn)
        repo = CrmRepository(conn)
        client_ids: list[int] = []
        today = date.today()

        for _ in range(num_clients):
            name = _person_name(rng)
            status = "archived" if rng.random() < 0.12 else "active"
            row = repo.create_client(
                ClientCreate(
                    name=name,
                    email=f"{_email_local(rng, name)}@{rng.choice(('mail.ru', 'yandex.ru', 'company.ru', 'gmail.com'))}",
                    phone=_phone(rng),
                    company=_pick_company(rng),
                    status=status,  # type: ignore[arg-type]
                    notes=rng.choice(CLIENT_NOTES),
                )
            )
            client_ids.append(int(row["id"]))

        deals_with_client: list[tuple[int, int]] = []
        for cid in client_ids:
            n_deals = rng.randint(0, max_deals_per_client)
            for _ in range(n_deals):
                currency = rng.choice(CURRENCIES)
                st = _weighted_choice(rng, DEAL_STATUSES, DEAL_STATUS_WEIGHTS)
                close_start = today - timedelta(days=40)
                close_end = today + timedelta(days=150)
                expected = (
                    _iso_date(rng, close_start, close_end)
                    if rng.random() > 0.08
                    else None
                )
                drow = repo.create_deal(
                    DealCreate(
                        client_id=cid,
                        title=_deal_title(rng),
                        amount=_amount(rng, currency),
                        currency=currency,
                        status=st,  # type: ignore[arg-type]
                        expected_close=expected,
                        notes=rng.choice(DEAL_NOTES),
                    )
                )
                deals_with_client.append((int(drow["id"]), cid))
                deals_added += 1

        for _ in range(orphan_deals):
            currency = rng.choice(CURRENCIES)
            repo.create_deal(
                DealCreate(
                    client_id=None,
                    title=_deal_title(rng),
                    amount=_amount(rng, currency),
                    currency=currency,
                    status=_weighted_choice(rng, DEAL_STATUSES, DEAL_STATUS_WEIGHTS),  # type: ignore[arg-type]
                    expected_close=_iso_date(rng, today, today + timedelta(days=90))
                    if rng.random() > 0.2
                    else None,
                    notes=rng.choice(DEAL_NOTES),
                )
            )
            deals_added += 1

        for _ in range(num_tasks):
            mode = rng.random()
            client_id: int | None = None
            deal_id: int | None = None

            if mode < 0.55 and client_ids:
                client_id = rng.choice(client_ids)
                client_deals = [(did, c) for did, c in deals_with_client if c == client_id]
                if client_deals and rng.random() < 0.45:
                    deal_id = rng.choice(client_deals)[0]
            elif mode < 0.82 and deals_with_client:
                deal_id, client_id = rng.choice(deals_with_client)
            elif client_ids:
                client_id = rng.choice(client_ids)

            due = (
                _iso_datetime(rng, today - timedelta(days=14), today + timedelta(days=45))
                if rng.random() > 0.12
                else None
            )
            repo.create_task(
                TaskCreate(
                    client_id=client_id,
                    deal_id=deal_id,
                    title=rng.choice(TASK_TITLES),
                    description=rng.choice(TASK_DESCRIPTIONS),
                    due_date=due,
                    done=rng.random() < 0.22 if due else rng.random() < 0.15,
                )
            )

        conn.commit()

        return {
            "clients": num_clients,
            "deals": deals_added,
            "tasks": num_tasks,
        }
    except sqlite3.OperationalError as exc:
        conn.rollback()
        if "readonly" in str(exc).lower():
            path = get_database_path()
            raise PermissionError(
                f"SQLite не может писать в базу ({path}). "
                'Часто файл создан Docker от root — на хосте: sudo chown -R "$USER:$USER" data/'
            ) from exc
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clients", type=int, default=22, help="Сколько клиентов добавить")
    p.add_argument(
        "--max-deals-per-client",
        type=int,
        default=4,
        help="Максимум сделок на одного клиента (от 0 до этого числа включительно)",
    )
    p.add_argument(
        "--orphan-deals",
        type=int,
        default=5,
        help="Сделок без привязки к клиенту",
    )
    p.add_argument("--tasks", type=int, default=45, help="Сколько задач добавить")
    p.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Seed RNG для воспроизводимости",
    )
    p.add_argument(
        "--fresh",
        action="store_true",
        help="Сначала удалить всех клиентов, сделки и задачи, затем засеять заново",
    )
    args = p.parse_args()

    if args.fresh:
        print("Режим --fresh: перед засевом будут очищены таблицы клиентов, сделок и задач.")

    try:
        stats = seed_demo(
            num_clients=args.clients,
            max_deals_per_client=max(0, args.max_deals_per_client),
            orphan_deals=max(0, args.orphan_deals),
            num_tasks=max(0, args.tasks),
            seed_value=args.seed,
            clear_existing=args.fresh,
        )
    except PermissionError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
    print(
        "Добавлено:",
        f"клиентов {stats['clients']},",
        f"сделок {stats['deals']},",
        f"задач {stats['tasks']}.",
    )


if __name__ == "__main__":
    main()
