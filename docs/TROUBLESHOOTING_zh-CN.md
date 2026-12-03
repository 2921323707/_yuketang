# 故障排查

## Gatekeeper 隔离属性

如果 macOS 提示无法验证 `export.command`，或因“无法验证开发者”而阻止运行，通常是浏览器或解压工具给文件添加了隔离属性。

对于你信任的源码，可在项目根目录删除隔离属性：

```bash
xattr -d com.apple.quarantine export.command
./export.command
```

也可以右键点击 `export.command`，选择“打开”，并确认安全提示。如果文件没有执行权限，还可以尝试：

```bash
bash export.command
```

查看当前扩展属性：

```bash
xattr -l export.command
```

## macOS 窗口黑屏

图形界面需要 Tk 8.6 或更高版本。请安装匹配版本的 Homebrew Python 与 Tk：

```bash
brew install python@3.13 python-tk@3.13
```

如果已有 `.venv` 是由旧版 Tk 创建的，请按启动器提示备份并重建。

## 登录超时

首次运行可能需要在自动打开的 Chrome/Edge 中手动登录或扫码。请在超时前完成登录；后续运行会复用独立浏览器配置。

## PDF 生成失败

PDF 生成失败时，JPG 会保留。请根据错误提示检查输出目录和图片后重试。也可以仅导出 JPG：

```bash
.venv/bin/python src/ykt_exporter.py --url "课程链接" --no-pdf
```

## 依赖安装失败

请检查网络是否能访问 PyPI。macOS 启动器会先尝试官方源，再尝试华为云、阿里云和清华镜像。也可以手动安装：

```bash
.venv/bin/python -m pip install -r requirements.txt
```
