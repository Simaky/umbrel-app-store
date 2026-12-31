#!/usr/bin/env python3
"""Daily backup of the app's state: SRC/data into DEST/echo-<time>.tar.gz.

Runs as root, because Home Assistant's logins and keys are readable by root only.
The archive holds keys and logins and is not encrypted: keep it on your own machines.

CONTROL is the folder shared with Home Assistant: it creates backup-now there to ask for a backup,
and reads status.json, which this script writes for the dashboard.
"""
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
import time
import traceback
from pathlib import Path

KEEP = 7
DAY = 24 * 3600
# Rebuilt by the services themselves. piper/, speech/ and most of voice/ are only downloads, searxng/ is written by setup.py.
SKIP_DIRS = {
    "data/piper", "data/speech", "data/voice/cache", "data/voice/huggingface", "data/voice/stanza", "data/searxng", "data/control", "data/restore", "data/before-restore",
    "data/homeassistant/tts", "data/homeassistant/echo", "data/homeassistant/custom_sentences",
    "data/homeassistant/custom_components/entity_fallback", "data/homeassistant/custom_components/echo_usage",
}
SKIP_NAMES = {".cache", "__pycache__", ".ha_run.lock"}


def skipped(rel: Path) -> bool:
    return (
        rel.as_posix() in SKIP_DIRS
        or rel.name in SKIP_NAMES
        or rel.name.endswith(("-wal", "-shm", "-journal"))
        or ".log" in rel.suffixes
    )


def copy_database(src: Path, dest: Path) -> None:
    """Copies a database in use together with its -wal file, where the newest rows are.

    Music Assistant locks its databases for itself, so SQLite cannot open the original.
    """
    wal, dest_wal = Path(f"{src}-wal"), Path(f"{dest}-wal")
    for _ in range(10):
        before = src.stat()
        shutil.copyfile(src, dest)
        dest_wal.unlink(missing_ok=True)
        if wal.exists():
            shutil.copyfile(wal, dest_wal)
        after = src.stat()
        # Rows moved from -wal into the main file meanwhile: the two copies do not match
        if (before.st_mtime_ns, before.st_size) == (after.st_mtime_ns, after.st_size):
            break
        time.sleep(1)
    else:
        raise RuntimeError(f"{src} keeps changing")
    copy = sqlite3.connect(dest)
    # One file, without a -wal beside it
    copy.execute("pragma journal_mode=delete")
    result = copy.execute("pragma integrity_check").fetchone()[0]
    copy.close()
    if result != "ok":
        raise RuntimeError(f"{src}: {result}")


def backup(src: Path, dest: Path) -> Path:
    owner = (src / "data").stat()
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / time.strftime("echo-%Y%m%d-%H%M%S.tar.gz")
    partial = archive.with_suffix(".partial")
    old_umask = os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(dir=dest) as tmp, tarfile.open(partial, "w:gz") as tar:
            for root, dirs, files in os.walk(src / "data"):
                base = Path(root)
                dirs[:] = sorted(d for d in dirs if not skipped((base / d).relative_to(src)))
                tar.add(base, base.relative_to(src).as_posix(), recursive=False)
                for name in sorted(files):
                    path = base / name
                    rel = path.relative_to(src)
                    if skipped(rel):
                        continue
                    if path.suffix == ".db":
                        copy = Path(tmp) / "copy.db"
                        copy_database(path, copy)
                        info = tar.gettarinfo(path, rel.as_posix())
                        info.size = copy.stat().st_size
                        with copy.open("rb") as file:
                            tar.addfile(info, file)
                        copy.unlink()
                    else:
                        try:
                            tar.add(path, rel.as_posix())
                        except FileNotFoundError:
                            pass  # a temporary file that is gone already
        partial.rename(archive)
    finally:
        partial.unlink(missing_ok=True)
        os.umask(old_umask)
    # The owner of the app data must be able to copy the archive to another machine
    if hasattr(os, "chown"):
        os.chown(dest, owner.st_uid, owner.st_gid)
        os.chown(archive, owner.st_uid, owner.st_gid)
    for old in sorted(dest.glob("echo-*.tar.gz"))[:-KEEP]:
        old.unlink()
    return archive


