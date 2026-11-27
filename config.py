"""Load and save connection settings (created by the `setup` step)."""
import json
import os
from pathlib import Path

DEFAULT_BASE_URL = "https://integrations-assignment-ticketforge.vercel.app/api/tforge"
CONFIG_PATH = Path(os.getenv("TICKETFORGE_CONFIG", Path.home() / ".ticketforge.json"))


def load_config():
    """Return the saved config dict, or None if setup hasn't been run."""
    if not CONFIG_PATH.exists():
        return None
    try:
        data = json.loads(CONFIG_PATH.read_text())
    except (OSError, ValueError):
        return None
    if not all(data.get(k) for k in ("base_url", "username", "password")):
        return None
    return data


def save_config(base_url, username, password):
    CONFIG_PATH.write_text(
        json.dumps({"base_url": base_url, "username": username, "password": password}, indent=2)
    )
    try:
        CONFIG_PATH.chmod(0o600)  # readable only by the current user
    except OSError:
        pass
