from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from riotwatcher import TftWatcher


DEFAULT_KEY_FILE = Path("config") / "riot_api_key.txt"


def load_riot_api_key(path: Optional[str] = None) -> str:
    """
    Loads the Riot API key from a plaintext file.
    Default path: config/riot_api_key.txt
    Can override with env var RIOT_API_KEY_FILE
    """
    # Let an explicit path override the environment setting.
    file_path = Path(
        path
        or os.environ.get("RIOT_API_KEY_FILE", str(DEFAULT_KEY_FILE))
    )

    if not file_path.exists():
        raise FileNotFoundError(
            f"Riot API key file not found: {file_path}\n"
            f"Create it with your key on a single line, e.g.\n"
            f"  {DEFAULT_KEY_FILE}\n"
            f"and add it to .gitignore (already included below)."
        )

    key = file_path.read_text(encoding="utf-8").strip()

    # Allow comments or extra lines by taking the first non-empty, non-comment line.
    lines = [
        ln.strip() for ln in key.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    if not lines:
        raise ValueError(f"Riot API key file is empty: {file_path}")

    api_key = lines[0].strip()
    if not api_key.startswith("RGAPI-"):
        raise ValueError(
            f"Riot API key in {file_path} doesn't look like an RGAPI key.\n"
            f"Got: {api_key[:8]}..."
        )

    return api_key


def make_tft_watcher(api_key_file: Optional[str] = None) -> TftWatcher:
    """
    Creates a TftWatcher instance using the API key loaded from file.
    """
    # Build the watcher once and reuse it for all API calls.
    api_key = load_riot_api_key(api_key_file)
    return TftWatcher(api_key)
