# -*- coding: utf-8 -*-
"""Persistent settings for GitHub Release Downloader."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Optional


def default_download_dir() -> Path:
	"""Return the user's Downloads folder, falling back to the home directory."""
	downloads = Path.home() / "Downloads"
	if downloads.exists():
		return downloads
	return Path.home()


@dataclass
class AddonSettings:
	"""Serializable configuration for the GitHub Release Downloader add-on."""

	download_dir: str = field(default_factory=lambda: str(default_download_dir()))
	include_prereleases: bool = False
	open_folder_after_download: bool = True
	favorite_repos: list[str] = field(default_factory=list)
	github_token: str = ""


class SettingsStore:
	"""Loads and saves add-on settings in a JSON file inside NVDA's user config directory."""

	def __init__(self, config_path: Optional[Path] = None) -> None:
		if config_path is None:
			config_path = self._resolve_default_config_path()
		self.config_path = Path(config_path)

	@staticmethod
	def _resolve_default_config_path() -> Path:
		try:
			import globalVars  # type: ignore

			base_dir = Path(globalVars.appArgs.configPath)
		except Exception:
			base_dir = Path.home()
		return base_dir / "githubReleaseDownloader.json"

	def load(self) -> AddonSettings:
		"""Load settings from disk, returning defaults if missing or unreadable."""
		settings = AddonSettings()
		if not self.config_path.exists():
			return settings
		try:
			raw = json.loads(self.config_path.read_text(encoding="utf-8"))
		except (OSError, json.JSONDecodeError, UnicodeDecodeError):
			return settings

		if not isinstance(raw, dict):
			return settings

		download_dir = raw.get("download_dir")
		if isinstance(download_dir, str) and download_dir.strip():
			settings.download_dir = download_dir

		if isinstance(raw.get("include_prereleases"), bool):
			settings.include_prereleases = raw["include_prereleases"]

		if isinstance(raw.get("open_folder_after_download"), bool):
			settings.open_folder_after_download = raw["open_folder_after_download"]

		favorites = raw.get("favorite_repos")
		if isinstance(favorites, list):
			settings.favorite_repos = [r for r in favorites if isinstance(r, str) and r.strip()]

		token = raw.get("github_token")
		if isinstance(token, str):
			settings.github_token = token.strip()

		if "last_repo" in raw or "recent_repos" in raw:
			raw.pop("last_repo", None)
			raw.pop("recent_repos", None)
			try:
				self._write_config(raw)
			except OSError:
				# The add-on can still open with an empty field if the config is read-only.
				pass

		return settings

	def save(self, settings: AddonSettings) -> None:
		"""Persist settings to disk."""
		payload = {
			"download_dir": settings.download_dir,
			"include_prereleases": bool(settings.include_prereleases),
			"open_folder_after_download": bool(settings.open_folder_after_download),
			"favorite_repos": settings.favorite_repos,
			"github_token": settings.github_token,
		}
		self._write_config(payload)

	def _write_config(self, payload: dict) -> None:
		self.config_path.parent.mkdir(parents=True, exist_ok=True)
		temporary = NamedTemporaryFile(
			dir=self.config_path.parent, mode="w", encoding="utf-8", delete=False,
		)
		temporary_path = Path(temporary.name)
		try:
			with temporary:
				json.dump(payload, temporary, indent=2, ensure_ascii=False)
			temporary_path.replace(self.config_path)
		finally:
			temporary_path.unlink(missing_ok=True)

	@staticmethod
	def toggle_favorite_repo(settings: AddonSettings, repo_slug: str) -> bool:
		"""Add or remove repo_slug from favorite_repos. Returns True if now a favorite."""
		cleaned = repo_slug.strip()
		if not cleaned:
			return False
		existing = [r for r in settings.favorite_repos if r.lower() != cleaned.lower()]
		if len(existing) != len(settings.favorite_repos):
			settings.favorite_repos = existing
			return False
		settings.favorite_repos = [cleaned] + settings.favorite_repos
		return True

	@staticmethod
	def favorite_repo_choices(settings: AddonSettings) -> list[str]:
		"""Return unique favorites in saved order."""
		seen: set[str] = set()
		result: list[str] = []
		for item in settings.favorite_repos:
			key = item.lower()
			if key not in seen:
				seen.add(key)
				result.append(item)
		return result
