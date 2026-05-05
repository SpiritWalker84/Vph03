"""
Клиент Google Drive API v3 по логике кейс-урока (мини-CRM).

**Сервисный аккаунт — ``GoogleDriveClient``**
    Ключ JSON через ``GOOGLE_APPLICATION_CREDENTIALS`` (как модуль ``google_sheets_crud`` в этом пакете).
    Папку мини-CRM на Drive расшарьте на ``client_email`` робота с правами «Редактор» —
    тогда робот видит файлы, может подключаться к таблицам и удалять/читать метаданные.
    Новые документы и таблицы «от имени пользователя» создаёт класс ``GoogleDrive`` (OAuth), не сервисный аккаунт.

**Личный аккаунт пользователя — ``GoogleDrive`` (OAuth 2.0 Desktop)**
    JSON клиента из консоли (в уроке часто ``credentials.json``). После первого входа в браузере
    токен хранится в ``token.pickle`` (путь задаётся окружением или аргументом).
    Здесь же — ``create_google_document`` / ``create_google_spreadsheet`` от имени пользователя.

**Сервер без браузера**
    Один раз выполните OAuth на машине с браузером (локально), затем передайте на сервер
    секрет ``GOOGLE_OAUTH_REFRESH_TOKEN`` и доступ к JSON клиента (для ``client_id`` /
    ``client_secret``). На сервере браузер не нужен: выполняется только обновление токена по HTTPS.
    Утилита: ``python -m google_integration.google_drive_crud oauth-export-refresh-token`` — вывести refresh-токен
    из существующего ``token.pickle`` (не логировать и не коммитить).
"""

from __future__ import annotations

import glob
import json
import os
import pickle
from typing import Any, Dict, List, Optional, Sequence

from google.auth.transport.requests import Request
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

_SCOPES_SA: tuple[str, ...] = ("https://www.googleapis.com/auth/drive",)
_SCOPES_OAUTH_USER: tuple[str, ...] = ("https://www.googleapis.com/auth/drive",)

_MIME_GOOGLE_DOC = "application/vnd.google-apps.document"
_MIME_GOOGLE_SHEET = "application/vnd.google-apps.spreadsheet"


def _resolve_credentials_path(explicit: Optional[str]) -> str:
    """Путь к JSON ключу сервисного аккаунта: аргумент или GOOGLE_APPLICATION_CREDENTIALS."""
    path = explicit or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not path:
        msg = (
            "Укажите путь к JSON ключу сервисного аккаунта: аргумент credentials_path "
            "или переменную окружения GOOGLE_APPLICATION_CREDENTIALS."
        )
        raise ValueError(msg)
    if not os.path.isfile(path):
        msg = f"Файл учётных данных не найден: {path}"
        raise FileNotFoundError(msg)
    return path


def _oauth_client_secret_fallback_files() -> List[str]:
    """Файлы для автопоиска: cwd, родитель каталога src (корень репозитория)."""
    cwd = os.path.abspath(os.getcwd())
    src_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.abspath(os.path.join(src_dir, ".."))
    bases = [cwd, repo_root]
    out: List[str] = []
    for base in bases:
        cred = os.path.join(base, "credentials.json")
        if os.path.isfile(cred):
            out.append(os.path.abspath(cred))
        out.extend(sorted(glob.glob(os.path.join(base, "client_secret*.json"))))
    # Уникальные пути, порядок сохраняем
    seen: set[str] = set()
    uniq: List[str] = []
    for p in out:
        ap = os.path.abspath(p)
        if ap not in seen:
            seen.add(ap)
            uniq.append(ap)
    return uniq


