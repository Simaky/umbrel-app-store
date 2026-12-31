"""Prints the server's state as JSON for packages/dashboard.yaml: status.json from backup.py, the graphics card,
the models that Ollama holds in memory, and which containers answer."""
import json
import socket
import time
from pathlib import Path
from urllib.request import urlopen

CONTROL = Path("/control")
SERVICES = {
    "voice": ("voice", 10200), "piper": ("piper", 10200), "speech": ("speech", 10300), "music_assistant": ("music-assistant", 8095),
    "youtube_tokens": ("bgutil", 4416), "search": ("searxng", 8080),
}
# The Ollama app from the Umbrel App Store. Optional
OLLAMA = "http://ollama_ollama_1:11434"


def answers(address: tuple[str, int]) -> bool:
    try:
        socket.create_connection(address, timeout=2).close()
        return True
    except OSError:
        return False


def read(name: str) -> dict:
    """A file from the control folder, if it is there and not older than two minutes."""
    try:
        file = CONTROL / name
        return json.loads(file.read_text()) if time.time() - file.stat().st_mtime < 120 else {}
    except (OSError, ValueError):
        return {}


def ollama() -> dict:
    try:
        with urlopen(f"{OLLAMA}/api/version", timeout=2) as reply:
            version = json.load(reply)["version"]
        with urlopen(f"{OLLAMA}/api/ps", timeout=2) as reply:
            loaded = json.load(reply)["models"]
    except (OSError, ValueError, KeyError):
        return {"ollama": False}
    models = [
        {
            "name": model["name"].removesuffix(":latest"),
            "size": model["details"].get("parameter_size"),
            "quantization": model["details"].get("quantization_level"),
            "context": model.get("context_length"),
            "memory_gb": round(model["size"] / 2**30, 1),
            "on_gpu_percent": round(100 * model["size_vram"] / model["size"]) if model["size"] else 0,
        }
        for model in loaded
    ]
    return {"ollama": True, "ollama_version": version, "ollama_models": models}


# A file on the server writes gpu.json, see the README. Without it the dashboard has no graphics card
status = read("status.json") | {"gpu": read("gpu.json") or None} | ollama()
print(json.dumps(status | {name: answers(address) for name, address in SERVICES.items()}))
