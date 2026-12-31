#!/usr/bin/env python3
"""Writes /config/echo_dashboard.yaml from dashboard.yaml, where [[English|Українська]] holds a text in both languages.

setup.py calls it on every start. Home Assistant runs it with "en" or "uk" when the language is changed.
"""
import re
import sys
from pathlib import Path


def write_dashboard(source: Path, config: Path, language: str | None = None) -> None:
    # Kept in Home Assistant's folder, so a backup has it too
    chosen = config / "echo_language"
    if language:
        chosen.write_text(language)
    group = 2 if chosen.exists() and chosen.read_text() == "uk" else 1
    text = (source / "dashboard.yaml").read_text(encoding="utf-8")
    text = re.sub(r"\[\[([^|\]]*)\|([^\]]*)\]\]", lambda match: match[group], text)
    new = config / "echo_dashboard.yaml.new"
    new.write_text(text, encoding="utf-8")
    new.replace(config / "echo_dashboard.yaml")


if __name__ == "__main__":
    write_dashboard(Path(__file__).parent, Path("/config"), sys.argv[1])