def _resolve_oauth_client_secret_path(explicit: Optional[str]) -> str:
    """
    Путь к JSON OAuth-клиента (Desktop): позиционный аргумент ``GoogleDrive('…')``,
    переменная ``GOOGLE_OAUTH_CLIENT_SECRET_JSON``, затем автопоиск
    ``credentials.json`` / единственный ``client_secret*.json`` в cwd и в корне репозитория.
    """
    path = (explicit or "").strip() or os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET_JSON", "").strip()
    if not path:
        fallbacks = _oauth_client_secret_fallback_files()
        creds_json = [p for p in fallbacks if os.path.basename(p) == "credentials.json"]
        if len(creds_json) == 1:
            return creds_json[0]
        secrets_only = [p for p in fallbacks if os.path.basename(p).startswith("client_secret")]
        if len(secrets_only) == 1:
            return secrets_only[0]
        if len(secrets_only) > 1:
            msg = (
                "Несколько файлов client_secret*.json; укажите один явно через "
                "GOOGLE_OAUTH_CLIENT_SECRET_JSON или GoogleDrive('/path/to/client_secret….json'). "
                f"Найдено: {secrets_only!r}"
            )
            raise ValueError(msg)
        msg = (
            "Укажите путь к JSON OAuth-клиента (Desktop): переменная "
            "GOOGLE_OAUTH_CLIENT_SECRET_JSON, или положите в корень проекта credentials.json "
            "или один файл client_secret*.json, или вызовите GoogleDrive('/path/to/file.json')."
        )
        raise ValueError(msg)
    resolved = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(resolved):
        msg = f"Файл client secrets не найден: {resolved}"
        raise FileNotFoundError(msg)
    return resolved


def _resolve_oauth_token_path(explicit: Optional[str]) -> str:
    """Путь к pickle с токеном пользователя."""
    path = explicit or os.environ.get("GOOGLE_OAUTH_TOKEN_PICKLE") or "token.pickle"
    return os.path.abspath(os.path.expanduser(path.strip()))


def _resolve_refresh_token(explicit: Optional[str]) -> Optional[str]:
    """Refresh-токен для безбраузерного режима (секрет на сервере)."""
    rt = (explicit if explicit is not None else os.environ.get("GOOGLE_OAUTH_REFRESH_TOKEN", "")).strip()
    return rt or None


