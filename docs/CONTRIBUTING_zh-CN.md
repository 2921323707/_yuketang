# 参与贡献

感谢你帮助改进雨课堂课件导出工具。

## 基本要求

- 仅导出你有权访问的课件。
- 不要提交凭据、浏览器配置、签名课件 URL、真实课程链接或未脱敏日志。
- 保持改动聚焦，避免无关重构。
- 尊重他人，并遵守[行为准则](CODE_OF_CONDUCT_zh-CN.md)。

## 开发环境

要求：

- Python 3.10+
- Chrome 或 Microsoft Edge
- macOS 需要 Tk 8.6+：`brew install python@3.13 python-tk@3.13`

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/ykt_exporter.py --self-test
python src/ykt_exporter_gui.py --self-test
```

Windows：

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python src\ykt_exporter.py --self-test
python src\ykt_exporter_gui.py --self-test
```

## 提交规范

本项目使用 [Conventional Commits](https://www.conventionalcommits.org/zh-hans/)：

```text
<type>(<optional-scope>): <简短说明>
```

常用类型：

- `feat`：新功能
- `fix`：修复问题
- `docs`：文档
- `refactor`：重构
- `test`：测试
- `build`：构建或依赖
- `ci`：持续集成
- `chore`：维护
- `style`：格式
- `perf`：性能
- `revert`：回滚提交

示例：

```text
feat: add macOS launcher
fix(cli): preserve JPG files when PDF generation fails
docs: update installation instructions
```

## Pull Request

提交 PR 前请：

1. 从 `main` 创建聚焦的分支。
2. 运行上述自检。
3. 行为变更尽量补充测试。
4. 用户可见行为变化时更新 README。
5. 从 diff 中移除个人课程数据、token、浏览器配置和日志。
6. 使用 PR 模板，并使用 Conventional Commit 标题。

## 报告问题

请使用 Issue 模板，并提供：

- 操作系统与版本
- macOS 上的 Python 与 Tk 版本
- 浏览器与版本
- 可复现步骤
- 预期行为与实际行为
- 已脱敏的日志或截图

不要粘贴签名图片 URL、Cookie、token 或完整浏览器配置。
