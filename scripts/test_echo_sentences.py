"""Checks that Ukrainian music, timer and weather phrases hit the right intent, and that every intent has an action.

Run: pip install hassil pyyaml && python scripts/test_echo_sentences.py
"""
from pathlib import Path

import yaml
from hassil import Intents, merge_dict, recognize_best

HA = Path(__file__).parent.parent / "simaky-echo-assistant/hooks/assistant/homeassistant"

CASES = [
    ("Увімкни пісню Numb гурту Linkin Park", "MusicPlayTrack", {"music_track": "Numb гурту Linkin Park"}),
    ("Увімкни пісню Без бою.", "MusicPlayTrack", {"music_track": "Без бою"}),
    ("Постав мені трек Обійми", "MusicPlayTrack", {"music_track": "Обійми"}),
    ("Увімкни гурт Океан Ельзи", "MusicPlayArtist", {"music_artist": "Океан Ельзи"}),
    ("Включи музику гурту Бумбокс", "MusicPlayArtist", {"music_artist": "Бумбокс"}),
    ("Увімкни альбом Meteora гурту Linkin Park", "MusicPlayAlbum", {"music_album": "Meteora гурту Linkin Park"}),
    ("Увімкни мій плейлист Для роботи", "MusicPlayPlaylist", {"music_playlist": "Для роботи"}),
    ("Увімкни мої улюблені пісні", "MusicPlayFavorites", {}),
    ("Увімкни щось схоже", "MusicPlaySimilar", {}),
    ("Пауза.", "MusicPause", {}),
    ("Постав на паузу", "MusicPause", {}),
    ("Вимкни музику", "MusicPause", {}),
    ("Продовжи", "MusicResume", {}),
    ("Продовжи музику", "MusicResume", {}),
    ("Наступна пісня", "MusicNext", {}),
    ("Увімкни наступну пісню", "MusicNext", {}),
    ("Попередній трек", "MusicPrevious", {}),
    ("Зроби тихіше", "MusicVolumeDown", {}),
    ("Голосніше!", "MusicVolumeUp", {}),
    ("Гучність 30%", "MusicVolumeSet", {"music_volume": 30}),
    ("Постав гучність на 45 відсотків", "MusicVolumeSet", {"music_volume": 45}),
    ("Що зараз грає?", "MusicNowPlaying", {}),
    ("Що це за пісня?", "MusicNowPlaying", {}),
    ("Перемішай плейлист", "MusicShuffle", {}),
    ("Вимкни музику через пів години", "MusicSleep", {"sleep_minutes": 30}),
    ("Вимкни музику через годину", "MusicSleep", {"sleep_minutes": 60}),
    ("Вимкни музику через 20 хвилин", "MusicSleep", {"sleep_minutes": 20}),
    ("Вимкни музику через двадцять хвилин", "MusicSleep", {"sleep_minutes": 20}),
    ("Скасуй усі таймери", "CancelToolTimers", {}),
    ("Скасуй таймер", "CancelToolTimers", {}),
    ("Яка погода?", "WeatherAtHome", {"weather_day": 0}),
    ("Яка зараз погода на вулиці?", "WeatherAtHome", {"weather_day": 0}),
    ("Скільки градусів на вулиці?", "WeatherAtHome", {"weather_day": 0}),
    ("Яка погода завтра?", "WeatherAtHome", {"weather_day": 1}),
    ("Яка завтра буде погода?", "WeatherAtHome", {"weather_day": 1}),
    ("Прогноз погоди на післязавтра", "WeatherAtHome", {"weather_day": 2}),
    ("Яка погода завтра у Парижі?", None, {}),
    ("Яка погода у Білій Церкві?", None, {}),
    ("Яка погода в суботу?", None, {}),
    # Not music: these must stay with the built-in intents or Gemini
    ("Постав таймер на 5 хвилин", None, {}),
    ("Увімкни світло", None, {}),
    ("Розкажи анекдот", None, {}),
]


def main():
    data = {}
    for file in sorted((HA / "custom_sentences/uk").glob("*.yaml")):
        merge_dict(data, yaml.safe_load(file.read_text(encoding="utf-8")))
    actions = yaml.safe_load((HA / "music_intents.yaml").read_text(encoding="utf-8"))
    actions |= yaml.safe_load((HA / "packages/assistant_tools.yaml").read_text(encoding="utf-8"))["intent_script"]
    assert set(data["intents"]) == set(actions), set(data["intents"]) ^ set(actions)

    intents = Intents.from_dict(data)
    failed = 0
    for text, want, slots in CASES:
        result = recognize_best(text, intents)
        got = result.intent.name if result else None
        got_slots = {k: v.value.strip() if isinstance(v.value, str) else v.value for k, v in result.entities.items()} if result else {}
        if got != want or got_slots != slots:
            failed += 1
            print(f"FAIL {text!r}: want {want} {slots}, got {got} {got_slots}")
    print(f"{len(CASES) - failed} of {len(CASES)} passed")
    raise SystemExit(failed > 0)


if __name__ == "__main__":
    main()
