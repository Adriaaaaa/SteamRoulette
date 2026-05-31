import json
import os


class DataManager:
    """Manages persistent data: config, game cache, ignored list, and images."""

    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.images_dir = os.path.join(data_dir, "images")
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.images_dir, exist_ok=True)

        self.config_path = os.path.join(data_dir, "config.json")
        self.cache_path = os.path.join(data_dir, "games_cache.json")
        self.ignored_path = os.path.join(data_dir, "ignored.json")
        self.maybe_path = os.path.join(data_dir, "maybe.json")

    # --- Config ---

    def load_config(self):
        return self._load_json(self.config_path, {"api_key": "", "steam_id": ""})

    def save_config(self, config):
        self._save_json(self.config_path, config)

    # --- Games Cache ---

    def load_cache(self):
        return self._load_json(self.cache_path, {"games": {}, "last_updated": ""})

    def save_cache(self, cache):
        self._save_json(self.cache_path, cache)

    # --- Ignored List (list of appid integers) ---

    def load_ignored(self):
        return self._load_json(self.ignored_path, [])

    def save_ignored(self, ignored):
        self._save_json(self.ignored_path, ignored)

    # --- Maybe List (list of appid integers) ---

    def load_maybe(self):
        return self._load_json(self.maybe_path, [])

    def save_maybe(self, maybe):
        self._save_json(self.maybe_path, maybe)

    # --- Images ---

    def get_image_path(self, appid):
        return os.path.join(self.images_dir, f"{appid}.jpg")

    def save_image(self, appid, image_bytes):
        path = self.get_image_path(appid)
        with open(path, "wb") as f:
            f.write(image_bytes)

    def image_exists(self, appid):
        return os.path.exists(self.get_image_path(appid))

    # --- Helpers ---

    def _load_json(self, path, default):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return default
        return default

    def _save_json(self, path, data):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
