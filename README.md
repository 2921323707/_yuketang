# Yuketang Courseware Exporter

**English** | [简体中文](docs/README_zh-CN.md)

A local Windows / macOS tool for exporting Yuketang (雨课堂) courseware. Paste a course link, sign in through Chrome or Edge, and download the original visible slides as organized JPG, PDF, and ZIP files.

![雨课堂课件导出工具界面预览](static/demo/gui-export-success.jpg)

[▶ Watch the 26-second demo](https://github.com/2921323707/_yuketang/releases/tag/demo-v1)

[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> This tool is intended for personal study backups. Export only courseware you are allowed to access, and follow Yuketang's terms and your course rules.

## Features

- Simple GUI plus a scriptable CLI.
- Reuses a dedicated Chrome/Edge browser profile after the first login.
- Exports only slides marked `visible=true` for students.
- Creates per-lesson folders, per-lesson PDFs, a combined PDF, and a ZIP archive.
- Validates JPG counts, PDF page counts, and ZIP integrity.
- Refreshes JPG files on repeat exports and removes obsolete images safely.
- Uses atomic `.part` downloads so failed requests do not corrupt existing files.
- Optional Obsidian import.

## Quick start

### Windows

1. Double-click `export.cmd`.
2. Paste a course link and choose an output directory.
3. Click **Start export**.
4. Complete login or QR-code sign-in in the opened Chrome/Edge window when prompted.

### macOS

1. Install Python 3.10+ with Tk 8.6+ if needed:

   ```bash
   brew install python@3.13 python-tk@3.13
   ```

2. Double-click `export.command`.
3. If macOS blocks the first launch, right-click the file, choose **Open**, and confirm the security prompt.
4. If macOS says it cannot verify the app or developer, see [Troubleshooting](docs/TROUBLESHOOTING.md#gatekeeper-quarantine) to remove the quarantine attribute.
5. Paste a course link, choose an output directory, and click **Start export**.

The macOS launcher creates `.venv` in the project directory and installs missing dependencies. It prefers the official PyPI index, then falls back to Huawei Cloud, Aliyun, and Tsinghua mirrors.

## Requirements

- Python 3.10+
- Chrome or Microsoft Edge
- macOS: Tk 8.6 or newer
- Python packages:
  - `playwright>=1.40,<2`
  - `pymupdf>=1.24,<2`
  - `Pillow>=10.0,<13`

The launchers check the runtime and install missing packages automatically. To install manually:

```powershell
# Windows
python -m pip install -r requirements.txt
```

```bash
# macOS, using the same environment as export.command
.venv/bin/python -m pip install -r requirements.txt
```

## Command-line usage

Run commands from the project root.

```powershell
# Windows
python src\ykt_exporter.py --url "COURSE_URL" --output "D:\Exports"
```

```bash
# macOS
.venv/bin/python src/ykt_exporter.py --url "COURSE_URL" --output "$HOME/Exports"
```

Useful options:

```bash
# Keep the browser visible
.venv/bin/python src/ykt_exporter.py --url "COURSE_URL" --headless-mode never

# Export only the first lesson and skip ZIP creation
.venv/bin/python src/ykt_exporter.py --url "COURSE_URL" --max-lessons 1 --no-zip

# Import generated PDFs into an Obsidian vault
.venv/bin/python src/ykt_exporter.py --url "COURSE_URL" --obsidian-vault "$HOME/ObsidianVault"

# JPG only
.venv/bin/python src/ykt_exporter.py --url "COURSE_URL" --no-pdf

# Runtime self-check
.venv/bin/python src/ykt_exporter.py --self-test
.venv/bin/python src/ykt_exporter_gui.py --self-test
```

`--no-pdf` cannot be combined with `--obsidian-vault`, because Obsidian import requires PDF files.

## Output structure

```text
output-root/
└─ Course_Name_课件/
   ├─ 01_Lesson_One/
   │  ├─ 0001_P001.jpg
   │  ├─ 0002_P002.jpg
   │  └─ sources.json
   ├─ 02_Lesson_Two/
   ├─ PDF/
   │  ├─ 00_Course_Name_全部课件.pdf
   │  ├─ 01_Lesson_One.pdf
   │  └─ ...
   ├─ manifest.json
   ├─ summary.json
   ├─ 课件URL清单.csv
   ├─ 校验报告.json
   ├─ validation_report.json
   └─ README.txt
```

A same-named ZIP archive is created next to the course folder. Lesson folders keep their original course order, so numbering may contain gaps when a lesson has no visible slides.

## How it works

1. Opens the course link in a dedicated Playwright-controlled Chrome/Edge profile.
2. Waits for login and confirms a stable course URL.
3. Discovers lesson entries from the course iframe.
4. Calls the student lesson and presentation endpoints.
5. Downloads original signed JPG URLs for visible slides.
6. Generates PDFs, CSV/JSON manifests, validation reports, and a ZIP archive.

The browser profile is stored at:

```text
~/.ykt-courseware-exporter/browser-profile
```

It is not included in exported courseware.

## Logging and validation

Runtime logs are written under `debug/log/`:

- `latest.log`
- `export_YYYYMMDD_HHMMSS.log`

The completion gate is `validation_report.json`. A successful export must pass JPG count, empty-file, PDF page-count, and ZIP integrity checks.

If PDF generation fails, the error message reports where the JPG files were preserved. You can inspect them and retry, or use `--no-pdf` for a JPG-only export.

## Development

See [CONTRIBUTING.md](docs/CONTRIBUTING.md) for setup, commit conventions, and pull-request guidelines.

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python src/ykt_exporter.py --self-test
.venv/bin/python src/ykt_exporter_gui.py --self-test
```

## License

Released under the [MIT License](LICENSE).
