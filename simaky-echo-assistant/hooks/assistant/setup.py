#!/usr/bin/env python3
"""Runs before the other containers on every start, as root.

Restores the newest data/restore/*.tar.gz, if there is one, and writes the configuration.
"""
import os
import secrets
import shutil
import sys
import tarfile
from pathlib import Path

sys.path.append(str(Path(__file__).parent / "homeassistant"))
from language import write_dashboard  # noqa: E402

RESTORED = ("homeassistant", "music-assistant")


def restore(data: Path) -> None:
    archives = sorted((data / "restore").glob("*.tar.gz"))
    if not archives:
        return
    archive, new, old = archives[-1], data / ".restoring", data / "before-restore"
    shutil.rmtree(new, ignore_errors=True)
    with tarfile.open(archive) as tar:
        tar.extractall(new, filter="data")
    # Nothing is replaced until the whole archive is unpacked and looks right
    missing = [name for name in RESTORED if not (new / "data" / name).is_dir()]
    if missing:
        shutil.rmtree(new)
        raise SystemExit(f"{archive.name} is not a backup of this app: no {', '.join(missing)}")
    if old.exists():
        shutil.rmtree(old)
    old.mkdir()
    for name in RESTORED:
        if (data / name).exists():
            (data / name).rename(old / name)
        (new / "data" / name).rename(data / name)
    if (new / "data/voice/voices").is_dir():  # the user's own voices
        shutil.copytree(new / "data/voice/voices", data / "voice/voices", dirs_exist_ok=True)
    shutil.rmtree(new)
    archive.rename(archive.with_name(archive.name + ".restored"))
    print(f"Restored {archive.name}. The data from before is in data/before-restore", flush=True)


def configure(data: Path, source: Path) -> None:
    config = data / "homeassistant"
    for folder in (config, data / "music-assistant", data / "piper", data / "speech", data / "voice", data / "searxng", data / "control"):
        folder.mkdir(parents=True, exist_ok=True)
    if hasattr(os, "chown"):  # not on Windows, where only the tests run
        os.chown(data / "voice", 1000, 1000)  # the only container that does not run as root
    for name in ("automations", "scripts", "scenes"):
        (config / f"{name}.yaml").touch()
    target, wanted = config / "configuration.yaml", (source / "homeassistant/configuration.yaml").read_bytes()
    if target.exists() and target.read_bytes() != wanted:
        target.replace(config / "configuration.yaml.old")
    target.write_bytes(wanted)
    write_dashboard(source / "homeassistant", config)
    # The key only signs links inside SearXNG, so every start can have a new one
    settings = (source / "searxng/settings.yml").read_text(encoding="utf-8")
    (data / "searxng/settings.yml").write_text(settings.replace("ultrasecretkey", secrets.token_hex(32)), encoding="utf-8")


if __name__ == "__main__":
    data, source = (Path(p) for p in (sys.argv[1:] or ("/data", "/assistant")))
    restore(data)
    configure(data, source)
