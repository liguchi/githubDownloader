# -*- coding: utf-8 -*-
"""GitHub Releases API client and download utilities for NVDA GitHub Release Downloader."""

from __future__ import annotations

import json
import os
import re
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional


USER_AGENT = "NVDA-GitHubReleaseDownloader/1.0"
GITHUB_API_BASE = "https://api.github.com"

_OWNER_REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")
_SSH_PATTERN = re.compile(r"^git@github\.com:([^/]+)/([^/]+?)(?:\.git)?/?$", re.IGNORECASE)


class GitHubApiError(Exception):
	"""Raised when a GitHub API request or asset download fails."""

	def __init__(
		self,
		message: str,
		status_code: Optional[int] = None,
		rate_limit_reset: Optional[int] = None,
	) -> None:
		super().__init__(message)
		self.status_code = status_code
		self.rate_limit_reset = rate_limit_reset


class DownloadCancelledError(Exception):
	"""Raised when an in-progress download is cancelled by the user."""


@dataclass
class ReleaseAsset:
	"""Represents a downloadable file attached to a GitHub release."""

	name: str
	download_url: str
	size: Optional[int]
	download_count: int = 0
	content_type: str = ""
	api_url: str = ""
	is_source: bool = False


@dataclass
class GitHubRelease:
	"""Represents a GitHub release and its downloadable assets."""

	tag_name: str
	name: str
	published_at: str
	prerelease: bool
	draft: bool
	body: str
	html_url: str
	author_login: str = ""
	assets: list[ReleaseAsset] = field(default_factory=list)


def parse_repository_input(raw_input: str) -> tuple[str, str]:
	"""Parse a GitHub repository identifier or URL into (owner, repo).

	Accepts formats such as:
	- owner/repo
	- https://github.com/owner/repo
	- https://github.com/owner/repo/releases
	- https://github.com/owner/repo.git
	- github.com/owner/repo
	- git@github.com:owner/repo.git
	"""
	text = (raw_input or "").strip()
	if not text:
		raise ValueError("Repository input cannot be empty.")

	ssh_match = _SSH_PATTERN.match(text)
	if ssh_match:
		owner, repo = ssh_match.group(1), ssh_match.group(2)
		return _validate_owner_repo(owner, repo)

	if "://" not in text and text.lower().startswith("github.com/"):
		text = "https://" + text

	if "://" in text:
		parsed = urllib.parse.urlparse(text)
		host = (parsed.hostname or "").lower()
		if host not in ("github.com", "www.github.com"):
			raise ValueError(f"Unsupported host: {host or 'unknown'}")
		parts = [p for p in parsed.path.split("/") if p]
		if len(parts) < 2:
			raise ValueError("GitHub URL must contain both owner and repository name.")
		owner, repo = parts[0], parts[1]
	else:
		parts = [p for p in text.split("/") if p]
		if len(parts) != 2:
			raise ValueError("Enter a repository as 'owner/repo' or a GitHub URL.")
		owner, repo = parts[0], parts[1]

	if repo.endswith(".git"):
		repo = repo[:-4]

	return _validate_owner_repo(owner, repo)


def _validate_owner_repo(owner: str, repo: str) -> tuple[str, str]:
	if not owner or not repo:
		raise ValueError("Both owner and repository name are required.")
	if owner in (".", "..") or repo in (".", ".."):
		raise ValueError("Invalid repository owner or name.")
	if not _OWNER_REPO_PATTERN.match(owner) or not _OWNER_REPO_PATTERN.match(repo):
		raise ValueError("Repository owner and name contain invalid characters.")
	return owner, repo


def sanitize_filename(filename: str) -> str:
	"""Sanitize a filename so it cannot escape the destination directory."""
	base = Path(filename.replace("\\", "/")).name
	cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip(" .")
	if not cleaned or cleaned in (".", ".."):
		return "download.bin"
	return cleaned


def format_size(num_bytes: Optional[int]) -> str:
	"""Format a byte count into a human-readable string."""
	if num_bytes is None or num_bytes < 0:
		return "Unknown"
	units = ("B", "KB", "MB", "GB", "TB")
	value = float(num_bytes)
	for unit in units:
		if value < 1024.0 or unit == units[-1]:
			if unit == "B":
				return f"{int(value)} B"
			return f"{value:.2f} {unit}"
		value /= 1024.0
	return f"{num_bytes} B"


