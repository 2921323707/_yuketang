---
name: ykt-courseware-exporter
description: Export Yuketang courseware to local JPG/PDF/ZIP, validate the result, and optionally import it into Obsidian. Use when the user asks to download, export, or archive 雨课堂课件.
---

# Yuketang Courseware Exporter

Use the bundled local exporter instead of reconstructing the website flow.

## Run

From this skill folder, run:

```bash
python scripts/run_export.py --url "<COURSE_URL>" --output "<OUTPUT_ROOT>"
```

The wrapper locates the sibling tool automatically. For interactive use, launch `export.cmd` on Windows or `export.command` on macOS from the tool root.

## Options

- `--obsidian-vault "<VAULT>"`: import PDFs and create an Obsidian note.
- `--max-lessons 1`: export only the first lesson for a quick test.
- `--no-pdf` / `--no-zip`: skip optional packaging stages.
- `--headless-mode never`: keep the browser visible.

## Invariants

- Export only slides marked `visible=true` for the student; do not bypass permissions.
- The first run may require manual login in the opened browser. Later runs reuse the dedicated profile.
- Default `auto` mode checks login in a visible independent browser, then continues headless.
- Treat `validation_report.json` as the completion gate. Report the output folder, lesson/page counts, and any skipped lessons.
- Keep downloaded files local unless the user explicitly chooses a post-processing destination.
- Runtime logs are written under `debug/log/` and may contain sensitive course metadata; never attach unsanitized logs to public issues.
