"""Backs up a small fake app, restores it with setup.py and compares. Run: python scripts/test_echo_backup.py"""
import os
import sqlite3
import sys
import tarfile
import tempfile
from pathlib import Path

ASSISTANT = Path(__file__).parent.parent / "simaky-echo-assistant/hooks/assistant"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ASSISTANT))
import backup
import setup


def fill(data: Path) -> sqlite3.Connection:
    ha = data / "homeassistant"
    for folder in (ha / ".storage", ha / "tts", data / "piper", data / "voice/huggingface", data / "voice/voices", data / "music-assistant", data / "searxng", data / "restore", data / "control"):
        folder.mkdir(parents=True)
    (ha / ".storage/auth").write_text("secret")
    (ha / "tts/a.mp3").write_text("x")
    (ha / "home-assistant.log.1").write_text("x")
    (data / "piper/voice.onnx").write_text("x")
    (data / "searxng/settings.yml").write_text("x")
    (data / "voice/huggingface/model.onnx").write_text("x")
    (data / "voice/voices/mine.pt").write_text("x")
    (data / "restore/old.tar.gz.restored").write_text("x")
    # A database in use, with rows that are only in its -wal file
    db = sqlite3.connect(data / "music-assistant/library.db")
    db.execute("pragma locking_mode=exclusive")  # as Music Assistant does
    db.execute("pragma journal_mode=wal")
    db.execute("create table t (n)")
    db.execute("insert into t values (42)")
    db.commit()
    assert (data / "music-assistant/library.db-wal").stat().st_size > 0
    return db


def test_backup_and_restore(tmp: Path) -> None:
    src, dest, new = tmp / "src", tmp / "backups", tmp / "new"
    db = fill(src / "data")
    dest.mkdir()
    for day in range(1, 9):
        (dest / f"echo-202001{day:02}-000000.tar.gz").write_text("old")
    archive = backup.backup(src, dest)
    db.close()
    assert len(list(dest.iterdir())) == backup.KEEP, list(dest.iterdir())
    if os.name == "posix":
        assert archive.stat().st_mode & 0o077 == 0
    with tarfile.open(archive) as tar:
        files = {m.name for m in tar if m.isfile()}
    assert files == {"data/homeassistant/.storage/auth", "data/music-assistant/library.db", "data/voice/voices/mine.pt"}, files

    # The new host has its own data, which must be kept aside
    (new / "homeassistant").mkdir(parents=True)
    (new / "homeassistant/mine").write_text("before")
    (new / "piper").mkdir()
    (new / "piper/voice.onnx").write_text("x")
    (new / "restore").mkdir()
    (new / "restore" / archive.name).write_bytes(archive.read_bytes())
    setup.restore(new)
    setup.configure(new, ASSISTANT)
    assert (new / "homeassistant/.storage/auth").read_text() == "secret"
    assert (new / "before-restore/homeassistant/mine").read_text() == "before"
    assert (new / "piper/voice.onnx").exists()
    assert (new / "voice/voices/mine.pt").exists()
    key = (new / "searxng/settings.yml").read_text(encoding="utf-8")
    assert "secret_key: " in key and "ultrasecretkey" not in key
    restored = sqlite3.connect(new / "music-assistant/library.db")
    assert restored.execute("select n from t").fetchall() == [(42,)]
    restored.close()

    # The next start must not restore again
    (new / "homeassistant/.storage/auth").write_text("newer")
    (new / "homeassistant/configuration.yaml").write_text("edited")
    setup.restore(new)
    setup.configure(new, ASSISTANT)
    assert (new / "homeassistant/.storage/auth").read_text() == "newer"
    assert (new / "homeassistant/configuration.yaml.old").read_text() == "edited"


def test_wrong_archive_changes_nothing(tmp: Path) -> None:
    (tmp / "homeassistant").mkdir()
    (tmp / "homeassistant/mine").write_text("before")
    (tmp / "restore").mkdir()
    with tarfile.open(tmp / "restore/other.tar.gz", "w:gz") as tar:
        tar.add(tmp / "homeassistant", "data/homeassistant")
    try:
        setup.restore(tmp)
    except SystemExit:
        pass
    else:
        raise AssertionError("an archive without music-assistant was accepted")
    assert (tmp / "homeassistant/mine").read_text() == "before"
    assert not (tmp / ".restoring").exists()


def test_youtube_state(tmp: Path) -> None:
    log = tmp / "musicassistant.log"
    loaded = "INFO (MainThread) [music_assistant] Loaded music provider YouTube Music\n"
    blocked = "WARNING (MainThread) [music_assistant.streams.audio.media_stream] [https @ 0x5] HTTP error 403 Forbidden\n"
    expired = "WARNING (MainThread) [music_assistant.metadata] Error: Your YouTube Music session is no longer valid.\n"
    for text, want in (("", "unknown"), (loaded, "ok"), (loaded + blocked, "blocked"), (loaded + expired + blocked, "expired"), (expired + loaded, "ok")):
        log.write_text(text)
        assert backup.youtube_state([tmp / "missing", log]) == want, (text, want)


if __name__ == "__main__":
    for test in (test_backup_and_restore, test_wrong_archive_changes_nothing, test_youtube_state):
        with tempfile.TemporaryDirectory() as tmp:
            test(Path(tmp))
    print("ok")
