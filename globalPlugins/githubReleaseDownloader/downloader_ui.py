# -*- coding: utf-8 -*-
"""Accessible wxPython dialog for browsing and downloading GitHub releases."""

from __future__ import annotations

import datetime
import json
import subprocess
import threading
import webbrowser
from dataclasses import replace
from pathlib import Path
from typing import Optional

import addonHandler
import api
import gui
import languageHandler
import ui
import wx

from .github_api import (
	DownloadCancelledError,
	GitHubApiError,
	GitHubRelease,
	ReleaseAsset,
	build_share_text,
	build_share_urls,
	download_asset,
	fetch_releases,
	format_size,
	parse_repository_input,
	sanitize_filename,
)
from .settings_store import AddonSettings, SettingsStore, default_download_dir

addonHandler.initTranslation()


def _format_published_date(iso_str: str) -> str:
	if not iso_str:
		return ""
	try:
		normalized = iso_str.replace("Z", "+00:00")
		dt = datetime.datetime.fromisoformat(normalized).astimezone()
		return dt.strftime("%Y-%m-%d %H:%M")
	except ValueError:
		return iso_str[:10]


def _format_api_error(err: GitHubApiError) -> str:
	if err.status_code == 404:
		return _("Repository or release not found on GitHub (HTTP 404). Check the owner and repository name.")
	if err.status_code == 401:
		return _("Authentication failed (HTTP 401). Check your GitHub personal access token.")
	if err.status_code in (403, 429):
		if err.rate_limit_reset:
			reset_dt = datetime.datetime.fromtimestamp(err.rate_limit_reset).strftime("%H:%M:%S")
			return _(
				"GitHub API rate limit exceeded (HTTP {code}). Try again after {time} or configure a personal access token."
			).format(code=err.status_code, time=reset_dt)
		return _(
			"Access denied or GitHub API rate limit exceeded (HTTP {code}). Configuring a personal access token may help."
		).format(code=err.status_code)
	return str(err)


def _copy_to_clipboard(text: str) -> bool:
	try:
		if api.copyToClip(text):
			return True
	except Exception:
		pass
	if wx.TheClipboard.Open():
		try:
			wx.TheClipboard.SetData(wx.TextDataObject(text))
			wx.TheClipboard.Flush()
			return True
		finally:
			wx.TheClipboard.Close()
	return False


