"""Пути к JSON Google и ID папки Drive (сохранение в ``data/crm_google_settings.json``)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SETTINGS_PATH = ROOT / "data" / "crm_google_settings.json"

DEFAULT_SETTINGS: dict[str, str] = {
    "service_account_json": "",
    "oauth_client_json": "",
    "token_pickle": "data/token.pickle",
    "folder_id": "",
}


def load_settings() -> dict[str, str]:
    if not SETTINGS_PATH.is_file():
        return dict(DEFAULT_SETTINGS)
    try:
        raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return dict(DEFAULT_SETTINGS)
    out = dict(DEFAULT_SETTINGS)
    for k, v in raw.items():
        if k in out and isinstance(v, str):
            out[k] = v
    return out


def save_settings(data: dict[str, Any]) -> None:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    clean = {
        k: (str(data.get(k) or "").strip() if isinstance(data.get(k), str) else "")
        for k in DEFAULT_SETTINGS
    }
    SETTINGS_PATH.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")


def _looks_like_service_account_json(path: Path) -> bool:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return False
    return raw.get("type") == "service_account"


def _discovery_bases(repo: Path) -> tuple[Path, ...]:
    """Корень репозитория и каталог data (том в Docker)."""
    return (repo, repo / "data")


def _oauth_candidate_paths(repo: Path) -> list[Path]:
    """credentials.json и client_secret*.json в корне и в data/."""
    seen: set[str] = set()
    out: list[Path] = []
    for base in _discovery_bases(repo):
        if not base.is_dir():
            continue
        cred = base / "credentials.json"
        if cred.is_file():
            ap = cred.resolve()
            if str(ap) not in seen:
                seen.add(str(ap))
                out.append(ap)
        for p in sorted(base.glob("client_secret*.json")):
            ap = p.resolve()
            if str(ap) not in seen:
                seen.add(str(ap))
                out.append(ap)
    return out


def _pick_discovered_oauth_path(root: Path) -> Path | None:
    cands = _oauth_candidate_paths(root)
    creds = [p for p in cands if p.name == "credentials.json"]
    if len(creds) == 1:
        return creds[0]
    secrets = [p for p in cands if p.name.startswith("client_secret")]
    if len(secrets) == 1:
        return secrets[0]
    return None


def _service_account_candidate_paths(root: Path) -> list[Path]:
    skip_exact = {"credentials.json", "crm_google_settings.json"}
    seen: set[str] = set()
    out: list[Path] = []
    for base in _discovery_bases(root):
        if not base.is_dir():
            continue
        for p in sorted(base.glob("*.json")):
            if p.name in skip_exact or p.name.startswith("client_secret"):
                continue
            ap = p.resolve()
            if str(ap) in seen:
                continue
            if _looks_like_service_account_json(ap):
                seen.add(str(ap))
                out.append(ap)
    return out


def _pick_discovered_sa_path(root: Path) -> Path | None:
    ga = (os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or "").strip()
    if ga:
        gp = Path(ga).expanduser().resolve()
        if gp.is_file() and _looks_like_service_account_json(gp):
            return gp
    cands = _service_account_candidate_paths(root)
    if len(cands) == 1:
        return cands[0]
    return None


def _path_for_settings(repo_root: Path, picked: Path) -> str:
    rp = picked.resolve()
    try:
        return str(rp.relative_to(repo_root.resolve()))
    except ValueError:
        return str(rp)


def effective_google_settings(settings: dict[str, str]) -> dict[str, str]:
    """Заполняет пустые поля путей через переменные окружения и файлы в корне и в ``data/``."""
    out = dict(DEFAULT_SETTINGS)
    for k in DEFAULT_SETTINGS:
        raw_val = settings.get(k)
        if isinstance(raw_val, str) and raw_val.strip():
            out[k] = raw_val.strip()

    repo = ROOT.resolve()

    if not out["oauth_client_json"]:
        env_oauth = (os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET_JSON") or "").strip()
        if env_oauth:
            ep = Path(env_oauth).expanduser().resolve()
            if ep.is_file():
                out["oauth_client_json"] = _path_for_settings(repo, ep)
        if not out["oauth_client_json"]:
            oauth_pick = _pick_discovered_oauth_path(repo)
            if oauth_pick:
                out["oauth_client_json"] = _path_for_settings(repo, oauth_pick)

    if not out["service_account_json"]:
        sa_pick = _pick_discovered_sa_path(repo)
        if sa_pick:
            out["service_account_json"] = _path_for_settings(repo, sa_pick)

    return out


def resolve_path(path_str: str, *, must_exist: bool) -> str:
    """Абсолютный путь; относительные считаются от корня репозитория."""
    p = (path_str or "").strip()
    if not p:
        raise ValueError("Пустой путь.")
    x = Path(p).expanduser()
    if not x.is_absolute():
        x = ROOT / x
    x = x.resolve()
    if must_exist and not x.is_file():
        raise FileNotFoundError(f"Файл не найден: {x}")
    return str(x)


def resolve_token_path(settings: dict[str, str]) -> str:
    raw = (settings.get("token_pickle") or "token.pickle").strip() or "token.pickle"
    x = Path(raw).expanduser()
    if not x.is_absolute():
        x = ROOT / x
    x.parent.mkdir(parents=True, exist_ok=True)
    return str(x.resolve())


def validation_errors(settings: dict[str, str]) -> list[str]:
    errs: list[str] = []
    repo = ROOT.resolve()
    eff = effective_google_settings(settings)

    if not eff.get("oauth_client_json", "").strip():
        cands = _oauth_candidate_paths(repo)
        secrets = [p for p in cands if p.name.startswith("client_secret")]
        if len(secrets) > 1:
            errs.append(
                "Несколько файлов client_secret*.json в корне или в data/ — укажите вручную путь к JSON OAuth-клиента (Desktop)."
            )
        else:
            errs.append(
                "Не найден JSON OAuth-клиента: укажите путь на странице настроек, положите в корень или в data/ один "
                "credentials.json или один client_secret*.json либо задайте GOOGLE_OAUTH_CLIENT_SECRET_JSON."
            )

    if not eff.get("service_account_json", "").strip():
        sas = _service_account_candidate_paths(repo)
        if len(sas) > 1:
            errs.append(
                "Несколько JSON с ключом сервисного аккаунта в корне или data/ — укажите вручную нужный файл."
            )
        else:
            errs.append(
                "Не найден JSON сервисного аккаунта: укажите путь в настройках, положите в корень или в data/ один файл ключа "
                '(поле "type": "service_account") или задайте GOOGLE_APPLICATION_CREDENTIALS.'
            )

    return errs


def ensure_files_readable(settings: dict[str, str]) -> None:
    eff = effective_google_settings(settings)
    resolve_path(eff["service_account_json"], must_exist=True)
    resolve_path(eff["oauth_client_json"], must_exist=True)
    _ = resolve_token_path(eff)
