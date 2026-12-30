"""Prints the server's state as JSON for packages/dashboard.yaml: status.json from backup.py, and which containers answer."""
import json
import socket
from pathlib import Path

SERVICES = {"piper": ("piper", 10200), "music_assistant": ("music-assistant", 8095), "youtube_tokens": ("bgutil", 4416)}


def answers(address: tuple[str, int]) -> bool:
    try:
        socket.create_connection(address, timeout=2).close()
        return True
    except OSError:
        return False


try:
    status = json.loads(Path("/control/status.json").read_text())
except (OSError, ValueError):
    status = {}
print(json.dumps(status | {name: answers(address) for name, address in SERVICES.items()}))