def _build_headers(token: Optional[str] = None, accept: str = "application/vnd.github+json") -> dict[str, str]:
	headers = {
		"User-Agent": USER_AGENT,
		"Accept": accept,
		"X-GitHub-Api-Version": "2022-11-28",
	}
	cleaned_token = (token or "").strip()
	if cleaned_token:
		headers["Authorization"] = f"Bearer {cleaned_token}"
	return headers


def _create_ssl_context() -> ssl.SSLContext:
	return ssl.create_default_context()


def _extract_rate_limit_reset(headers: object) -> Optional[int]:
	if headers is None or not hasattr(headers, "get"):
		return None
	raw_reset = headers.get("X-RateLimit-Reset")
	if raw_reset is None:
		return None
	try:
		return int(raw_reset)
	except (TypeError, ValueError):
		return None


def _parse_release_item(item: dict) -> GitHubRelease:
	tag_name = str(item.get("tag_name") or "")
	name = str(item.get("name") or tag_name)
	published_at = str(item.get("published_at") or item.get("created_at") or "")
	prerelease = bool(item.get("prerelease", False))
	draft = bool(item.get("draft", False))
	body = str(item.get("body") or "")
	html_url = str(item.get("html_url") or "")
	author = item.get("author") or {}
	author_login = str(author.get("login") or "")

	assets: list[ReleaseAsset] = []
	for asset_data in item.get("assets") or []:
		raw_name = str(asset_data.get("name") or "asset")
		download_url = str(asset_data.get("browser_download_url") or "")
		if not download_url:
			continue
		size_val = asset_data.get("size")
		size_int = int(size_val) if isinstance(size_val, (int, float)) else None
		assets.append(
			ReleaseAsset(
				name=raw_name,
				download_url=download_url,
				size=size_int,
				download_count=int(asset_data.get("download_count") or 0),
				content_type=str(asset_data.get("content_type") or ""),
				api_url=str(asset_data.get("url") or ""),
				is_source=False,
			)
		)

	safe_tag = sanitize_filename(tag_name or "release")
	zipball_url = str(item.get("zipball_url") or "")
	if zipball_url:
		assets.append(
			ReleaseAsset(
				name=f"source-{safe_tag}.zip",
				download_url=zipball_url,
				size=None,
				download_count=0,
				content_type="application/zip",
				api_url=zipball_url,
				is_source=True,
			)
		)
	tarball_url = str(item.get("tarball_url") or "")
	if tarball_url:
		assets.append(
			ReleaseAsset(
				name=f"source-{safe_tag}.tar.gz",
				download_url=tarball_url,
				size=None,
				download_count=0,
				content_type="application/gzip",
				api_url=tarball_url,
				is_source=True,
			)
		)

	return GitHubRelease(
		tag_name=tag_name,
		name=name,
		published_at=published_at,
		prerelease=prerelease,
		draft=draft,
		body=body,
		html_url=html_url,
		author_login=author_login,
		assets=assets,
	)


def fetch_releases(
	owner: str,
	repo: str,
	include_prereleases: bool = False,
	per_page: int = 30,
	token: Optional[str] = None,
	timeout: float = 20.0,
) -> list[GitHubRelease]:
	"""Fetch releases for the given GitHub owner/repo."""
	owner, repo = _validate_owner_repo(owner, repo)
	quoted_owner = urllib.parse.quote(owner, safe="")
	quoted_repo = urllib.parse.quote(repo, safe="")
	url = f"{GITHUB_API_BASE}/repos/{quoted_owner}/{quoted_repo}/releases?per_page={int(per_page)}"

	request = urllib.request.Request(url, headers=_build_headers(token=token))
	try:
		with urllib.request.urlopen(request, timeout=timeout, context=_create_ssl_context()) as response:
			raw_bytes = response.read()
	except urllib.error.HTTPError as exc:
		reset_ts = _extract_rate_limit_reset(exc.headers)
		raise GitHubApiError(
			f"HTTP {exc.code}: {exc.reason}",
			status_code=exc.code,
			rate_limit_reset=reset_ts,
		) from exc
	except urllib.error.URLError as exc:
		raise GitHubApiError(f"Network error: {exc.reason}") from exc
	except TimeoutError as exc:
		raise GitHubApiError("Request timed out while contacting GitHub.") from exc

	try:
		payload = json.loads(raw_bytes.decode("utf-8"))
	except (UnicodeDecodeError, json.JSONDecodeError) as exc:
		raise GitHubApiError("Invalid JSON response received from GitHub.") from exc

	if not isinstance(payload, list):
		raise GitHubApiError("Unexpected response format from GitHub releases API.")

	releases: list[GitHubRelease] = []
	for item in payload:
		if not isinstance(item, dict):
			continue
		release = _parse_release_item(item)
		if release.draft:
			continue
		if not include_prereleases and release.prerelease:
			continue
		releases.append(release)

	return releases


