# Contributing

Thanks for helping improve Yuketang Courseware Exporter.

## Ground rules

- Export only courseware you are authorized to access.
- Never commit credentials, browser profiles, signed course URLs, real course links, or unsanitized logs.
- Keep changes focused and avoid unrelated refactors.
- Be respectful and follow our [Code of Conduct](CODE_OF_CONDUCT.md).

## Development setup

Requirements:

- Python 3.10+
- Chrome or Microsoft Edge
- macOS: Tk 8.6+ (`brew install python@3.13 python-tk@3.13`)

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/ykt_exporter.py --self-test
python src/ykt_exporter_gui.py --self-test
```

On Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python src\ykt_exporter.py --self-test
python src\ykt_exporter_gui.py --self-test
```

## Commit convention

This project uses [Conventional Commits](https://www.conventionalcommits.org/):

```text
<type>(<optional-scope>): <short description>
```

Common types:

- `feat`: new user-visible functionality
- `fix`: bug fix
- `docs`: documentation only
- `refactor`: code change without behavior change
- `test`: tests only
- `build`: build or dependency changes
- `ci`: CI configuration
- `chore`: maintenance
- `style`: formatting only
- `perf`: performance improvement
- `revert`: revert a previous commit

Examples:

```text
feat: add macOS launcher
fix(cli): preserve JPG files when PDF generation fails
docs: update installation instructions
```

## Pull requests

Before opening a PR:

1. Create a focused branch from `main`.
2. Run the self-checks above.
3. Add or update tests for behavior changes when practical.
4. Update README files if user-facing behavior changes.
5. Remove personal course data, tokens, profiles, and logs from the diff.
6. Use the PR template and a Conventional Commit title.

## Reporting issues

Use the issue templates and include:

- OS and version
- Python and Tk versions on macOS
- Browser and version
- Exact steps to reproduce
- Expected and actual behavior
- Sanitized logs or screenshots only

Do not paste signed slide URLs, cookies, tokens, or full browser profiles.