class ShareLinkDialog(wx.Dialog):
	"""Accessible dialog offering ways to share a release download link."""

	def __init__(
		self,
		parent: wx.Window,
		repo_slug: str,
		tag_name: str,
		asset_name: str,
		download_url: str,
	) -> None:
		super().__init__(
			parent,
			title=_("Share Download Link"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self._share_text = build_share_text(repo_slug, tag_name, asset_name, download_url)
		self._download_url = download_url
		self._share_urls = build_share_urls(repo_slug, tag_name, asset_name, download_url)
		self._build_ui(asset_name)
		self.SetMinSize((520, 290))
		self.Fit()
		self.CentreOnParent()

	def _build_ui(self, asset_name: str) -> None:
		main_sizer = wx.BoxSizer(wx.VERTICAL)

		intro = wx.StaticText(
			self,
			label=_("Choose how you want to share the link for '{name}':").format(name=asset_name),
		)
		main_sizer.Add(intro, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

		msg_label = wx.StaticText(self, label=_("Share &message:"))
		main_sizer.Add(msg_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

		self.preview_ctrl = wx.TextCtrl(
			self,
			value=self._share_text,
			style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_BESTWRAP,
			size=(-1, 70),
		)
		self.preview_ctrl.SetName(_("Share message"))
		main_sizer.Add(self.preview_ctrl, 0, wx.ALL | wx.EXPAND, 10)

		copy_row = wx.BoxSizer(wx.HORIZONTAL)
		copy_msg_btn = wx.Button(self, label=_("&Copy Full Message"))
		copy_msg_btn.Bind(wx.EVT_BUTTON, self._on_copy_message)
		copy_row.Add(copy_msg_btn, 0, wx.RIGHT, 6)

		copy_url_btn = wx.Button(self, label=_("Copy &Link Only"))
		copy_url_btn.Bind(wx.EVT_BUTTON, self._on_copy_url)
		copy_row.Add(copy_url_btn, 0)
		main_sizer.Add(copy_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

		services_row = wx.BoxSizer(wx.HORIZONTAL)
		email_btn = wx.Button(self, label=_("Share via &Email"))
		email_btn.Bind(wx.EVT_BUTTON, lambda evt: self._open_share_target("email"))
		services_row.Add(email_btn, 0, wx.RIGHT, 6)

		whatsapp_btn = wx.Button(self, label=_("Share on &WhatsApp"))
		whatsapp_btn.Bind(wx.EVT_BUTTON, lambda evt: self._open_share_target("whatsapp"))
		services_row.Add(whatsapp_btn, 0, wx.RIGHT, 6)

		telegram_btn = wx.Button(self, label=_("Share on &Telegram"))
		telegram_btn.Bind(wx.EVT_BUTTON, lambda evt: self._open_share_target("telegram"))
		services_row.Add(telegram_btn, 0)
		main_sizer.Add(services_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

		close_row = wx.BoxSizer(wx.HORIZONTAL)
		close_row.AddStretchSpacer()
		close_btn = wx.Button(self, wx.ID_CLOSE, label=_("&Close"))
		close_btn.Bind(wx.EVT_BUTTON, lambda evt: self.EndModal(wx.ID_CLOSE))
		close_row.Add(close_btn, 0)
		main_sizer.Add(close_row, 0, wx.ALL | wx.EXPAND, 10)

		self.SetEscapeId(wx.ID_CLOSE)
		self.SetSizer(main_sizer)
		copy_msg_btn.SetFocus()

	def _on_copy_message(self, event: wx.CommandEvent) -> None:
		if _copy_to_clipboard(self._share_text):
			ui.message(_("Share message copied to clipboard."))
		else:
			gui.messageBox(
				_("Could not copy to the clipboard."),
				_("Clipboard Error"),
				wx.OK | wx.ICON_ERROR,
				parent=self,
			)

	def _on_copy_url(self, event: wx.CommandEvent) -> None:
		if _copy_to_clipboard(self._download_url):
			ui.message(_("Download link copied to clipboard."))
		else:
			gui.messageBox(
				_("Could not copy to the clipboard."),
				_("Clipboard Error"),
				wx.OK | wx.ICON_ERROR,
				parent=self,
			)

	def _open_share_target(self, key: str) -> None:
		url = self._share_urls.get(key)
		if url:
			webbrowser.open(url)
			self.EndModal(wx.ID_OK)


class TokenSettingsDialog(wx.Dialog):
	"""Small accessible dialog to configure an optional GitHub Personal Access Token."""

	def __init__(self, parent: wx.Window, current_token: str) -> None:
		super().__init__(
			parent,
			title=_("GitHub API Token (Optional)"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self._token = current_token
		self._build_ui()
		self.SetMinSize((440, 200))
		self.Fit()
		self.CentreOnParent()

	def _build_ui(self) -> None:
		main_sizer = wx.BoxSizer(wx.VERTICAL)

		info_text = wx.StaticText(
			self,
			label=_(
				"An optional GitHub Personal Access Token increases API rate limits from 60 to 5,000 requests per hour "
				"and allows downloading releases from private repositories."
			),
		)
		info_text.Wrap(420)
		main_sizer.Add(info_text, 0, wx.ALL | wx.EXPAND, 10)

		token_label = wx.StaticText(self, label=_("Personal access &token (leave blank to remove):"))
		main_sizer.Add(token_label, 0, wx.LEFT | wx.RIGHT, 10)

		self.token_ctrl = wx.TextCtrl(self, value=self._token, style=wx.TE_PASSWORD)
		self.token_ctrl.SetName(_("Personal access token"))
		main_sizer.Add(self.token_ctrl, 0, wx.ALL | wx.EXPAND, 10)

		btn_sizer = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
		if btn_sizer:
			main_sizer.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 10)

		self.SetSizer(main_sizer)
		self.token_ctrl.SetFocus()

	def get_token(self) -> str:
		return self.token_ctrl.GetValue().strip()


class GitHubReleaseDownloaderDialog(wx.Dialog):
	"""Main accessible dialog for searching and downloading GitHub releases."""

	def __init__(self, parent: Optional[wx.Window] = None) -> None:
		super().__init__(
			parent,
			title=_("GitHub Release Downloader"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.MAXIMIZE_BOX | wx.MINIMIZE_BOX,
		)
		self.store = SettingsStore()
		self.settings: AddonSettings = self.store.load()
		self.releases: list[GitHubRelease] = []
		self.current_assets: list[ReleaseAsset] = []
		self.current_repo_slug: str = ""
		self._is_fetching = False
		self._is_downloading = False
		self._cancel_event: Optional[threading.Event] = None
		self._last_percent_reported = -1

		self._build_ui()
		self._load_initial_state()
		self.SetMinSize((760, 620))
		self.SetSize((820, 680))
		self.CentreOnScreen()

	def _build_ui(self) -> None:
		panel = wx.Panel(self)
		root_sizer = wx.BoxSizer(wx.VERTICAL)

		# Repository section
		repo_label = wx.StaticText(
			panel,
			label=_("&Repository (owner/repo or GitHub URL):"),
		)
		root_sizer.Add(repo_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

		repo_row = wx.BoxSizer(wx.HORIZONTAL)
		self.repo_ctrl = wx.TextCtrl(
			panel,
			style=wx.TE_PROCESS_ENTER,
		)
		self.repo_ctrl.SetName(_("GitHub repository"))
		self.repo_ctrl.Bind(wx.EVT_TEXT_ENTER, self._on_search)
		self.repo_ctrl.Bind(wx.EVT_TEXT, self._on_repo_text_changed)
		repo_row.Add(self.repo_ctrl, 1, wx.RIGHT | wx.ALIGN_CENTER_VERTICAL, 6)

		self.search_btn = wx.Button(panel, label=_("&Search Releases"))
		self.search_btn.Bind(wx.EVT_BUTTON, self._on_search)
		repo_row.Add(self.search_btn, 0, wx.RIGHT, 6)

		self.favorite_btn = wx.Button(panel, label=_("Save &Favorite"))
		self.favorite_btn.Bind(wx.EVT_BUTTON, self._on_toggle_favorite)
		repo_row.Add(self.favorite_btn, 0, wx.RIGHT, 6)

		self.open_favorites_btn = wx.Button(panel, label=_("Open Fa&vorites..."))
		self.open_favorites_btn.Bind(wx.EVT_BUTTON, self._on_open_favorites)
		repo_row.Add(self.open_favorites_btn, 0, wx.RIGHT, 6)

		self.clear_repo_btn = wx.Button(panel, label=_("Clear Repositor&y"))
		self.clear_repo_btn.Bind(wx.EVT_BUTTON, self._on_clear_repo)
		repo_row.Add(self.clear_repo_btn, 0)

		root_sizer.Add(repo_row, 0, wx.LEFT | wx.RIGHT | wx.TOP | wx.EXPAND, 10)

		# Search options row
		options_row = wx.BoxSizer(wx.HORIZONTAL)
		self.prerelease_cb = wx.CheckBox(panel, label=_("Include &pre-releases"))
		self.prerelease_cb.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
		options_row.Add(self.prerelease_cb, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)

		options_row.AddStretchSpacer()

		self.token_btn = wx.Button(panel, label=_("API &Token..."))
		self.token_btn.Bind(wx.EVT_BUTTON, self._on_configure_token)
		options_row.Add(self.token_btn, 0)

		root_sizer.Add(options_row, 0, wx.LEFT | wx.RIGHT | wx.TOP | wx.EXPAND, 10)

		# Releases list
		releases_label = wx.StaticText(panel, label=_("Available re&leases:"))
		root_sizer.Add(releases_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

		self.releases_list = wx.ListCtrl(
			panel,
			style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.BORDER_SUNKEN,
		)
		self.releases_list.SetName(_("Available releases"))
		self.releases_list.InsertColumn(0, _("Tag"), width=130)
		self.releases_list.InsertColumn(1, _("Name"), width=260)
		self.releases_list.InsertColumn(2, _("Type"), width=110)
		self.releases_list.InsertColumn(3, _("Published"), width=150)
		self.releases_list.InsertColumn(4, _("Files"), width=70)
		self.releases_list.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_release_selected)
		self.releases_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self._on_release_activated)
		root_sizer.Add(self.releases_list, 1, wx.LEFT | wx.RIGHT | wx.TOP | wx.EXPAND, 10)

		# Release notes header + Open in browser
		notes_header = wx.BoxSizer(wx.HORIZONTAL)
		notes_label = wx.StaticText(panel, label=_("Release &notes:"))
		notes_header.Add(notes_label, 0, wx.ALIGN_CENTER_VERTICAL)
		notes_header.AddStretchSpacer()
		self.open_web_btn = wx.Button(panel, label=_("Open Release &Page"))
		self.open_web_btn.Enable(False)
		self.open_web_btn.Bind(wx.EVT_BUTTON, self._on_open_release_page)
		notes_header.Add(self.open_web_btn, 0)
		root_sizer.Add(notes_header, 0, wx.LEFT | wx.RIGHT | wx.TOP | wx.EXPAND, 10)

		self.notes_ctrl = wx.TextCtrl(
			panel,
			style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_BESTWRAP,
			size=(-1, 105),
		)
		self.notes_ctrl.SetName(_("Release notes"))
		root_sizer.Add(self.notes_ctrl, 0, wx.LEFT | wx.RIGHT | wx.TOP | wx.EXPAND, 10)

		# Assets list
		assets_label = wx.StaticText(panel, label=_("&Downloadable files (assets):"))
		root_sizer.Add(assets_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

		self.assets_list = wx.ListCtrl(
			panel,
			style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.BORDER_SUNKEN,
		)
		self.assets_list.SetName(_("Downloadable files"))
		self.assets_list.InsertColumn(0, _("File Name"), width=420)
		self.assets_list.InsertColumn(1, _("Size"), width=120)
		self.assets_list.InsertColumn(2, _("Downloads"), width=100)
		self.assets_list.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_asset_selected)
		self.assets_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self._on_open_asset_menu)
		self.assets_list.Bind(wx.EVT_CONTEXT_MENU, self._on_open_asset_menu)
		root_sizer.Add(self.assets_list, 1, wx.LEFT | wx.RIGHT | wx.TOP | wx.EXPAND, 10)

		# Destination folder row
		dest_label = wx.StaticText(panel, label=_("Destination &folder:"))
		root_sizer.Add(dest_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

		dest_row = wx.BoxSizer(wx.HORIZONTAL)
		self.dest_ctrl = wx.TextCtrl(panel)
		self.dest_ctrl.SetName(_("Destination folder"))
		dest_row.Add(self.dest_ctrl, 1, wx.RIGHT | wx.ALIGN_CENTER_VERTICAL, 6)

		self.browse_btn = wx.Button(panel, label=_("&Browse..."))
		self.browse_btn.Bind(wx.EVT_BUTTON, self._on_browse_folder)
		dest_row.Add(self.browse_btn, 0, wx.RIGHT, 6)

		self.open_folder_cb = wx.CheckBox(panel, label=_("&Open folder after download"))
		self.open_folder_cb.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
		dest_row.Add(self.open_folder_cb, 0, wx.ALIGN_CENTER_VERTICAL)

		root_sizer.Add(dest_row, 0, wx.LEFT | wx.RIGHT | wx.TOP | wx.EXPAND, 10)

		# Status and progress bar
		self.status_label = wx.StaticText(panel, label=_("Ready. Enter a GitHub repository and press Search Releases."))
		root_sizer.Add(self.status_label, 0, wx.LEFT | wx.RIGHT | wx.TOP | wx.EXPAND, 10)

		self.progress_gauge = wx.Gauge(panel, range=100, style=wx.GA_HORIZONTAL)
		self.progress_gauge.SetName(_("Download progress"))
		root_sizer.Add(self.progress_gauge, 0, wx.LEFT | wx.RIGHT | wx.TOP | wx.EXPAND, 10)

		# Bottom action buttons
		action_row = wx.BoxSizer(wx.HORIZONTAL)
		self.download_btn = wx.Button(panel, label=_("Download &Options..."))
		self.download_btn.Enable(False)
		self.download_btn.Bind(wx.EVT_BUTTON, self._on_open_asset_menu)
		action_row.Add(self.download_btn, 0, wx.RIGHT, 6)

		self.cancel_btn = wx.Button(panel, label=_("C&ancel Download"))
		self.cancel_btn.Enable(False)
		self.cancel_btn.Bind(wx.EVT_BUTTON, self._on_cancel_download)
		action_row.Add(self.cancel_btn, 0, wx.RIGHT, 6)

		self.open_folder_btn = wx.Button(panel, label=_("Open &Folder"))
		self.open_folder_btn.Bind(wx.EVT_BUTTON, self._on_open_dest_folder)
		action_row.Add(self.open_folder_btn, 0)

		action_row.AddStretchSpacer()

		manual_btn = wx.Button(panel, label=_("User &Manual"))
		manual_btn.Bind(wx.EVT_BUTTON, self._on_open_manual)
		action_row.Add(manual_btn, 0, wx.RIGHT, 6)

		self.close_btn = wx.Button(panel, wx.ID_CLOSE, label=_("&Close"))
		self.close_btn.Bind(wx.EVT_BUTTON, self._on_close_button)
		action_row.Add(self.close_btn, 0)

		root_sizer.Add(action_row, 0, wx.ALL | wx.EXPAND, 10)

		panel.SetSizer(root_sizer)
		outer = wx.BoxSizer(wx.VERTICAL)
		outer.Add(panel, 1, wx.EXPAND)
		self.SetSizer(outer)

		self.Bind(wx.EVT_CLOSE, self._on_window_close)
		self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)

	def _load_initial_state(self) -> None:
		self.prerelease_cb.SetValue(self.settings.include_prereleases)
		self.open_folder_cb.SetValue(self.settings.open_folder_after_download)
		self.dest_ctrl.SetValue(self.settings.download_dir or str(default_download_dir()))
		self._update_favorite_button_label()
		self.repo_ctrl.SetFocus()

	def _update_favorite_button_label(self) -> None:
		raw = self.repo_ctrl.GetValue().strip()
		is_fav = False
		try:
			owner, repo = parse_repository_input(raw)
			slug = f"{owner}/{repo}".lower()
			is_fav = any(item.lower() == slug for item in self.settings.favorite_repos)
		except ValueError:
			pass
		if is_fav:
			self.favorite_btn.SetLabel(_("Remove &Favorite"))
		else:
			self.favorite_btn.SetLabel(_("Save &Favorite"))

	def _on_repo_text_changed(self, event: wx.CommandEvent) -> None:
		self._update_favorite_button_label()
		event.Skip()

	def _on_option_changed(self, event: wx.CommandEvent) -> None:
		self.settings.include_prereleases = self.prerelease_cb.GetValue()
		self.settings.open_folder_after_download = self.open_folder_cb.GetValue()
		self.store.save(self.settings)
		event.Skip()

	def _on_open_favorites(self, event: wx.CommandEvent) -> None:
		dlg = wx.Dialog(self, title=_("Favorite Repositories"), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		layout = wx.BoxSizer(wx.VERTICAL)
		label = _("Choose a repository to put in the search field.")
		layout.Add(wx.StaticText(dlg, label=label), 0, wx.ALL, 8)
		repos = wx.ListBox(dlg, size=(420, 180))
		repos.SetName(_("Favorite Repositories"))
		layout.Add(repos, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		choose = wx.Button(dlg, wx.ID_OK, label=_("&Use Repository"))
		import_btn = wx.Button(dlg, label=_("&Import Favorites..."))
		export_btn = wx.Button(dlg, label=_("&Export Favorites..."))
		cancel = wx.Button(dlg, wx.ID_CANCEL)
		for button in (choose, import_btn, export_btn, cancel):
			buttons.Add(button, 0, wx.RIGHT, 6)
		layout.Add(buttons, 0, wx.ALL, 8)
		dlg.SetSizerAndFit(layout)

		def refresh() -> None:
			favorites = self.store.favorite_repo_choices(self.settings)
			repos.Set(favorites)
			choose.Enable(bool(favorites))
			export_btn.Enable(bool(favorites))
			if favorites:
				repos.SetSelection(0)

		def import_favorites(event: wx.CommandEvent) -> None:
			if self._transfer_favorites(dlg, importing=True):
				refresh()

		import_btn.Bind(wx.EVT_BUTTON, import_favorites)
		export_btn.Bind(wx.EVT_BUTTON, lambda event: self._transfer_favorites(dlg, importing=False))
		repos.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: dlg.EndModal(wx.ID_OK))
		choose.SetDefault()
		refresh()
		(repos if choose.IsEnabled() else import_btn).SetFocus()
		selected = ""
		try:
			if dlg.ShowModal() == wx.ID_OK:
				selected = repos.GetStringSelection()
		finally:
			dlg.Destroy()
		if selected:
			self.repo_ctrl.SetValue(selected)
			self.repo_ctrl.SetFocus()

	def _transfer_favorites(self, parent: wx.Window, *, importing: bool) -> bool:
		title = _("Import Favorites") if importing else _("Export Favorites")
		style = wx.FD_OPEN | wx.FD_FILE_MUST_EXIST if importing else wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT
		with wx.FileDialog(
			parent, title, defaultFile="" if importing else "github-favorites.json",
			wildcard=_("JSON files (*.json)|*.json"), style=style,
		) as dlg:
			if dlg.ShowModal() != wx.ID_OK:
				return False
			path = Path(dlg.GetPath())

		favorites = self.store.favorite_repo_choices(self.settings)
		try:
			if importing:
				count = self._import_favorites(path, favorites)
				message = _("Favorites added: {count}.").format(count=count)
			else:
				path.write_text(json.dumps(favorites, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
				message = _("Favorites exported: {count}.").format(count=len(favorites))
		except ValueError:
			message = _("The file must contain a JSON list of valid GitHub repositories.")
			gui.messageBox(message, title, wx.OK | wx.ICON_ERROR, parent=parent)
			return False
		except OSError as exc:
			gui.messageBox(str(exc), title, wx.OK | wx.ICON_ERROR, parent=parent)
			return False

		ui.message(message)
		return True

	def _import_favorites(self, path: Path, favorites: list[str]) -> int:
		payload = json.loads(path.read_text(encoding="utf-8-sig"))
		if not isinstance(payload, list) or any(not isinstance(item, str) for item in payload):
			raise ValueError("Expected a JSON list of repository strings")
		seen = {item.lower() for item in favorites}
		additions = []
		for item in payload:
			owner, repo = parse_repository_input(item)
			slug = f"{owner}/{repo}"
			if slug.lower() not in seen:
				additions.append(slug)
				seen.add(slug.lower())
		if additions:
			settings = replace(self.settings, favorite_repos=self.settings.favorite_repos + additions)
			self.store.save(settings)
			self.settings = settings
			self._update_favorite_button_label()
		return len(additions)

	def _on_open_manual(self, event: wx.CommandEvent) -> None:
		language = languageHandler.getLanguage().replace("-", "_").split("_", 1)[0]
		doc_root = Path(__file__).resolve().parents[2] / "doc"
		manual = doc_root / ("es" if language == "es" else "en") / "readme.html"
		webbrowser.open(manual.as_uri())

	def _on_clear_repo(self, event: wx.CommandEvent) -> None:
		self.repo_ctrl.SetValue("")
		self.repo_ctrl.SetFocus()

	def _on_toggle_favorite(self, event: wx.CommandEvent) -> None:
		raw = self.repo_ctrl.GetValue().strip()
		try:
			owner, repo = parse_repository_input(raw)
		except ValueError as exc:
			gui.messageBox(
				_("Enter a valid repository before saving it as a favorite: {error}").format(error=exc),
				_("Invalid Repository"),
				wx.OK | wx.ICON_WARNING,
				parent=self,
			)
			self.repo_ctrl.SetFocus()
			return

		slug = f"{owner}/{repo}"
		added = self.store.toggle_favorite_repo(self.settings, slug)
		self.repo_ctrl.SetValue(slug)
		self.store.save(self.settings)
		self._update_favorite_button_label()
		if added:
			ui.message(_("{repo} saved to favorites.").format(repo=slug))
		else:
			ui.message(_("{repo} removed from favorites.").format(repo=slug))

	def _on_configure_token(self, event: wx.CommandEvent) -> None:
		dlg = TokenSettingsDialog(self, self.settings.github_token)
		try:
			if dlg.ShowModal() == wx.ID_OK:
				self.settings.github_token = dlg.get_token()
				self.store.save(self.settings)
				if self.settings.github_token:
					ui.message(_("GitHub API token saved."))
				else:
					ui.message(_("GitHub API token cleared."))
		finally:
			dlg.Destroy()

	def _on_search(self, event: wx.CommandEvent) -> None:
		if self._is_fetching:
			return
		raw_input = self.repo_ctrl.GetValue().strip()
		try:
			owner, repo = parse_repository_input(raw_input)
		except ValueError as exc:
			gui.messageBox(
				_("Invalid repository format: {error}").format(error=exc),
				_("Invalid Repository"),
				wx.OK | wx.ICON_WARNING,
				parent=self,
			)
			self.repo_ctrl.SetValue("")
			self.repo_ctrl.SetFocus()
			return

		slug = f"{owner}/{repo}"
		self.repo_ctrl.SetValue(slug)
		self.settings.include_prereleases = self.prerelease_cb.GetValue()
		self._update_favorite_button_label()

		self._is_fetching = True
		self.search_btn.Enable(False)
		self.download_btn.Enable(False)
		self.open_web_btn.Enable(False)
		self.releases_list.DeleteAllItems()
		self.assets_list.DeleteAllItems()
		self.notes_ctrl.SetValue("")
		self.releases = []
		self.current_assets = []
		status_msg = _("Searching releases for {repo}...").format(repo=slug)
		self.status_label.SetLabel(status_msg)
		ui.message(status_msg)

		include_prereleases = self.prerelease_cb.GetValue()
		token = self.settings.github_token

		thread = threading.Thread(
			target=self._fetch_releases_worker,
			args=(owner, repo, include_prereleases, token),
			daemon=True,
		)
		thread.start()

	def _fetch_releases_worker(
		self,
		owner: str,
		repo: str,
		include_prereleases: bool,
		token: str,
	) -> None:
		try:
			releases = fetch_releases(
				owner=owner,
				repo=repo,
				include_prereleases=include_prereleases,
				token=token or None,
			)
			wx.CallAfter(self._on_fetch_success, f"{owner}/{repo}", releases)
		except GitHubApiError as exc:
			wx.CallAfter(
				self._on_fetch_error,
				_format_api_error(exc),
				f"{owner}/{repo}" if exc.status_code == 404 else None,
			)
		except Exception as exc:
			wx.CallAfter(self._on_fetch_error, str(exc))

	def _on_fetch_success(self, repo_slug: str, releases: list[GitHubRelease]) -> None:
		if not self:
			return
		self._is_fetching = False
		self.search_btn.Enable(True)
		self.releases = releases
		self.current_repo_slug = repo_slug

		if not releases:
			msg = _("No releases found for {repo}.").format(repo=repo_slug)
			self.status_label.SetLabel(msg)
			ui.message(msg)
			return

		for idx, rel in enumerate(releases):
			row_index = self.releases_list.InsertItem(idx, rel.tag_name or "-")
			self.releases_list.SetItem(row_index, 1, rel.name or rel.tag_name or "-")
			rel_type = _("Pre-release") if rel.prerelease else _("Stable")
			self.releases_list.SetItem(row_index, 2, rel_type)
			self.releases_list.SetItem(row_index, 3, _format_published_date(rel.published_at))
			asset_count = len([a for a in rel.assets if not a.is_source])
			self.releases_list.SetItem(row_index, 4, str(asset_count))

		self.releases_list.Select(0)
		self.releases_list.Focus(0)
		self.releases_list.SetFocus()

		msg = _("Found {count} releases for {repo}.").format(count=len(releases), repo=repo_slug)
		self.status_label.SetLabel(msg)
		ui.message(msg)

	def _on_fetch_error(self, error_message: str, missing_repo: Optional[str] = None) -> None:
		if not self:
			return
		self._is_fetching = False
		self.search_btn.Enable(True)
		clear_repo = missing_repo is not None and self.repo_ctrl.GetValue() == missing_repo
		if clear_repo:
			self.repo_ctrl.SetValue("")
		self.status_label.SetLabel(error_message)
		gui.messageBox(error_message, _("GitHub Error"), wx.OK | wx.ICON_ERROR, parent=self)
		if clear_repo:
			self.repo_ctrl.SetFocus()

	def _on_release_selected(self, event: wx.ListEvent) -> None:
		index = event.GetIndex()
		if index < 0 or index >= len(self.releases):
			return
		release = self.releases[index]
		self.open_web_btn.Enable(bool(release.html_url))

		header_parts = []
		if release.name:
			header_parts.append(release.name)
		if release.author_login:
			header_parts.append(_("Author: {author}").format(author=release.author_login))
		if release.published_at:
			header_parts.append(_("Published: {date}").format(date=_format_published_date(release.published_at)))
		body_text = release.body.strip() if release.body else _("No release notes provided.")
		notes = "\n".join(header_parts) + ("\n\n" + body_text if header_parts else body_text)
		self.notes_ctrl.SetValue(notes)

		self.assets_list.DeleteAllItems()
		self.current_assets = list(release.assets)
		for idx, asset in enumerate(self.current_assets):
			display_name = asset.name
			if asset.is_source:
				display_name = _("{name} (Source archive)").format(name=asset.name)
			row_idx = self.assets_list.InsertItem(idx, display_name)
			size_label = format_size(asset.size) if asset.size is not None else _("Unknown")
			self.assets_list.SetItem(row_idx, 1, size_label)
			downloads_label = "-" if asset.is_source else str(asset.download_count)
			self.assets_list.SetItem(row_idx, 2, downloads_label)

		if self.current_assets:
			self.assets_list.Select(0)
			self.download_btn.Enable(True)
		else:
			self.download_btn.Enable(False)

	def _on_release_activated(self, event: wx.ListEvent) -> None:
		if self.current_assets:
			self.assets_list.SetFocus()

	def _on_asset_selected(self, event: wx.ListEvent) -> None:
		has_sel = self.assets_list.GetFirstSelected() != -1
		self.download_btn.Enable(has_sel)

	def _on_open_release_page(self, event: wx.CommandEvent) -> None:
		sel = self.releases_list.GetFirstSelected()
		if sel < 0 or sel >= len(self.releases):
			return
		url = self.releases[sel].html_url
		if url:
			webbrowser.open(url)

	def _on_browse_folder(self, event: wx.CommandEvent) -> None:
		current_dir = self.dest_ctrl.GetValue().strip() or str(default_download_dir())
		dlg = wx.DirDialog(
			self,
			_("Select download folder"),
			defaultPath=current_dir,
			style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST,
		)
		try:
			if dlg.ShowModal() == wx.ID_OK:
				chosen = dlg.GetPath()
				self.dest_ctrl.SetValue(chosen)
				self.settings.download_dir = chosen
				self.store.save(self.settings)
		finally:
			dlg.Destroy()

	def _on_open_dest_folder(self, event: wx.CommandEvent) -> None:
		dest_dir = Path(self.dest_ctrl.GetValue().strip() or str(default_download_dir()))
		try:
			dest_dir.mkdir(parents=True, exist_ok=True)
			subprocess.Popen(["explorer", str(dest_dir)])
		except OSError as exc:
			gui.messageBox(
				_("Could not open folder: {error}").format(error=exc),
				_("Folder Error"),
				wx.OK | wx.ICON_ERROR,
				parent=self,
			)

	def _get_selected_release_and_asset(self) -> Optional[tuple[GitHubRelease, ReleaseAsset]]:
		rel_idx = self.releases_list.GetFirstSelected()
		asset_idx = self.assets_list.GetFirstSelected()
		if asset_idx < 0 or asset_idx >= len(self.current_assets):
			gui.messageBox(
				_("Select a file from the list first."),
				_("No File Selected"),
				wx.OK | wx.ICON_INFORMATION,
				parent=self,
			)
			return None
		release = self.releases[rel_idx] if 0 <= rel_idx < len(self.releases) else GitHubRelease(
			tag_name="",
			name="",
			published_at="",
			prerelease=False,
			draft=False,
			body="",
			html_url="",
		)
		return release, self.current_assets[asset_idx]

	def _on_open_asset_menu(self, event: wx.Event) -> None:
		selected = self._get_selected_release_and_asset()
		if selected is None:
			return
		release, asset = selected

		menu = wx.Menu()
		item_download = menu.Append(wx.ID_ANY, _("&1. Download file"))
		item_copy = menu.Append(wx.ID_ANY, _("&2. Copy download link to clipboard"))
		item_share = menu.Append(wx.ID_ANY, _("&3. Share link..."))
		item_browser = menu.Append(wx.ID_ANY, _("&4. Download file using browser"))

		if self._is_downloading:
			item_download.Enable(False)

		menu.Bind(wx.EVT_MENU, lambda evt: self._start_asset_download(asset), item_download)
		menu.Bind(wx.EVT_MENU, lambda evt: self._copy_asset_url(asset), item_copy)
		menu.Bind(wx.EVT_MENU, lambda evt: self._share_asset_url(release, asset), item_share)
		menu.Bind(wx.EVT_MENU, lambda evt: self._download_asset_in_browser(asset), item_browser)

		self.PopupMenu(menu)
		menu.Destroy()

	def _copy_asset_url(self, asset: ReleaseAsset) -> None:
		if _copy_to_clipboard(asset.download_url):
			msg = _("Download link copied to clipboard: {name}").format(name=asset.name)
			self.status_label.SetLabel(msg)
			ui.message(msg)
		else:
			gui.messageBox(
				_("Could not copy the download link to the clipboard."),
				_("Clipboard Error"),
				wx.OK | wx.ICON_ERROR,
				parent=self,
			)

	def _share_asset_url(self, release: GitHubRelease, asset: ReleaseAsset) -> None:
		dlg = ShareLinkDialog(
			self,
			repo_slug=self.current_repo_slug,
			tag_name=release.tag_name,
			asset_name=asset.name,
			download_url=asset.download_url,
		)
		try:
			dlg.ShowModal()
		finally:
			dlg.Destroy()

	def _download_asset_in_browser(self, asset: ReleaseAsset) -> None:
		if not asset.download_url:
			return
		webbrowser.open(asset.download_url)
		msg = _("Opening download in browser: {name}").format(name=asset.name)
		self.status_label.SetLabel(msg)
		ui.message(msg)

	def _on_download(self, event: wx.Event) -> None:
		selected = self._get_selected_release_and_asset()
		if selected is None:
			return
		_, asset = selected
		self._start_asset_download(asset)

	def _start_asset_download(self, asset: ReleaseAsset) -> None:
		if self._is_downloading:
			return

		dest_text = self.dest_ctrl.GetValue().strip()
		if not dest_text:
			dest_dir = default_download_dir()
			self.dest_ctrl.SetValue(str(dest_dir))
		else:
			dest_dir = Path(dest_text)

		self.settings.download_dir = str(dest_dir)
		self.settings.open_folder_after_download = self.open_folder_cb.GetValue()
		self.store.save(self.settings)

		target_file = dest_dir / sanitize_filename(asset.name)
		if target_file.exists():
			answer = gui.messageBox(
				_("The file '{name}' already exists in '{folder}'. Overwrite it?").format(
					name=target_file.name,
					folder=str(dest_dir),
				),
				_("Confirm Overwrite"),
				wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
				parent=self,
			)
			if answer != wx.YES:
				return

		self._is_downloading = True
		self._last_percent_reported = -1
		self._cancel_event = threading.Event()
		self.search_btn.Enable(False)
		self.cancel_btn.Enable(True)
		self.progress_gauge.SetValue(0)

		msg = _("Downloading {name}...").format(name=asset.name)
		self.status_label.SetLabel(msg)
		ui.message(msg)

		token = self.settings.github_token
		thread = threading.Thread(
			target=self._download_worker,
			args=(asset, dest_dir, token, self._cancel_event),
			daemon=True,
		)
		thread.start()

	def _download_worker(
		self,
		asset: ReleaseAsset,
		dest_dir: Path,
		token: str,
		cancel_event: threading.Event,
	) -> None:
		def on_progress(downloaded: int, total: Optional[int]) -> None:
			wx.CallAfter(self._on_download_progress, asset.name, downloaded, total)

		try:
			saved_path = download_asset(
				asset=asset,
				dest_dir=dest_dir,
				token=token or None,
				progress_callback=on_progress,
				cancel_event=cancel_event,
			)
			wx.CallAfter(self._on_download_complete, saved_path)
		except DownloadCancelledError:
			wx.CallAfter(self._on_download_cancelled, asset.name)
		except GitHubApiError as exc:
			wx.CallAfter(self._on_download_error, _format_api_error(exc))
		except Exception as exc:
			wx.CallAfter(self._on_download_error, str(exc))

	def _on_download_progress(
		self,
		filename: str,
		downloaded: int,
		total: Optional[int],
	) -> None:
		if not self or not self._is_downloading:
			return
		if total and total > 0:
			percent = min(100, int((downloaded * 100) / total))
			if percent != self._last_percent_reported:
				self._last_percent_reported = percent
				self.progress_gauge.SetValue(percent)
				self.status_label.SetLabel(
					_("Downloading {name}: {downloaded} of {total} ({percent}%)").format(
						name=filename,
						downloaded=format_size(downloaded),
						total=format_size(total),
						percent=percent,
					)
				)
		else:
			self.progress_gauge.Pulse()
			self.status_label.SetLabel(
				_("Downloading {name}: {downloaded}").format(
					name=filename,
					downloaded=format_size(downloaded),
				)
			)

	def _on_download_complete(self, saved_path: Path) -> None:
		if not self:
			return
		self._is_downloading = False
		self._cancel_event = None
		self.progress_gauge.SetValue(100)
		self.cancel_btn.Enable(False)
		self.search_btn.Enable(True)
		self.download_btn.Enable(self.assets_list.GetFirstSelected() != -1)

		msg = _("Download complete: {path}").format(path=str(saved_path))
		self.status_label.SetLabel(msg)
		ui.message(_("Download complete: {name}").format(name=saved_path.name))

		if self.open_folder_cb.GetValue():
			try:
				subprocess.Popen(["explorer", f"/select,{saved_path}"])
			except OSError:
				pass

	def _on_download_cancelled(self, filename: str) -> None:
		if not self:
			return
		self._is_downloading = False
		self._cancel_event = None
		self.progress_gauge.SetValue(0)
		self.cancel_btn.Enable(False)
		self.search_btn.Enable(True)
		self.download_btn.Enable(self.assets_list.GetFirstSelected() != -1)
		msg = _("Download cancelled: {name}").format(name=filename)
		self.status_label.SetLabel(msg)
		ui.message(msg)

	def _on_download_error(self, error_message: str) -> None:
		if not self:
			return
		self._is_downloading = False
		self._cancel_event = None
		self.progress_gauge.SetValue(0)
		self.cancel_btn.Enable(False)
		self.search_btn.Enable(True)
		self.download_btn.Enable(self.assets_list.GetFirstSelected() != -1)
		self.status_label.SetLabel(error_message)
		gui.messageBox(error_message, _("Download Error"), wx.OK | wx.ICON_ERROR, parent=self)

	def _on_cancel_download(self, event: wx.CommandEvent) -> None:
		if self._cancel_event is not None:
			self._cancel_event.set()
			self.cancel_btn.Enable(False)
			self.status_label.SetLabel(_("Cancelling download..."))

	def _on_char_hook(self, event: wx.KeyEvent) -> None:
		focus = wx.Window.FindFocus()
		if event.GetKeyCode() == wx.WXK_ESCAPE and focus and wx.GetTopLevelParent(focus) is self:
			self.Close()
			return
		event.Skip()

	def _on_close_button(self, event: wx.CommandEvent) -> None:
		self.Close()

	def _on_window_close(self, event: wx.CloseEvent) -> None:
		if self._is_downloading and event.CanVeto():
			answer = gui.messageBox(
				_("A download is currently in progress. Cancel it and close?"),
				_("Download in Progress"),
				wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
				parent=self,
			)
			if answer != wx.YES:
				event.Veto()
				return
			if self._cancel_event is not None:
				self._cancel_event.set()

		self.settings.include_prereleases = self.prerelease_cb.GetValue()
		self.settings.open_folder_after_download = self.open_folder_cb.GetValue()
		dest_text = self.dest_ctrl.GetValue().strip()
		if dest_text:
			self.settings.download_dir = dest_text
		self.store.save(self.settings)
		self.Destroy()