def download_asset(
	asset: ReleaseAsset,
	dest_dir: Path,
	token: Optional[str] = None,
	progress_callback: Optional[Callable[[int, Optional[int]], None]] = None,
	cancel_event: Optional[threading.Event] = None,
	chunk_size: int = 65536,
	timeout: float = 30.0,
) -> Path:
	"""Download a ReleaseAsset into dest_dir safely using a .part temporary file."""
	dest_dir = Path(dest_dir)
	dest_dir.mkdir(parents=True, exist_ok=True)
	safe_name = sanitize_filename(asset.name)
	dest_path = dest_dir / safe_name
	part_path = dest_dir / f"{safe_name}.part"

	cleaned_token = (token or "").strip()
	if cleaned_token and asset.api_url and not asset.is_source:
		target_url = asset.api_url
		headers = _build_headers(token=cleaned_token, accept="application/octet-stream")
	elif cleaned_token and asset.is_source:
		target_url = asset.download_url
		headers = _build_headers(token=cleaned_token, accept="application/vnd.github+json")
	else:
		target_url = asset.download_url
		headers = {"User-Agent": USER_AGENT}

	request = urllib.request.Request(target_url, headers=headers)
	bytes_downloaded = 0
	total_bytes: Optional[int] = asset.size

	try:
		with urllib.request.urlopen(request, timeout=timeout, context=_create_ssl_context()) as response:
			content_length = response.headers.get("Content-Length") if response.headers else None
			if content_length:
				try:
					total_bytes = int(content_length)
				except ValueError:
					pass

			if progress_callback:
				progress_callback(0, total_bytes)

			with open(part_path, "wb") as out_file:
				while True:
					if cancel_event is not None and cancel_event.is_set():
						raise DownloadCancelledError("Download cancelled by user.")
					chunk = response.read(chunk_size)
					if not chunk:
						break
					out_file.write(chunk)
					bytes_downloaded += len(chunk)
					if progress_callback:
						progress_callback(bytes_downloaded, total_bytes)

		os.replace(part_path, dest_path)
		return dest_path

	except DownloadCancelledError:
		_remove_if_exists(part_path)
		raise
	except urllib.error.HTTPError as exc:
		_remove_if_exists(part_path)
		reset_ts = _extract_rate_limit_reset(exc.headers)
		raise GitHubApiError(
			f"HTTP {exc.code}: {exc.reason}",
			status_code=exc.code,
			rate_limit_reset=reset_ts,
		) from exc
	except urllib.error.URLError as exc:
		_remove_if_exists(part_path)
		raise GitHubApiError(f"Network error during download: {exc.reason}") from exc
	except OSError as exc:
		_remove_if_exists(part_path)
		raise GitHubApiError(f"File write error: {exc}") from exc
	except Exception as exc:
		_remove_if_exists(part_path)
		raise GitHubApiError(f"Unexpected download error: {exc}") from exc


def _remove_if_exists(path: Path) -> None:
	try:
		if path.exists():
			path.unlink()
	except OSError:
		pass


def build_share_text(
	repo_slug: str,
	tag_name: str,
	asset_name: str,
	download_url: str,
) -> str:
	"""Format a concise shareable message for a release asset."""
	label = f"{repo_slug} ({tag_name})" if repo_slug and tag_name else (repo_slug or tag_name)
	if label:
		return f"{label} - {asset_name}: {download_url}"
	return f"{asset_name}: {download_url}"


def build_share_urls(
	repo_slug: str,
	tag_name: str,
	asset_name: str,
	download_url: str,
) -> dict[str, str]:
	"""Build URLs for sharing a download link via email, WhatsApp, or Telegram."""
	message = build_share_text(repo_slug, tag_name, asset_name, download_url)
	subject = f"{repo_slug} {tag_name} - {asset_name}".strip()
	encoded_message = urllib.parse.quote(message, safe="")
	encoded_subject = urllib.parse.quote(subject, safe="")
	encoded_url = urllib.parse.quote(download_url, safe="")
	encoded_caption = urllib.parse.quote(f"{repo_slug} ({tag_name}) - {asset_name}".strip(" -()"), safe="")
	return {
		"email": f"mailto:?subject={encoded_subject}&body={encoded_message}",
		"whatsapp": f"https://wa.me/?text={encoded_message}",
		"telegram": f"https://t.me/share/url?url={encoded_url}&text={encoded_caption}",
	}

