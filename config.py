"""Configuration management for the Telegram Git Sync Bot."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ProgramConfig:
    """Configuration for a managed Python program."""
    name: str
    script: str  # Path to the Python script (relative to repo root)
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    working_dir: Optional[str] = None  # Working directory (relative to repo root)
    auto_restart: bool = False  # Auto-restart on git sync

    @classmethod
    def from_dict(cls, data: dict) -> "ProgramConfig":
        return cls(
            name=data["name"],
            script=data["script"],
            args=data.get("args", []),
            env=data.get("env", {}),
            working_dir=data.get("working_dir"),
            auto_restart=data.get("auto_restart", False),
        )


@dataclass
class RepoSettings:
    """Settings loaded from the repository's pythonmanager.json file."""
    programs: list[ProgramConfig] = field(default_factory=list)
    python_executable: str = "python3"

    @classmethod
    def from_file(cls, path: Path) -> "RepoSettings":
        """Load settings from a JSON file."""
        if not path.exists():
            return cls()

        with open(path) as f:
            data = json.load(f)

        programs = [ProgramConfig.from_dict(p) for p in data.get("programs", [])]
        return cls(
            programs=programs,
            python_executable=data.get("python_executable", "python3"),
        )


@dataclass
class BotConfig:
    """Configuration for the Telegram bot itself."""
    telegram_token: str
    repo_path: str
    allowed_user_ids: list[int] = field(default_factory=list)  # Empty = allow all
    git_remote: str = "origin"
    git_branch: str = "main"
    settings_file: str = "pythonmanager.json"  # Settings file in repo

    @classmethod
    def from_env(cls) -> "BotConfig":
        """Load bot configuration from environment variables."""
        token = os.environ.get("TELEGRAM_BOT_TOKEN")
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN environment variable is required")

        repo_path = os.environ.get("REPO_PATH")
        if not repo_path:
            raise ValueError("REPO_PATH environment variable is required")

        allowed_users_str = os.environ.get("ALLOWED_USER_IDS", "")
        allowed_users = []
        if allowed_users_str:
            allowed_users = [int(uid.strip()) for uid in allowed_users_str.split(",")]

        return cls(
            telegram_token=token,
            repo_path=repo_path,
            allowed_user_ids=allowed_users,
            git_remote=os.environ.get("GIT_REMOTE", "origin"),
            git_branch=os.environ.get("GIT_BRANCH", "main"),
            settings_file=os.environ.get("SETTINGS_FILE", "pythonmanager.json"),
        )

    @classmethod
    def from_file(cls, path: str) -> "BotConfig":
        """Load bot configuration from a JSON file."""
        with open(path) as f:
            data = json.load(f)

        return cls(
            telegram_token=data["telegram_token"],
            repo_path=data["repo_path"],
            allowed_user_ids=data.get("allowed_user_ids", []),
            git_remote=data.get("git_remote", "origin"),
            git_branch=data.get("git_branch", "main"),
            settings_file=data.get("settings_file", "pythonmanager.json"),
        )

    def get_settings_path(self) -> Path:
        """Get the full path to the repo settings file."""
        return Path(self.repo_path) / self.settings_file

    def load_repo_settings(self) -> RepoSettings:
        """Load the repository settings."""
        return RepoSettings.from_file(self.get_settings_path())
