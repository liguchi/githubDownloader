# GitHub Release Downloader

NVDA add-on by Leo for finding releases and downloading files from GitHub.

## Search and download

- Open the add-on with NVDA+Alt+G or from NVDA menu → Tools → GitHub Release Downloader.
- Enter an owner/repository pair, such as nvaccess/nvda, or paste a GitHub repository URL. Press Enter or choose Search Releases. The field opens empty and searches are not saved. Clear Repository empties the field and returns focus to it.
- Browse Available releases to read the version, release type, publication date and file count. Use Release notes to read the details, or Open Release Page to open GitHub in your browser.
- Select a file in Downloadable files and open Download Options. You can download it with progress feedback, copy its link, share it by email, WhatsApp or Telegram (or copy the formatted message), or download it in your browser.
- Use Browse to choose the destination folder. Open Folder opens it immediately. Open folder after download opens it automatically when a download finishes. Cancel Download stops an active download.

## Favorites

- With a repository in the search field, use Save Favorite or Remove Favorite. The list appears under Open Favorites. Select a repository and choose Use Repository to put it in the search field.
- Choose Export Favorites to save your favorites as a JSON file. The file contains repository names only. GitHub tokens and other settings are excluded.
- Choose Import Favorites and select the JSON file. Import adds new repositories to the end of the list and skips duplicates, ignoring case. Existing favorites are kept. If the file contains an invalid entry, the import leaves your favorites intact.

## Keyboard shortcuts

- NVDA+Alt+G opens the add-on. You can change this shortcut under NVDA menu → Preferences → Input Gestures → GitHub Release Downloader.
- Tab and Shift+Tab move between controls. Arrow keys move through lists. Space activates a focused button or toggles a checkbox.
- Enter in the repository field searches. Enter on a release moves to its files when available. Enter, the Context Menu key or Shift+F10 on a file opens Download Options.
- In the file action menu, 1 downloads, 2 copies the link, 3 shares it and 4 opens the download in your browser.
- In the English interface, Alt+V opens Favorites, Alt+Y clears the repository field and Alt+M opens this manual. In Favorites, Alt+U uses the selected repository, Alt+I imports and Alt+E exports.
- Escape closes the current dialog. If you close the main window during a download, the add-on asks whether to cancel it.

## Other options

- Include pre-releases includes preview versions in the results.
- API Token lets you set or remove an optional GitHub personal access token for a higher API limit or for repositories the token can access.
- User Manual opens this reference. It is also included as the add-on's help file.

## Changelog

- 1.0.5 — Added JSON import and export for favorites, and a bilingual manual with shortcuts, options and changelog.
- 1.0.4 — Favorites appear only under Open Favorites. The repository field is a plain text box.
- 1.0.3 — The repository field opens empty. Search history is no longer saved and old history is removed from writable settings.
- 1.0.2 — Invalid repository format clears the field and restores focus after the warning.
- 1.0.1 — Added Open Favorites and Clear Repository. A GitHub 404 clears the rejected entry.
- 1.0.0 — Original release by Leo with GitHub release browsing, downloads, link sharing, favorites and optional API token.
