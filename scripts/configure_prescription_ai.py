"""Save the local Gemini credential interactively, outside Git and the Android APK."""
import getpass
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "data/ai.local.json"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def main():
    if not sys.stdin.isatty():
        raise RuntimeError("Run this command yourself in an interactive terminal; do not pass a key in arguments.")
    print("Create a Gemini API key at https://aistudio.google.com/apikey")
    print("The key is entered hidden and stored only in the ignored local data directory.")
    key = getpass.getpass("Gemini API key: ").strip()
    if not 16 <= len(key) <= 512 or any(character.isspace() for character in key):
        raise RuntimeError("Invalid key format; nothing was saved.")
    model = input(f"Model [{DEFAULT_MODEL}]: ").strip() or DEFAULT_MODEL
    if not re.fullmatch(r"gemini-[a-z0-9][a-z0-9._-]{1,100}", model):
        raise RuntimeError("Invalid model identifier; nothing was saved.")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    # O_NOFOLLOW prevents following a pre-existing symlink on platforms that support it.
    if TARGET.is_symlink():
        raise RuntimeError("Refusing to write through a symlink.")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(TARGET, flags, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump({"enabled": True, "apiKey": key, "model": model}, stream)
    print("Saved privately. Restart the local web service to load the configuration.")
    print("Initial live verification must use a fictional prescription, without personal information.")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
