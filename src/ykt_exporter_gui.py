from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ykt_exporter import (
    ExportConfig,
    ExportResult,
    default_output_base,
    export_course,
    find_browser,
    log_exception,
    missing_dependencies,
    normalize_course_url,
)


DEFAULT_URL = ""


class ExporterGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("雨课堂课件导出工具")
        self.root.geometry("900x680")
        self.root.minsize(820, 620)
        self.events: queue.Queue[tuple] = queue.Queue()
        self.worker: threading.Thread | None = None
        self.last_output: Path | None = None

        style = ttk.Style()
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass

        container = ttk.Frame(root, padding=16)
        container.pack(fill="both", expand=True)

        ttk.Label(container, text="雨课堂课件导出工具", font=("Microsoft YaHei UI", 18, "bold")).pack(anchor="w")
        ttk.Label(
            container,
            text="粘贴课程链接，自动复用浏览器登录，按接口原始 URL 下载并整理为 JPG / PDF / ZIP。",
            foreground="#555555",
        ).pack(anchor="w", pady=(4, 14))

        form = ttk.Frame(container)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="课程链接").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=5)
        self.url_var = tk.StringVar(value=DEFAULT_URL)
        ttk.Entry(form, textvariable=self.url_var).grid(row=0, column=1, columnspan=2, sticky="ew", pady=5)

        ttk.Label(form, text="输出目录").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=5)
        self.output_var = tk.StringVar(value=str(default_output_base()))
        ttk.Entry(form, textvariable=self.output_var).grid(row=1, column=1, sticky="ew", pady=5)
        ttk.Button(form, text="浏览...", command=self.choose_output).grid(row=1, column=2, padx=(8, 0), pady=5)

        ttk.Label(form, text="浏览器").grid(row=2, column=0, sticky="w", padx=(0, 10), pady=5)
        self.browser_var = tk.StringVar(value="auto")
        self.headless_var = tk.BooleanVar(value=True)
        browser_box = ttk.Combobox(form, textvariable=self.browser_var, values=("auto", "chrome", "edge"), state="readonly", width=12)
        browser_box.grid(row=2, column=1, sticky="w", pady=5)
        self.auto_open_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(form, text="完成后打开输出目录", variable=self.auto_open_var).grid(row=2, column=2, sticky="e", pady=5)
        ttk.Checkbutton(
            form,
            text="登录后无头运行（未登录时自动显示登录窗口）",
            variable=self.headless_var,
        ).grid(row=3, column=1, columnspan=2, sticky="w", pady=(2, 5))

        post = ttk.LabelFrame(container, text="导出后操作（可选）", padding=8)
        post.pack(fill="x", pady=(10, 0))
        post.columnconfigure(1, weight=1)
        self.obsidian_var = tk.BooleanVar(value=False)
        self.obsidian_path_var = tk.StringVar()

        ttk.Checkbutton(post, text="导入 Obsidian", variable=self.obsidian_var, command=self.update_post_states).grid(
            row=0, column=0, sticky="w", padx=(0, 8), pady=4
        )
        self.obsidian_entry = ttk.Entry(post, textvariable=self.obsidian_path_var, state="disabled")
        self.obsidian_entry.grid(row=0, column=1, sticky="ew", pady=4)
        self.obsidian_browse = ttk.Button(
            post, text="浏览...", command=lambda: self.choose_post_path(self.obsidian_path_var), state="disabled"
        )
        self.obsidian_browse.grid(row=0, column=2, padx=(8, 0), pady=4)

        actions = ttk.Frame(container)
        actions.pack(fill="x", pady=(14, 8))
        self.start_button = ttk.Button(actions, text="开始导出", command=self.start_export)
        self.start_button.pack(side="left")
        self.open_button = ttk.Button(actions, text="打开输出目录", command=self.open_output, state="disabled")
        self.open_button.pack(side="left", padx=(8, 0))
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(actions, textvariable=self.status_var, foreground="#555555").pack(side="right")

        self.progress = ttk.Progressbar(container, mode="determinate")
        self.progress.pack(fill="x", pady=(0, 10))

        log_frame = ttk.LabelFrame(container, text="运行日志", padding=8)
        log_frame.pack(fill="both", expand=True)
        self.log_text = tk.Text(log_frame, wrap="word", height=16, state="disabled", font=("Consolas", 10))
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.root.after(100, self.poll_events)

    def choose_output(self) -> None:
        selected = filedialog.askdirectory(title="选择输出根目录")
        if selected:
            self.output_var.set(selected)

    def choose_post_path(self, variable: tk.StringVar) -> None:
        selected = filedialog.askdirectory(title="选择目标目录")
        if selected:
            variable.set(selected)

    def update_post_states(self) -> None:
        obsidian_state = "normal" if self.obsidian_var.get() else "disabled"
        self.obsidian_entry.configure(state=obsidian_state)
        self.obsidian_browse.configure(state=obsidian_state)

    def append_log(self, message: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def start_export(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        url = self.url_var.get().strip()
        output = self.output_var.get().strip()
        if not url:
            messagebox.showwarning("提示", "请先粘贴课程链接。")
            return
        url = normalize_course_url(url)
        self.url_var.set(url)
        if not output:
            messagebox.showwarning("提示", "请选择输出目录。")
            return
        if self.obsidian_var.get() and not self.obsidian_path_var.get().strip():
            messagebox.showwarning("提示", "请选择 Obsidian vault，或取消“导入 Obsidian”。")
            return
        try:
            find_browser(self.browser_var.get())
        except Exception as error:
            messagebox.showerror("无法启动", str(error))
            return

        self.start_button.configure(state="disabled")
        self.open_button.configure(state="disabled")
        self.status_var.set("初始化...")
        self.progress.configure(value=0, maximum=1)
        self.append_log("开始导出...")
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        config = ExportConfig(
            url=url,
            output_base=Path(output).expanduser(),
            browser=self.browser_var.get(),
            obsidian_vault=Path(self.obsidian_path_var.get()).expanduser() if self.obsidian_var.get() else None,
            headless_mode="auto" if self.headless_var.get() else "never",
        )
        self.worker = threading.Thread(target=self.run_worker, args=(config,), daemon=True)
        self.worker.start()

    def run_worker(self, config: ExportConfig) -> None:
        try:
            result = export_course(
                config,
                log=lambda message: self.events.put(("log", message)),
                progress=lambda current, total, message: self.events.put(("progress", current, total, message)),
            )
            self.events.put(("done", result))
        except Exception as error:
            log_exception(error)
            self.events.put(("error", str(error)))

    def poll_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "log":
                    self.append_log(event[1])
                elif kind == "progress":
                    _, current, total, message = event
                    self.progress.configure(maximum=max(total, 1), value=current)
                    self.status_var.set(f"{message} {current}/{total}")
                elif kind == "done":
                    result: ExportResult = event[1]
                    self.last_output = result.output_root
                    self.status_var.set(f"完成: {result.lessons} 讲 / {result.slides} 页")
                    self.progress.configure(value=self.progress.cget("maximum"))
                    self.start_button.configure(state="normal")
                    self.open_button.configure(state="normal")
                    message = f"导出完成\n\n讲数: {result.lessons}\n页数: {result.slides}\n目录: {result.output_root}"
                    if result.skipped_lessons:
                        message += "\n\n跳过: " + "、".join(result.skipped_lessons)
                    messagebox.showinfo("导出完成", message)
                    if self.auto_open_var.get():
                        self.open_output()
                elif kind == "error":
                    self.status_var.set("失败")
                    self.start_button.configure(state="normal")
                    self.append_log("导出失败: " + event[1])
                    messagebox.showerror("导出失败", event[1])
        except queue.Empty:
            pass
        self.root.after(100, self.poll_events)

    def open_output(self) -> None:
        output = self.last_output
        if output is None:
            output = Path(self.output_var.get()).expanduser()
        if not output.exists():
            return
        if sys.platform == "darwin":
            subprocess.run(["open", str(output)], check=False)
        elif os.name == "nt":
            os.startfile(output)
        else:
            subprocess.run(["xdg-open", str(output)], check=False)


def main() -> int:
    if "--self-test" in sys.argv:
        missing = missing_dependencies()
        if missing:
            print("Missing dependencies:", ", ".join(missing))
            return 1
        print(f"Browser: {find_browser('auto')}")
        print("GUI self-test OK")
        return 0
    root = tk.Tk()
    ExporterGUI(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
