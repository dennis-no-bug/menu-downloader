# Menu & Photo Downloader

Paste store links and get a separate PDF, Excel file and photo folder for each store.
It works with GrabFood and GeniusPOS pages (for example `*.geniuspos.com.my`).
Other sites go through a generic parser that may not work.

## Features
- Up to 10 links per batch, with one output folder per store
- Editable review table: include or exclude items, fix names, prices and categories
- Items with no price or photo are flagged with ⚠ and a Google search link
- PDF layouts: catalog grid or compact table, with English, Chinese and Korean text
- Prices can be shown as `RM 12.50` (sidebar option)
- Progress bar with a rider running to a home

## Requirements
- Windows 10 or 11
- Internet connection and about 1 GB of free disk space

## Install
1. Click **Code → Download ZIP** (or `git clone`) and extract to a normal folder, for example `C:\MenuDownloader`.
2. Double-click `setup.bat`. It installs Python 3.13 if needed, creates `.venv`, installs the packages and downloads Chromium. This takes a few minutes.
3. Double-click `run.bat`. The app opens in your browser. Keep the black window open.

## Use
1. Paste store links, one per line, then click **Apply Pasted Links**.
2. Click **Extract Menus**.
3. Review the table. Rows marked ⚠ need a manual check.
4. Click **Prepare Download Packages**, then download the ZIP.

## Optional
- **Mascot images:** put your own licensed images in `assets\` named `hero`, `runner`, `background`, `done` or `error` (`.png`, `.webp`, `.jpg`, `.gif` or `.svg`).
- **Corporate network or proxy:** the app uses the Windows certificate store. If photos still fail with a certificate error, place your root certificate bundle in the project folder as `combined-ca.pem`.

## Troubleshooting
| Problem | Fix |
|---|---|
| Photos missing, `CERTIFICATE_VERIFY_FAILED` in the log | Run `.venv\Scripts\python -m pip install truststore`, then restart. Or add `combined-ca.pem`. |
| Korean or Chinese shows as boxes in the PDF | Needs `malgun.ttf` and `msyh.ttc` in `C:\Windows\Fonts`. |
| A store extracts 0 items | Run `.venv\Scripts\python probe.py <url>` and check `fixtures\probe.html`. |
| Old results after an update | Press Ctrl+C in the black window, run `run.bat` again and re-extract. |

## Development
```
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

## Legal
Use this only where you have the right to. Follow each site's terms of service and
respect copyright on photos and menus. Brand names and characters belong to their owners.
This project is not affiliated with Grab, foodpanda or GeniusPOS.
`setup.bat` downloads the Python installer without a checksum check.
