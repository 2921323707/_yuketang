# 雨课堂课件导出工具

[English](../README.md) | **简体中文**

一个 Windows / macOS 本地工具：粘贴雨课堂课程链接，复用 Chrome 或 Edge 登录态，将学生端可见课件下载为整理好的 JPG、PDF 和 ZIP。

![雨课堂课件导出工具界面预览](../static/demo/gui-export-success.jpg)

[▶ 观看 26 秒演示视频](https://github.com/2921323707/_yuketang/releases/tag/demo-v1)

[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](../LICENSE)

> 本工具仅供个人学习备份。请仅导出你拥有访问权限的课件，并遵守雨课堂平台及课程规定。

## 功能

- 图形界面与命令行两种使用方式。
- 首次登录后复用独立的 Chrome/Edge 浏览器配置。
- 仅保存学生端标记为 `visible=true` 的课件页。
- 生成分讲目录、分讲 PDF、合并 PDF 和 ZIP。
- 校验 JPG 数量、PDF 页数和 ZIP 完整性。
- 重复导出时刷新 JPG，并安全清理新清单中不再包含的旧图片。
- 使用 `.part` 临时文件原子替换，失败请求不会破坏已有文件。
- 可选导入 Obsidian。

## 一键使用

### Windows

1. 双击 `export.cmd`。
2. 粘贴课程链接，选择输出目录。
3. 点击“开始导出”。
4. 首次运行时在自动打开的 Chrome/Edge 中完成登录或扫码。

### macOS

1. 如需要，先安装 Python 3.10+ 与 Tk 8.6+：

   ```bash
   brew install python@3.13 python-tk@3.13
   ```

2. 双击 `export.command`。
3. 如果 macOS 阻止首次打开，请右键点击文件，选择“打开”，并确认安全提示。
4. 如果 macOS 提示无法验证开发者或应用，请参见[故障排查](TROUBLESHOOTING_zh-CN.md#gatekeeper-隔离属性)删除隔离属性。
5. 粘贴课程链接，选择输出目录，点击“开始导出”。

macOS 启动器会在项目目录创建 `.venv` 并安装缺失依赖。依赖安装优先使用官方 PyPI，失败后依次尝试华为云、阿里云和清华镜像。

## 运行要求

- Python 3.10+
- Chrome 或 Microsoft Edge
- macOS 需要 Tk 8.6 或更高版本
- Python 依赖：
  - `playwright>=1.40,<2`
  - `pymupdf>=1.24,<2`
  - `Pillow>=10.0,<13`

启动器会自动检查并安装依赖。也可以手动安装：

```powershell
# Windows
python -m pip install -r requirements.txt
```

```bash
# macOS，使用启动器创建的同一个环境
.venv/bin/python -m pip install -r requirements.txt
```

## 命令行使用

以下命令均在项目根目录执行。

```powershell
# Windows
python src\ykt_exporter.py --url "课程链接" --output "D:\导出目录"
```

```bash
# macOS
.venv/bin/python src/ykt_exporter.py --url "课程链接" --output "$HOME/导出目录"
```

常用选项：

```bash
# 始终显示浏览器
.venv/bin/python src/ykt_exporter.py --url "课程链接" --headless-mode never

# 仅导出第一讲，并跳过 ZIP
.venv/bin/python src/ykt_exporter.py --url "课程链接" --max-lessons 1 --no-zip

# 导入 Obsidian
.venv/bin/python src/ykt_exporter.py --url "课程链接" --obsidian-vault "$HOME/ObsidianVault"

# 仅导出 JPG
.venv/bin/python src/ykt_exporter.py --url "课程链接" --no-pdf

# 自检
.venv/bin/python src/ykt_exporter.py --self-test
.venv/bin/python src/ykt_exporter_gui.py --self-test
```

`--no-pdf` 不能与 `--obsidian-vault` 同时使用，因为 Obsidian 导入需要 PDF 文件。

## 输出结构

```text
输出根目录/
└─ 课程名_课件/
   ├─ 01_第一讲/
   │  ├─ 0001_P001.jpg
   │  ├─ 0002_P002.jpg
   │  └─ sources.json
   ├─ 02_第二讲/
   ├─ PDF/
   │  ├─ 00_课程名_全部课件.pdf
   │  ├─ 01_第一讲.pdf
   │  └─ ...
   ├─ manifest.json
   ├─ summary.json
   ├─ 课件URL清单.csv
   ├─ 校验报告.json
   ├─ validation_report.json
   └─ README.txt
```

课程文件夹旁会生成同名 ZIP。讲次文件夹保留课程原始顺序，因此当某讲没有可见课件时，编号可能出现跳号。

## 工作流程

1. 使用 Playwright 打开课程链接，并等待登录完成。
2. 确认课程 URL 稳定且可解析。
3. 从课程 iframe 中发现讲堂条目。
4. 调用学生端讲堂与 presentation 接口。
5. 按签名 URL 下载可见课件的原始 JPG。
6. 生成 PDF、CSV/JSON 清单、校验报告和 ZIP。

浏览器登录态保存在：

```text
~/.ykt-courseware-exporter/browser-profile
```

该目录不会写入导出结果。

## 日志与校验

运行日志位于 `debug/log/`：

- `latest.log`
- `export_YYYYMMDD_HHMMSS.log`

导出是否完成以 `validation_report.json` 为准。成功导出必须通过 JPG 数量、空文件、PDF 页数和 ZIP 完整性检查。

如果 PDF 生成失败，错误提示会说明 JPG 的保存位置。你可以检查后重试，或使用 `--no-pdf` 仅导出 JPG。

## 开发

开发环境、提交规范和 PR 要求见 [CONTRIBUTING.md](CONTRIBUTING_zh-CN.md)。

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python src/ykt_exporter.py --self-test
.venv/bin/python src/ykt_exporter_gui.py --self-test
```

## 许可证

本项目使用 [MIT License](../LICENSE) 开源。
