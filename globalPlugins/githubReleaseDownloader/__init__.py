# -*- coding: utf-8 -*-
"""NVDA Global Plugin entry point for GitHub Release Downloader."""

from __future__ import annotations

from typing import Optional

import addonHandler
import globalPluginHandler
import gui
import wx
from scriptHandler import script

from .downloader_ui import GitHubReleaseDownloaderDialog

addonHandler.initTranslation()


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	"""Adds a Tools menu item and NVDA shortcut to download GitHub releases."""

	scriptCategory = _("GitHub Release Downloader")

	def __init__(self) -> None:
		super().__init__()
		self._dialog: Optional[GitHubReleaseDownloaderDialog] = None
		self._menu_item: Optional[wx.MenuItem] = None
		wx.CallAfter(self._create_menu_item)

	def _create_menu_item(self) -> None:
		try:
			tools_menu = gui.mainFrame.sysTrayIcon.toolsMenu
			self._menu_item = tools_menu.Append(
				wx.ID_ANY,
				_("&GitHub Release Downloader..."),
				_("Browse and download releases from GitHub repositories"),
			)
			gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self._on_menu_open, self._menu_item)
		except Exception:
			self._menu_item = None

	def _on_menu_open(self, event: wx.CommandEvent) -> None:
		self._show_dialog()

	def _show_dialog(self) -> None:
		if self._dialog is not None:
			try:
				if self._dialog.IsShown():
					self._dialog.Raise()
					self._dialog.SetFocus()
					return
			except RuntimeError:
				self._dialog = None

		self._dialog = GitHubReleaseDownloaderDialog(gui.mainFrame)
		self._dialog.Bind(wx.EVT_WINDOW_DESTROY, self._on_dialog_destroyed)
		self._dialog.Show()
		self._dialog.Raise()

	def _on_dialog_destroyed(self, event: wx.WindowDestroyEvent) -> None:
		if event.GetEventObject() is self._dialog:
			self._dialog = None
		event.Skip()

	@script(
		description=_("Opens the GitHub Release Downloader window."),
		gesture="kb:NVDA+alt+g",
	)
	def script_openDownloader(self, gesture) -> None:
		wx.CallAfter(self._show_dialog)

	def terminate(self) -> None:
		if self._dialog is not None:
			try:
				self._dialog.Destroy()
			except RuntimeError:
				pass
			self._dialog = None

		if self._menu_item is not None:
			try:
				gui.mainFrame.sysTrayIcon.toolsMenu.Remove(self._menu_item)
			except Exception:
				pass
			self._menu_item = None

		super().terminate()
