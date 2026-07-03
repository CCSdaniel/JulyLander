"""Loads the offline game configuration (config/game_config.json)."""

import json
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT_DIR, "config", "game_config.json")
CONTROLS_PATH = os.path.join(ROOT_DIR, "config", "controls.json")
ASSETS_DIR = os.path.join(ROOT_DIR, "assets")


class Section:
    """Attribute access wrapper around a dict of config values."""

    def __init__(self, values):
        for key, value in values.items():
            if key.startswith("_"):
                continue
            setattr(self, key, value)


class Config:
    def __init__(self, path=CONFIG_PATH):
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        self.display = Section(raw["display"])
        self.rocket = Section(raw["rocket"])
        self.environment = Section(raw["environment"])
        self.mission = Section(raw["mission"])
        self.audio = Section(raw["audio"])


def load_config():
    return Config()
