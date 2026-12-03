# Security policy

## Supported versions

Security fixes are provided for the latest `main` branch.

## Reporting a vulnerability

Please do not report security vulnerabilities in public issues. Use GitHub's private vulnerability reporting for this repository when available, or contact the repository owner privately through their GitHub profile.

Include:

- A clear description of the issue.
- Affected OS, Python, Tk, and browser versions.
- Minimal reproduction steps.
- Potential impact.

Never include cookies, tokens, signed course URLs, browser profiles, or real course credentials.

## Security notes

- The tool stores a dedicated browser profile under `~/.ykt-courseware-exporter/browser-profile`.
- Exported files may contain course names and slide content; review them before sharing.
- Runtime logs may contain course URLs and local paths; sanitize them before attaching to public issues.