def youtube_state(logs: list[Path]) -> str:
    """What Music Assistant last logged about its YouTube Music login: ok, expired, blocked or unknown."""
    state = "unknown"
    for log in logs:
        if not log.exists():
            continue
        with log.open(encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if "Loaded music provider YouTube Music" in line:
                    state = "ok"
                elif "YouTube Music cookies have expired" in line or "YouTube Music session is no longer valid" in line:
                    state = "expired"
                elif "media_stream]" in line and "403 Forbidden" in line and state != "expired":
                    state = "blocked"
    return state


def cpu_times() -> tuple[int, int]:
    """Processor time of the whole server since it started: busy and total."""
    user, nice, system, idle, iowait, *rest = map(int, open("/proc/stat").readline().split()[1:9])
    busy = user + nice + system + sum(rest)
    return busy, busy + idle + iowait


def cpu_temperature(sensors: Path = Path("/sys/class/hwmon")) -> int | None:
    """Degrees of the whole processor, for Intel and AMD."""
    for sensor in sensors.glob("hwmon*"):
        if (sensor / "name").read_text().strip() in ("coretemp", "k10temp", "zenpower"):
            return round(int((sensor / "temp1_input").read_text()) / 1000)
    return None


def write_status(src: Path, dest: Path, control: Path, before: tuple[int, int]) -> tuple[int, int]:
    """Writes status.json. The processor's load is counted from `before`, the times of the last call."""
    # /proc shows the whole server, not only this container
    memory = {k: int(v.split()[0]) for k, v in (line.split(":") for line in open("/proc/meminfo"))}
    newest = max((f.stat().st_mtime for f in dest.glob("echo-*.tar.gz")), default=None)
    music = src / "data/music-assistant"
    disk = shutil.disk_usage(dest)
    now = cpu_times()
    status = {
        "memory_percent": round(100 - 100 * memory["MemAvailable"] / memory["MemTotal"]),
        "memory_used_gb": round((memory["MemTotal"] - memory["MemAvailable"]) / 2**20, 1),
        "memory_total_gb": round(memory["MemTotal"] / 2**20, 1),
        "load_percent": round(100 * (now[0] - before[0]) / max(now[1] - before[1], 1)),
        "cpu_temperature": cpu_temperature(),
        "disk_percent": round(100 * disk.used / (disk.used + disk.free)),
        "disk_free_gb": round(disk.free / 1e9),
        "started_at": round(time.time() - float(open("/proc/uptime").read().split()[0])),
        "backup_time": newest,
        "youtube": youtube_state([music / "musicassistant.log.1", music / "musicassistant.log"]),
    }
    partial = control / "status.json.partial"
    partial.write_text(json.dumps(status))
    partial.replace(control / "status.json")
    return now


def main() -> None:
    src = Path(os.environ.get("BACKUP_SRC", "/src"))
    dest = Path(os.environ.get("BACKUP_DEST", "/backups"))
    control = Path(os.environ.get("BACKUP_CONTROL", "/control"))
    request = control / "backup-now"
    failed_at, times = 0.0, (0, 0)
    while True:
        newest = max((f.stat().st_mtime for f in dest.glob("echo-*.tar.gz")), default=0)
        # After a failure wait ten minutes, unless a backup is asked for
        due = time.time() - newest >= DAY and time.time() - failed_at >= 600
        if request.exists() or due:
            request.unlink(missing_ok=True)
            try:
                archive = backup(src, dest)
                print(f"{archive.name}: {archive.stat().st_size // 1024} KB", flush=True)
            except Exception:
                failed_at = time.time()
                traceback.print_exc()
        times = write_status(src, dest, control, times)
        time.sleep(30)


if __name__ == "__main__":
    main()
