from pathlib import Path
import subprocess
import sys


def main() -> int:
    tool_root = Path(__file__).resolve().parents[3]
    exporter = tool_root / "src" / "ykt_exporter.py"
    if not exporter.exists():
        print(f"Exporter not found: {exporter}", file=sys.stderr)
        return 2
    return subprocess.call([sys.executable, str(exporter), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
