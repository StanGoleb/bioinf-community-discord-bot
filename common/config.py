"""Bot configuration: non-secret settings from config.yaml, secrets from the environment.

config.yaml layout:
    name, prefix, activity, cogs ...      # shared by all environments
    environments:
      prod: {...}                         # deep-merged over the shared part
      test: {...}

The environment is picked with ENV (default: test, so a local run never touches prod).
"""

import os
from pathlib import Path

import ruamel.yaml
from dotenv import load_dotenv


def read_yaml(path):
    with open(path, encoding="utf-8") as f:
        return ruamel.yaml.YAML(typ="safe").load(f)


def deep_merge(base, override):
    merged = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


class Config(dict):
    """Dict with attribute-free helpers; keeps plain YAML structure accessible."""

    def section(self, key):
        return self.get(key) or {}


def load_config(bot_dir):
    bot_dir = Path(bot_dir)
    load_dotenv(bot_dir / ".env")
    load_dotenv()  # repo-root .env, does not override already-set vars

    raw = read_yaml(bot_dir / "config.yaml")
    env = os.getenv("ENV", "test")
    environments = raw.pop("environments", {})
    if env not in environments:
        raise SystemExit(f"config.yaml has no environment '{env}' (available: {', '.join(environments)})")

    config = Config(deep_merge(raw, environments[env]))
    config["env"] = env
    config["token"] = os.getenv("DISCORD_TOKEN")
    if not config["token"]:
        raise SystemExit("DISCORD_TOKEN is not set (see .env.example)")
    config["data_dir"] = Path(os.getenv("DATA_DIR", bot_dir / "data"))
    config["bot_dir"] = bot_dir
    return config
