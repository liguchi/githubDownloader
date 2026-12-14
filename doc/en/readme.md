# GitHub Release Downloader

An NVDA add-on to browse and download the latest releases and assets from any GitHub repository.

## Features

- Search releases by `owner/repo` (e.g., `nvaccess/nvda`) or by pasting a GitHub URL.
- Save and open favorite repositories.
- Optionally include pre-releases.
- Read release notes, publication date, author, and open the release page in your web browser.
- Open a 4-option action menu for any selected release file (`Enter`, context menu, or **Download Options...**):
  1. Download the file directly with progress feedback and cancellation support.
  2. Copy the download link to the clipboard.
  3. Share the download link (copy formatted message, email, WhatsApp, or Telegram).
  4. Download the file using your web browser.
- Optional GitHub Personal Access Token support to raise API rate limits or access private repositories.

## Usage

1. Press `NVDA+Alt+G` or open **NVDA Menu -> Tools -> GitHub Release Downloader...**.
2. Enter a repository (`owner/repo` or GitHub URL) and press **Enter** or **Search Releases**.
3. Navigate the **Available releases** list with the arrow keys.
4. Move to **Downloadable files** and press **Enter**, the Context Menu key, or **Download Options...** to choose one of the 4 actions.

You can customize the shortcut in **NVDA Menu -> Preferences -> Input Gestures -> GitHub Release Downloader**.
