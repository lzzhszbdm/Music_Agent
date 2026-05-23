from __future__ import annotations

import json

from music_agent.auth import generate_salt, hash_password, normalize_username
from music_agent.config import Settings
from music_agent.models import UserAccount
from music_agent.store import ProjectStore


def bootstrap_users(settings: Settings, store: ProjectStore) -> None:
    raw = (settings.bootstrap_users or "").strip()
    if not raw:
        return

    try:
        entries = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("MUSIC_AGENT_BOOTSTRAP_USERS must be valid JSON.") from exc

    if not isinstance(entries, list):
        raise ValueError("MUSIC_AGENT_BOOTSTRAP_USERS must be a JSON array.")

    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Each bootstrap user entry must be an object.")

        username = normalize_username(str(entry.get("username", "")))
        password = str(entry.get("password", ""))
        display_name = str(entry.get("display_name") or username)
        if not username or not password:
            raise ValueError("Each bootstrap user must include username and password.")

        existing = store.get_user_by_username(username)
        if existing:
            continue

        salt = generate_salt()
        store.save_user(
            UserAccount(
                username=username,
                display_name=display_name,
                password_salt=salt,
                password_hash=hash_password(password, salt),
            )
        )
