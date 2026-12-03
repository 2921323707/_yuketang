# Troubleshooting

## Gatekeeper quarantine

If macOS says it cannot verify `export.command` or blocks it as coming from an unidentified developer, the file may have a quarantine attribute added by the browser or archive tool.

For source you trust, remove the attribute from the project root:

```bash
xattr -d com.apple.quarantine export.command
./export.command
```

You can also right-click `export.command`, choose **Open**, and confirm the security prompt. Running `bash export.command` is another option when the file is not executable.

To inspect the current attributes:

```bash
xattr -l export.command
```

## macOS window is black

The GUI requires Tk 8.6 or newer. Install a matching Homebrew Python and Tk build:

```bash
brew install python@3.13 python-tk@3.13
```

If an existing `.venv` was created with an older Tk, follow the launcher instructions to back it up and recreate it.

## Login timeout

The first run may require manual login or QR-code sign-in in the opened Chrome/Edge window. Make sure you complete login before the timeout. Later runs reuse the dedicated browser profile.

## PDF generation failed

JPG files are preserved when PDF generation fails. Check the error message for the output directory, inspect the images, and retry. For a JPG-only export:

```bash
.venv/bin/python src/ykt_exporter.py --url "COURSE_URL" --no-pdf
```

## Dependency installation failed

Check network access to PyPI. The macOS launcher tries the official index first, then Huawei Cloud, Aliyun, and Tsinghua mirrors. You can also install manually:

```bash
.venv/bin/python -m pip install -r requirements.txt
```