def _installed_client_id_secret(client_secrets_path: str) -> tuple[str, str]:
    """Читает client_id и client_secret из JSON Desktop (installed) или Web (web)."""
    with open(client_secrets_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    block = data.get("installed") or data.get("web")
    if not isinstance(block, dict):
        msg = "В JSON OAuth-клиента ожидается объект 'installed' (Desktop) или 'web'."
        raise ValueError(msg)
    cid = block.get("client_id")
    csec = block.get("client_secret")
    if not cid or not csec:
        raise ValueError("В JSON клиента нет client_id или client_secret.")
    return str(cid), str(csec)


def _credentials_from_refresh_token(
    client_secrets_path: str,
    refresh_token: str,
    scopes: Sequence[str],
) -> Credentials:
    """Учётные данные без браузера: только refresh + client id/secret из того же JSON что и при Desktop OAuth."""
    client_id, client_secret = _installed_client_id_secret(client_secrets_path)
    creds = Credentials(
        token=None,
        refresh_token=refresh_token.strip(),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=list(scopes),
    )
    creds.refresh(Request())
    return creds


def _save_oauth_token(creds: Credentials, token_path: str) -> None:
    parent = os.path.dirname(token_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(token_path, "wb") as fh:
        pickle.dump(creds, fh)


def _credentials_from_installed_flow(
    client_secrets_path: str,
    token_path: str,
    scopes: Sequence[str],
) -> Credentials:
    """Загружает сохранённый токен или запускает локальный OAuth-поток в браузере."""
    creds: Optional[Credentials] = None
    if os.path.isfile(token_path):
        with open(token_path, "rb") as fh:
            creds = pickle.load(fh)

    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        _save_oauth_token(creds, token_path)
        return creds

    flow = InstalledAppFlow.from_client_secrets_file(client_secrets_path, scopes=list(scopes))
    creds = flow.run_local_server(port=0)
    _save_oauth_token(creds, token_path)
    return creds


def _drive_list_files(
    service: Any,
    *,
    folder_id: Optional[str],
    page_size: int,
) -> List[Dict[str, Any]]:
    """Низкоуровневый список файлов Drive с фильтром по родительской папке."""
    q = "trashed=false"
    if folder_id and folder_id.strip():
        q = f"'{folder_id.strip()}' in parents and trashed=false"
    collected: List[Dict[str, Any]] = []
    page_token: Optional[str] = None
    while True:
        kwargs: Dict[str, Any] = {
            "pageSize": min(max(page_size, 1), 1000),
            "fields": "nextPageToken, files(id, name, mimeType, parents)",
            "q": q,
        }
        if page_token:
            kwargs["pageToken"] = page_token
        resp = service.files().list(**kwargs).execute()
        collected.extend(resp.get("files") or [])
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return collected


def _drive_create_workspace_file(
    service: Any,
    *,
    name: str,
    mime_type: str,
    parent_folder_id: Optional[str],
) -> Dict[str, Any]:
    """Создаёт пустой файл Google Workspace (документ или таблица) через Drive API."""
    title = name.strip()
    if not title:
        raise ValueError("Имя файла не может быть пустым.")
    body: Dict[str, Any] = {"name": title, "mimeType": mime_type}
    if parent_folder_id and parent_folder_id.strip():
        body["parents"] = [parent_folder_id.strip()]
    return (
        service.files()
        .create(body=body, fields="id,name,mimeType,parents")
        .execute()
    )


class GoogleDriveClient:
    """
    Drive через сервисный аккаунт: список файлов в расшаренной папке, чтение метаданных, удаление.

    Для сценария урока папку мини-CRM нужно расшарить на ``client_email`` из JSON ключа робота.
    Создание новых Google-документов и таблиц «от человека» выполняет класс ``GoogleDrive``.
    """

    def __init__(
        self,
        *,
        credentials_path: Optional[str] = None,
        scopes: Sequence[str] = _SCOPES_SA,
    ) -> None:
        cred_path = _resolve_credentials_path(credentials_path)
        credentials = service_account.Credentials.from_service_account_file(
            cred_path,
            scopes=list(scopes),
        )
        self._service = build("drive", "v3", credentials=credentials, cache_discovery=False)

    def list_files(self, *, folder_id: Optional[str] = None, page_size: int = 100) -> List[Dict[str, Any]]:
        """Список файлов; если задан ``folder_id``, только прямые дочерние в этой папке (урок)."""
        try:
            return _drive_list_files(self._service, folder_id=folder_id, page_size=page_size)
        except HttpError as exc:
            raise RuntimeError(f"Не удалось получить список файлов: {exc}") from exc

    def get_metadata(self, file_id: str, *, fields: str = "id,name,mimeType,parents,size") -> Dict[str, Any]:
        """Читает метаданные файла по идентификатору."""
        fid = file_id.strip()
        if not fid:
            raise ValueError("file_id не может быть пустым.")
        try:
            return self._service.files().get(fileId=fid, fields=fields).execute()
        except HttpError as exc:
            raise RuntimeError(f"Не удалось прочитать файл {fid!r}: {exc}") from exc

    def delete_file(self, file_id: str) -> None:
        """Безвозвратно удаляет файл с Drive."""
        fid = file_id.strip()
        if not fid:
            raise ValueError("file_id не может быть пустым.")
        try:
            self._service.files().delete(fileId=fid).execute()
        except HttpError as exc:
            raise RuntimeError(f"Не удалось удалить файл {fid!r}: {exc}") from exc


class GoogleDrive:
    """
    OAuth 2.0 Desktop по уроку: создание документов и таблиц от имени пользователя.

    Пример::

        drive = GoogleDrive("credentials.json")
        sheet = drive.create_google_spreadsheet(
            name="Моя таблица",
            parent_folder_id="FOLDER_ID",
        )

    На сервере без браузера задайте ``refresh_token=...`` или переменную окружения
    ``GOOGLE_OAUTH_REFRESH_TOKEN`` (и тот же JSON клиента для client_id/client_secret).
    """

    def __init__(
        self,
        client_secrets_path: Optional[str] = None,
        *,
        token_path: Optional[str] = None,
        refresh_token: Optional[str] = None,
        scopes: Sequence[str] = _SCOPES_OAUTH_USER,
    ) -> None:
        secrets = _resolve_oauth_client_secret_path(client_secrets_path)
        rt = _resolve_refresh_token(refresh_token)
        if rt:
            credentials = _credentials_from_refresh_token(secrets, rt, scopes)
            self._service = build("drive", "v3", credentials=credentials, cache_discovery=False)
            self._token_path: Optional[str] = None
            return

        tok = _resolve_oauth_token_path(token_path)
        credentials = _credentials_from_installed_flow(secrets, tok, scopes)
        self._service = build("drive", "v3", credentials=credentials, cache_discovery=False)
        self._token_path = tok

    @property
    def token_path(self) -> Optional[str]:
        """Путь к pickle с токеном; ``None``, если используется только refresh-токен (сервер)."""
        return self._token_path

    def list_files(self, *, folder_id: Optional[str] = None, page_size: int = 100) -> List[Dict[str, Any]]:
        """Список файлов в контексте прав пользователя (после OAuth)."""
        try:
            return _drive_list_files(self._service, folder_id=folder_id, page_size=page_size)
        except HttpError as exc:
            raise RuntimeError(f"Не удалось получить список файлов: {exc}") from exc

    def create_google_document(
        self,
        name: str,
        *,
        parent_folder_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Создаёт пустой Google Документ от имени пользователя."""
        try:
            return _drive_create_workspace_file(
                self._service,
                name=name,
                mime_type=_MIME_GOOGLE_DOC,
                parent_folder_id=parent_folder_id,
            )
        except HttpError as exc:
            raise RuntimeError(f"Не удалось создать документ {name.strip()!r}: {exc}") from exc

    def create_google_spreadsheet(
        self,
        name: str,
        *,
        parent_folder_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Создаёт пустую Google Таблицу от имени пользователя."""
        try:
            return _drive_create_workspace_file(
                self._service,
                name=name,
                mime_type=_MIME_GOOGLE_SHEET,
                parent_folder_id=parent_folder_id,
            )
        except HttpError as exc:
            raise RuntimeError(f"Не удалось создать таблицу {name.strip()!r}: {exc}") from exc

    def grant_writer_permission(self, file_id: str, email_address: str) -> None:
        """
        Добавляет на файл права «Редактор» для указанного email (пользователь или сервисный аккаунт).

        Нужно после ``create_google_spreadsheet``, если дальше файл открывает другой субъект
        (например Sheets API от имени сервисного аккаунта).
        """
        fid = file_id.strip()
        email = email_address.strip()
        if not fid:
            raise ValueError("file_id не может быть пустым.")
        if not email:
            raise ValueError("email_address не может быть пустым.")
        body: Dict[str, Any] = {"type": "user", "role": "writer", "emailAddress": email}
        try:
            self._service.permissions().create(
                fileId=fid,
                body=body,
                sendNotificationEmail=False,
                supportsAllDrives=True,
                fields="id",
            ).execute()
        except HttpError as exc:
            raw = (exc.content or b"").decode(errors="replace").lower()
            if exc.resp.status == 400 and (
                "duplicate" in raw or "already" in raw or "alreadyhasaccess" in raw.replace(" ", "")
            ):
                return
            raise RuntimeError(f"Не удалось выдать права на файл {fid!r} для {email!r}: {exc}") from exc

    def delete_file(self, file_id: str) -> None:
        """Безвозвратно удаляет файл с Drive."""
        fid = file_id.strip()
        if not fid:
            raise ValueError("file_id не может быть пустым.")
        try:
            self._service.files().delete(fileId=fid).execute()
        except HttpError as exc:
            raise RuntimeError(f"Не удалось удалить файл {fid!r}: {exc}") from exc


# Совместимость с прежним именем класса
GoogleDriveOAuthClient = GoogleDrive


def main_oauth_export_refresh_token() -> None:
    """
    После локального входа (есть token.pickle) выводит строку для секретов на сервере.
    Не перенаправляйте вывод в логи и не коммитьте.
    """
    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None  # type: ignore[assignment]
    if load_dotenv:
        load_dotenv()

    tok = _resolve_oauth_token_path(None)
    if not os.path.isfile(tok):
        raise SystemExit(
            f"Нет файла {tok}. Сначала выполните локально вход (Play / oauth-create-sheet)."
        )
    with open(tok, "rb") as fh:
        creds = pickle.load(fh)
    rt = getattr(creds, "refresh_token", None)
    if not rt:
        raise SystemExit("В сохранённых учётных данных нет refresh_token; выполните вход заново.")
    print("Задайте на сервере (vault / env), не светите в логах:")
    print(f"GOOGLE_OAUTH_REFRESH_TOKEN={rt}")


def main_oauth_create_sheet(argv: Optional[Sequence[str]] = None) -> None:
    """
    Проверка урока: создание пустой таблицы от имени пользователя (OAuth).

    Перед запуском задайте JSON клиента (путь, env или credentials.json в cwd).
    Папка и имя — из окружения или аргументов::

        python -m google_integration.google_drive_crud oauth-create-sheet [ИМЯ [FOLDER_ID]]

    Опционально: GOOGLE_DRIVE_FOLDER_ID, GOOGLE_DRIVE_OAUTH_TEST_SHEET_NAME.
    """
    import sys

    if argv is None:
        argv = sys.argv

    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None  # type: ignore[assignment]
    if load_dotenv:
        load_dotenv()

    extra = argv[2:] if len(argv) > 2 else []
    title_arg = extra[0].strip() if len(extra) > 0 and extra[0].strip() else None
    folder_arg = extra[1].strip() if len(extra) > 1 and extra[1].strip() else None

    folder_raw = (folder_arg or os.environ.get("GOOGLE_DRIVE_FOLDER_ID") or "").strip()
    parent_folder_id = folder_raw or None
    title = (
        title_arg
        or (os.environ.get("GOOGLE_DRIVE_OAUTH_TEST_SHEET_NAME") or "").strip()
        or "Проверка создания таблицы"
    ).strip()

    drive = GoogleDrive()
    created = drive.create_google_spreadsheet(name=title, parent_folder_id=parent_folder_id)
    fid = created.get("id")
    print("Таблица создана от имени пользователя.")
    print(f"  id:   {fid}")
    print(f"  name: {created.get('name')}")
    if fid:
        print(f"  url:  https://docs.google.com/spreadsheets/d/{fid}/edit")
    tp = drive.token_path
    if tp:
        print(f"  token (OAuth): {tp}")


def main() -> None:
    """Точка входа урока (промпт 1): сервисный аккаунт — список файлов в рабочей папке."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None  # type: ignore[assignment]
    if load_dotenv:
        load_dotenv()

    folder_raw = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "").strip()
    folder_id = folder_raw or None

    client = GoogleDriveClient()
    files = client.list_files(folder_id=folder_id)
    if not files:
        scope = f"в папке {folder_id!r}" if folder_id else "на доступном диске"
        print(f"Файлов не найдено {scope}.")
        return

    print(f"{'id'}\t{'mimeType'}\t{'name'}")
    for f in files:
        print(f"{f.get('id')}\t{f.get('mimeType')}\t{f.get('name')}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "oauth-create-sheet":
        main_oauth_create_sheet()
    elif len(sys.argv) > 1 and sys.argv[1] == "oauth-export-refresh-token":
        main_oauth_export_refresh_token()
    else:
        main()
