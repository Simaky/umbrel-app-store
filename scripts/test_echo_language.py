#!/usr/bin/env python3
"""The dashboard is whole in both languages, English comes first, and the choice is remembered. Needs PyYAML."""
import re
import sys
import tempfile
from pathlib import Path

import yaml

SOURCE = Path(__file__).parent.parent / "simaky-echo-assistant/hooks/assistant/homeassistant"
sys.path.append(str(SOURCE))
from language import write_dashboard  # noqa: E402

CYRILLIC = re.compile("[а-яіїєґ]", re.IGNORECASE)


def texts(node, key=""):
    """Every text of a dashboard, except the voice commands and the states, which are not shown."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k not in ("data", "state"):
                yield from texts(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from texts(v, key)
    elif isinstance(node, str):
        yield key, node


with tempfile.TemporaryDirectory() as folder:
    config = Path(folder)

    def dashboard(language=None):
        write_dashboard(SOURCE, config, language)
        raw = (config / "echo_dashboard.yaml").read_text(encoding="utf-8")
        assert "[[" not in raw and "]]" not in raw
        return yaml.safe_load(raw)

    english = dashboard()
    for key, text in texts(english):
        # The greeting holds both languages and chooses by itself
        assert not CYRILLIC.search(text) or "{% if false %}" in text, text
    ukrainian = dashboard("uk")
    for key, text in texts(ukrainian):
        assert key not in ("title", "heading") or CYRILLIC.search(text) or text in ("Gemini", "Ollama"), text
    assert len(list(texts(english))) == len(list(texts(ukrainian)))
    assert dashboard() == ukrainian, "remembered after a restart"
    assert dashboard("en") == english
print("ok")
