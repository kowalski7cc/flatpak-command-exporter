"""Persistent Flatlink display preferences."""

import json
import os
from pathlib import Path
import tempfile


def _preferences_path() -> Path:
	config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
		os.path.expanduser("~"), ".config"
	)
	return Path(config_home) / "flatpak-command-exporter" / "flatlink.json"


def load_show_all_apps() -> bool:
	path = _preferences_path()
	try:
		with path.open(encoding="utf-8") as file:
			preferences = json.load(file)
	except FileNotFoundError:
		return False
	except (OSError, UnicodeError, json.JSONDecodeError) as error:
		raise ValueError(f"Could not read {path}: {error}") from error
	if not isinstance(preferences, dict) or type(preferences.get("show_all_apps")) is not bool:
		raise ValueError(f"Invalid Flatlink preferences in {path}")
	return preferences["show_all_apps"]


def save_show_all_apps(show_all_apps: bool) -> None:
	path = _preferences_path()
	path.parent.mkdir(parents=True, exist_ok=True)
	descriptor, temporary_path = tempfile.mkstemp(
		prefix=f".{path.name}.", dir=path.parent, text=True
	)
	try:
		with os.fdopen(descriptor, "w", encoding="utf-8") as file:
			json.dump({"show_all_apps": show_all_apps}, file)
		os.replace(temporary_path, path)
	finally:
		if os.path.exists(temporary_path):
			os.unlink(temporary_path)
