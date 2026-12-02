#!/bin/bash
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

python_supports_gui() {
    "$1" -c 'import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) and tkinter.TkVersion >= 8.6 else 1)' >/dev/null 2>&1
}

# Prefer explicit overrides, then Homebrew Python 3.13 (Tk 9), then other
# interpreters. The system Python is last because some Macs ship Tk 8.5.
PYTHON_BIN=""
for candidate in \
    "${PYTHON:-}" \
    /opt/homebrew/bin/python3.13 /opt/homebrew/opt/python@3.13/bin/python3.13 \
    /opt/homebrew/bin/python3.14 /opt/homebrew/opt/python@3.14/bin/python3.14 \
    /opt/homebrew/bin/python3 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
    /usr/local/bin/python3.13 /usr/local/opt/python@3.13/bin/python3.13 \
    /usr/local/bin/python3.14 /usr/local/opt/python@3.14/bin/python3.14 \
    /usr/local/bin/python3 \
    "$(command -v python3 2>/dev/null || true)" \
    /usr/bin/python3; do
    if [ -n "$candidate" ] && [ -x "$candidate" ] && python_supports_gui "$candidate"; then
        PYTHON_BIN="$candidate"
        break
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    echo "未找到同时满足以下条件的 Python：Python 3.10+、Tk 8.6+。"
    echo "系统的 /usr/bin/python3 可能带有会导致窗口黑屏的 Tk 8.5。"
    echo "建议安装 Homebrew Python 与 Tk："
    echo "  brew install python@3.13 python-tk@3.13"
    echo "然后重新运行 $ROOT/export.command"
    exit 1
fi

VENV_DIR="$ROOT/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"

if [ ! -x "$VENV_PYTHON" ]; then
    echo "创建 macOS 运行环境: $VENV_DIR"
    "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

if ! "$VENV_PYTHON" -c 'import sys, tkinter; print("当前 .venv: Python " + sys.version.split()[0] + ", Tk " + str(tkinter.TkVersion)); raise SystemExit(0 if sys.version_info >= (3, 10) and tkinter.TkVersion >= 8.6 else 1)' >/dev/null 2>&1; then
    echo "当前 .venv 不合格：需要 Python 3.10+ 且 Tk 8.6+（推荐 Homebrew Python 3.13 / Tk 9）。"
    echo "为避免破坏自定义环境，启动器不会自动删除或重建它。"
    echo "请先将旧环境改名保留，再重新运行启动器："
    echo "  mv \"$VENV_DIR\" \"$VENV_DIR.backup.$(date +%Y%m%d-%H%M%S)\""
    echo "  \"$ROOT/export.command\""
    echo "如需手动创建，可执行："
    echo "  \"$PYTHON_BIN\" -m venv \"$VENV_DIR\""
    exit 1
fi

if ! "$VENV_PYTHON" -c 'import playwright.sync_api, pymupdf, PIL' >/dev/null 2>&1; then
    echo "正在安装依赖，首次运行可能需要几分钟..."
    if ! "$VENV_PYTHON" -m pip install -r "$ROOT/requirements.txt" --only-binary=:all: --disable-pip-version-check -i https://pypi.org/simple; then
        for mirror in \
            https://repo.huaweicloud.com/repository/pypi/simple/ \
            https://mirrors.aliyun.com/pypi/simple/ \
            https://pypi.tuna.tsinghua.edu.cn/simple; do
            echo "尝试镜像: $mirror"
            if "$VENV_PYTHON" -m pip install -r "$ROOT/requirements.txt" --only-binary=:all: --disable-pip-version-check -i "$mirror"; then
                break
            fi
        done
    fi
fi

if ! "$VENV_PYTHON" -c 'import playwright.sync_api, pymupdf, PIL' >/dev/null 2>&1; then
    echo "依赖安装失败。请检查网络后重新运行。"
    exit 1
fi

exec "$VENV_PYTHON" "$ROOT/src/ykt_exporter_gui.py"
