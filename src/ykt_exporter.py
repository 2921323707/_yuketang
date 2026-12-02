from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse


LogCallback = Callable[[str], None]
ProgressCallback = Callable[[int, int, str], None]

_ACTIVE_LOG_PATH: Path | None = None
_LOG_LOCK = threading.Lock()


class ExportError(RuntimeError):
    pass


PYPI_MIRRORS = [
    "https://repo.huaweicloud.com/repository/pypi/simple/",
    "https://pypi.mirrors.ustc.edu.cn/simple/",
    "https://mirrors.aliyun.com/pypi/simple/",
    "https://mirrors.cloud.tencent.com/pypi/simple",
    "https://pypi.tuna.tsinghua.edu.cn/simple",
]


@dataclass
class ExportConfig:
    url: str
    output_base: Path
    browser: str = "auto"
    login_timeout: int = 600
    max_lessons: int | None = None
    make_pdf: bool = True
    make_zip: bool = True
    storage_state: str | None = None
    obsidian_vault: Path | None = None
    auto_install: bool = True
    headless_mode: str = "auto"


@dataclass
class ExportResult:
    output_root: Path
    zip_path: Path | None
    lessons: int
    slides: int
    skipped_lessons: list[str]


def default_output_base() -> Path:
    return Path.home() / "Documents" / "雨课堂课件导出"


def log_directory() -> Path:
    return Path(__file__).resolve().parent.parent / "debug" / "log"


def write_log(message: str, level: str = "INFO") -> None:
    global _ACTIVE_LOG_PATH
    timestamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] [{level}] {message}\n"
    with _LOG_LOCK:
        log_directory().mkdir(parents=True, exist_ok=True)
        with (log_directory() / "latest.log").open("a", encoding="utf-8") as handle:
            handle.write(line)
        if _ACTIVE_LOG_PATH is not None:
            with _ACTIVE_LOG_PATH.open("a", encoding="utf-8") as handle:
                handle.write(line)


def start_file_log() -> Path:
    global _ACTIVE_LOG_PATH
    timestamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d_%H%M%S")
    _ACTIVE_LOG_PATH = log_directory() / f"export_{timestamp}.log"
    _ACTIVE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_log("=== export session started ===")
    return _ACTIVE_LOG_PATH


def log_exception(error: Exception) -> None:
    write_log(f"{type(error).__name__}: {error}\n{traceback.format_exc()}", "ERROR")


def missing_dependencies() -> list[str]:
    modules = ["playwright.sync_api", "pymupdf", "PIL"]
    # Use a fresh interpreter so a failed pre-install import cannot poison the post-install recheck.
    script = (
        "import importlib, json\n"
        f"modules={modules!r}\n"
        "missing=[]\n"
        "for module in modules:\n"
        "    try:\n"
        "        importlib.import_module(module)\n"
        "    except Exception:\n"
        "        missing.append(module)\n"
        "print('\\n'.join(missing))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise ExportError(f"依赖检查失败: {result.stderr or result.stdout}")
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def check_dependencies() -> None:
    missing = missing_dependencies()
    if missing:
        raise ExportError(
            "缺少依赖: " + ", ".join(missing) + "\n"
            "请先运行: python -m pip install -r requirements.txt"
        )


def ensure_dependencies(
    log: LogCallback | None = None,
    auto_install: bool = True,
) -> None:
    log = log or (lambda message: print(message, flush=True))
    missing = missing_dependencies()
    if not missing:
        log("依赖检查通过。")
        return
    if not auto_install:
        raise ExportError("缺少依赖: " + ", ".join(missing))
    requirements = Path(__file__).resolve().parent.parent / "requirements.txt"
    packages = ["-r", str(requirements)] if requirements.exists() else ["playwright", "pymupdf", "Pillow"]
    log("发现缺少依赖: " + ", ".join(missing))
    last_output = ""
    for mirror in PYPI_MIRRORS:
        log(f"尝试国内镜像安装: {mirror}")
        command = [
            sys.executable,
            "-m",
            "pip",
            "install",
            *packages,
            "-i",
            mirror,
            "--only-binary=:all:",
            "--timeout",
            "30",
            "--retries",
            "1",
            "--disable-pip-version-check",
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
            )
            last_output = (result.stdout or "") + (result.stderr or "")
            if result.returncode == 0:
                log("依赖安装命令执行完成，开始复查...")
                break
            tail = "\n".join(last_output.strip().splitlines()[-6:])
            log(f"镜像安装失败: {mirror}" + (f"\n{tail}" if tail else ""))
        except Exception as error:
            last_output = str(error)
            log(f"镜像安装异常: {mirror}: {error}")
    remaining = missing_dependencies()
    if remaining:
        tail = "\n".join(last_output.strip().splitlines()[-12:])
        raise ExportError("自动安装后仍缺少依赖: " + ", ".join(remaining) + (f"\n{tail}" if tail else ""))
    log("依赖安装并复查通过。")


def find_browser(preference: str = "auto") -> Path:
    candidates: dict[str, list[Path]] = {"chrome": [], "edge": []}
    if sys.platform == "darwin":
        application_dirs = [Path("/Applications"), Path.home() / "Applications"]
        candidates["chrome"] = [
            app_dir / "Google Chrome.app" / "Contents" / "MacOS" / "Google Chrome"
            for app_dir in application_dirs
        ]
        candidates["edge"] = [
            app_dir / "Microsoft Edge.app" / "Contents" / "MacOS" / "Microsoft Edge"
            for app_dir in application_dirs
        ]
    else:
        candidates["chrome"] = [
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
            Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        ]
        candidates["edge"] = [
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
            Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        ]
    order = ["chrome", "edge"] if preference == "auto" else [preference]
    for name in order:
        for candidate in candidates.get(name, []):
            if candidate and candidate.exists():
                return candidate
    raise ExportError("未找到 Chrome 或 Edge，请安装其中一个后再运行。")


def safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", name).strip()


def parse_course_identity(url: str) -> tuple[str, str, str]:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    classroom_id = (query.get("classroom_id") or [None])[0]
    university_id = (query.get("university_id") or query.get("uv_id") or ["0"])[0]
    platform_id = (query.get("platform_id") or ["3"])[0]
    if not classroom_id:
        match = re.search(r"student(?:Log|-lesson-report)/(\d+)", parsed.path)
        if match:
            classroom_id = match.group(1)
    if not classroom_id:
        raise ExportError("无法从链接解析 classroom_id，请粘贴完整课程链接。")
    return classroom_id, university_id, platform_id


def normalize_course_url(url: str) -> str:
    url = url.strip().strip('"').strip("'")
    if url.startswith("//"):
        return "https:" + url
    if re.match(r"^https?://", url, re.IGNORECASE):
        return url
    if url.startswith(("/v2/", "/web/")):
        return "https://changjiang.yuketang.cn" + url
    return "https://" + url.lstrip("/")


def request_json(context, url: str, headers: dict[str, str], attempts: int = 3) -> dict:
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            response = context.request.get(url, headers=headers, timeout=60_000)
            if response.ok:
                return response.json()
            last_error = ExportError(f"接口返回 {response.status}: {url}")
        except Exception as error:
            last_error = error
        time.sleep(min(attempt * 1.5, 5))
    raise ExportError(f"接口请求失败: {url}") from last_error


def download_file(context, url: str, destination: Path, headers: dict[str, str]) -> None:
    """Always refresh a JPG, replacing it only after a complete non-empty download."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    part_path = destination.with_name(destination.name + ".part")
    last_error = None
    for attempt in range(1, 4):
        try:
            response = context.request.get(url, headers=headers, timeout=120_000)
            if not response.ok:
                raise ExportError(f"HTTP {response.status}")
            body = response.body()
            if not body:
                raise ExportError("下载内容为空")
            # Write beside the destination so os.replace stays on the same filesystem.
            # A failed/interrupted attempt must never damage the previous complete JPG.
            part_path.write_bytes(body)
            if part_path.stat().st_size == 0:
                raise ExportError("下载内容为空")
            os.replace(part_path, destination)
            return
        except Exception as error:
            last_error = error
            time.sleep(attempt * 1.5)
        finally:
            try:
                part_path.unlink()
            except FileNotFoundError:
                pass
    raise ExportError(f"图片下载失败: {url}") from last_error


def cleanup_lesson_downloads(lesson_dir: Path, expected_filenames: set[str]) -> None:
    """Remove obsolete JPGs and interrupted downloads without touching source metadata."""
    if not lesson_dir.is_dir():
        return
    for path in lesson_dir.iterdir():
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix == ".part" or (suffix == ".jpg" and path.name not in expected_filenames):
            path.unlink()


def page_requires_login(page) -> bool:
    url = (page.url or "").lower()
    if "/web/?next=" in url or "/login" in url:
        return True
    try:
        title = (page.title() or "").lower()
        if "登录" in title:
            return True
    except Exception:
        pass
    for text in ("微信快捷登录", "账号登录", "扫码登录"):
        try:
            locator = page.get_by_text(text, exact=False).first
            if locator.count() and locator.is_visible():
                return True
        except Exception:
            continue
    return False


def wait_for_course_identity(page, timeout: int, log: LogCallback) -> tuple[str, str, str]:
    deadline = time.monotonic() + timeout
    announced = False
    last_url: str | None = None
    stable_since = time.monotonic()
    while time.monotonic() < deadline:
        current = page.url or ""
        now = time.monotonic()
        if current != last_url:
            last_url = current
            stable_since = now
        identity: tuple[str, str, str] | None = None
        if not page_requires_login(page):
            if "studentLog" in current or "student-lesson-report" in current:
                try:
                    identity = parse_course_identity(current)
                except ExportError:
                    pass
        if identity is not None and now - stable_since >= 1.0:
            return identity
        if not announced:
            log("检测到未登录，请在打开的浏览器中完成登录或扫码，工具会自动继续。")
            announced = True
        page.wait_for_timeout(250)
    if page_requires_login(page):
        raise ExportError("等待登录超时，请重新运行工具并在浏览器中完成登录。")
    raise ExportError("课程页面已打开，但未能解析 classroom_id，请检查课程链接是否完整。")


def wait_for_login(page, timeout: int, log: LogCallback) -> None:
    wait_for_course_identity(page, timeout, log)


def wait_for_leaf_titles(page, timeout: int, log: LogCallback) -> None:
    frame = page.frame_locator("iframe.tab-pane-content-iframe")
    try:
        frame.locator(".leaf-title").first.wait_for(state="visible", timeout=timeout)
        return
    except Exception as error:
        if page_requires_login(page):
            log("课程内容尚未显示，继续等待登录...")
            wait_for_login(page, 600, log)
            page.reload(wait_until="domcontentloaded", timeout=60_000)
            frame.locator(".leaf-title").first.wait_for(state="visible", timeout=timeout)
            return
        log("课程目录未显示，刷新页面重试...")
        page.reload(wait_until="domcontentloaded", timeout=60_000)
        try:
            frame.locator(".leaf-title").first.wait_for(state="visible", timeout=timeout)
            return
        except Exception:
            raise ExportError(
                "课程内容未显示，可能尚未登录或页面结构已变化。"
                "请在浏览器中确认已登录后重试。"
            ) from error


def discover_leaves(context, page, content_url: str, headers: dict[str, str], log: LogCallback) -> tuple[list[dict], str]:
    page.goto(content_url, wait_until="domcontentloaded", timeout=60_000)
    wait_for_leaf_titles(page, 20_000, log)
    iframe_src = page.locator("iframe.tab-pane-content-iframe").get_attribute("src") or ""
    sign_match = re.search(r"/pro/lms/([^/]+)/", iframe_src)
    if not sign_match:
        raise ExportError("无法解析 LMS sign，课程页面结构可能已变化。")
    sign = sign_match.group(1)
    parsed = urlparse(content_url)
    query = parse_qs(parsed.query)
    classroom_id = query["classroom_id"][0]
    university_id = query.get("university_id", query.get("uv_id", ["0"]))[0]
    chapter_url = (
        f"{parsed.scheme}://{parsed.netloc}/mooc-api/v1/lms/learn/course/chapter"
        f"?cid={classroom_id}&sign={sign}&term=latest&uv_id={university_id}&classroom_id={classroom_id}"
    )
    payload = request_json(context, chapter_url, headers)
    if not payload.get("success"):
        raise ExportError(f"课程目录接口失败: {payload.get('msg') or payload}")
    leaves: list[dict] = []
    course_name = str(payload.get("data", {}).get("course_name") or "雨课堂课程")
    for chapter in payload.get("data", {}).get("course_chapter", []):
        for leaf in chapter.get("section_leaf_list", []):
            if leaf.get("leaf_type") == 8 and leaf.get("is_show", True):
                leaves.append(leaf)
    leaves.sort(key=lambda item: (item.get("chapter_id", 0), item.get("order", 0)))
    if not leaves:
        raise ExportError("课程目录中没有发现讲堂类型（leaf_type=8）的条目。")
    log(f"发现 {len(leaves)} 个讲堂条目。")
    return leaves, course_name


def map_leaf_to_lesson(page, content_url: str, leaf: dict, index: int, total: int, log: LogCallback) -> dict:
    page.goto(content_url, wait_until="domcontentloaded", timeout=60_000)
    wait_for_leaf_titles(page, 20_000, log)
    frame = page.frame_locator("iframe.tab-pane-content-iframe")
    name = str(leaf.get("name", "")).strip()
    pattern = re.compile(rf"^\s*{re.escape(name)}\s*$")
    target = frame.locator(".leaf-title").filter(has_text=pattern).first
    target.click(timeout=30_000)
    page.wait_for_url("**/student-lesson-report/**", timeout=30_000)
    match = re.search(r"student-lesson-report/(\d+)/(\d+)/(\d+)", page.url)
    if not match:
        raise ExportError(f"无法解析讲堂链接: {page.url}")
    log(f"[{index}/{total}] {name}")
    return {
        "name": name,
        "leafId": leaf.get("id"),
        "lessonId": match.group(2),
        "activityId": match.group(3),
        "url": page.url,
    }


def collect_lesson_slides(context, lesson: dict, headers: dict[str, str], log: LogCallback) -> tuple[dict, list[dict]]:
    lesson_id = lesson["lessonId"]
    lesson_url = urlparse(lesson["url"])
    api_origin = f"{lesson_url.scheme}://{lesson_url.netloc}"
    info = request_json(
        context,
        f"{api_origin}/api/v3/classroom-report/student/lesson-info?lesson_id={lesson_id}",
        headers,
    )
    if info.get("code") != 0 or not info.get("data"):
        raise ExportError(f"讲堂信息获取失败: {info.get('msg') or info}")
    presentation_ids = info["data"].get("presentationIds") or []
    slides: list[dict] = []
    for presentation_id in presentation_ids:
        ppt = request_json(
            context,
            f"{api_origin}/api/v3/classroom-report/student/ppt"
            f"?lesson_id={lesson_id}&presentationId={presentation_id}",
            headers,
        )
        if ppt.get("code") != 0 or not ppt.get("data"):
            raise ExportError(f"课件清单获取失败: {ppt.get('msg') or ppt}")
        for slide in ppt["data"].get("slideList", []):
            if slide.get("visible") is True and slide.get("cover"):
                slides.append({**slide, "presentationId": presentation_id})
    slides.sort(
        key=lambda slide: (
            presentation_ids.index(slide["presentationId"]),
            int(slide.get("index", 0)),
        )
    )
    seen = set()
    unique_slides = []
    for slide in slides:
        key = f"{slide['presentationId']}:{slide.get('id')}"
        if key not in seen:
            seen.add(key)
            unique_slides.append(slide)
    lesson_manifest = {
        "name": lesson["name"],
        "lessonId": lesson_id,
        "activityId": lesson.get("activityId") or info["data"].get("activityId"),
        "presentationIds": presentation_ids,
        "slides": [],
    }
    log(f"  可见课件 {len(unique_slides)} 页")
    return lesson_manifest, unique_slides


def write_csv(manifest: list[dict], destination: Path) -> None:
    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["lesson", "page", "presentationId", "slideId", "file", "url"],
        )
        writer.writeheader()
        for lesson in manifest:
            for slide in lesson["slides"]:
                writer.writerow(
                    {
                        "lesson": lesson["name"],
                        "page": slide["page"],
                        "presentationId": slide["presentationId"],
                        "slideId": slide["slideId"],
                        "file": slide["file"],
                        "url": slide["url"],
                    }
                )


def resolve_lesson_folder(output_root: Path, lesson_index: int, lesson: dict) -> Path:
    folder = lesson.get("folder")
    if folder and Path(str(folder)).name == str(folder):
        candidate = output_root / str(folder)
        if candidate.is_dir():
            return candidate

    default_name = f"{lesson_index:02d}_{safe_name(lesson['name'])}"
    default_dir = output_root / default_name
    if default_dir.is_dir():
        return default_dir

    matches: list[Path] = []
    for sources_path in output_root.glob("*/sources.json"):
        try:
            source_manifest = json.loads(sources_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if source_manifest.get("name") != lesson.get("name"):
            continue
        if all((sources_path.parent / str(slide.get("file", ""))).is_file() for slide in lesson.get("slides", [])):
            matches.append(sources_path.parent)
    if len(matches) == 1:
        return matches[0]
    raise ExportError(f"找不到讲堂目录: {lesson.get('name')}")


def build_pdfs(output_root: Path, manifest: list[dict], log: LogCallback) -> dict:
    import pymupdf
    from PIL import Image

    pdf_dir = output_root / "PDF"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    dimensions: dict[str, int] = {}
    pdf_paths: list[Path] = []
    for lesson_index, lesson in enumerate(manifest, start=1):
        lesson_dir = resolve_lesson_folder(output_root, lesson_index, lesson)
        pdf_path = pdf_dir / f"{lesson_dir.name}.pdf"
        pdf = pymupdf.open()
        for slide in lesson["slides"]:
            image_path = lesson_dir / slide["file"]
            with Image.open(image_path) as image:
                image.verify()
            with Image.open(image_path) as image:
                width, height = image.size
            key = f"{width}x{height}"
            dimensions[key] = dimensions.get(key, 0) + 1
            page = pdf.new_page(width=width, height=height)
            page.insert_image(page.rect, filename=str(image_path))
        pdf.save(pdf_path, garbage=4, deflate=True)
        pdf.close()
        pdf_paths.append(pdf_path)
        log(f"  已生成 PDF: {pdf_path.name}")

    course_name = output_root.name[:-3] if output_root.name.endswith("_课件") else output_root.name
    combined_path = pdf_dir / f"00_{safe_name(course_name)}_全部课件.pdf"
    combined = pymupdf.open()
    for pdf_path in pdf_paths:
        part = pymupdf.open(pdf_path)
        combined.insert_pdf(part)
        part.close()
    combined.save(combined_path, garbage=4, deflate=True)
    combined.close()
    return {
        "dimensions": dimensions,
        "per_lesson_pdfs": len(pdf_paths),
        "combined_pdf": combined_path.name,
    }


def build_pdfs_with_friendly_error(output_root: Path, manifest: list[dict], log: LogCallback) -> dict:
    try:
        return build_pdfs(output_root, manifest, log)
    except Exception as error:
        jpg_locations = []
        for lesson_index, lesson in enumerate(manifest, start=1):
            lesson_dir = resolve_lesson_folder(output_root, lesson_index, lesson)
            jpg_locations.append(str(lesson_dir))
        locations = "；".join([str(output_root), *jpg_locations])
        raise ExportError(
            f"PDF 生成失败，JPG 已保存在: {locations}。"
            f"原始错误: {error}。可检查图片后重试，或使用 --no-pdf 仅导出 JPG。"
        ) from error


def validate_output(
    output_root: Path,
    manifest: list[dict],
    make_pdf: bool,
    zip_path: Path | None,
    log: LogCallback,
) -> dict:
    errors: list[str] = []
    expected_slides = sum(len(lesson["slides"]) for lesson in manifest)
    expected_files: list[Path] = []
    for lesson_index, lesson in enumerate(manifest, start=1):
        lesson_dir = resolve_lesson_folder(output_root, lesson_index, lesson)
        for slide in lesson["slides"]:
            expected_files.append(lesson_dir / slide["file"])
    missing = [str(path) for path in expected_files if not path.exists()]
    empty = [str(path) for path in expected_files if path.exists() and path.stat().st_size == 0]
    actual_jpgs = list(output_root.glob("*/*.jpg"))
    if missing:
        errors.append(f"缺少 {len(missing)} 张 JPG")
    if empty:
        errors.append(f"存在 {len(empty)} 个空 JPG")
    if len(actual_jpgs) != expected_slides:
        errors.append(f"JPG 数量不一致: 期望 {expected_slides}, 实际 {len(actual_jpgs)}")

    pdf_pages: dict[str, int] = {}
    if make_pdf:
        import pymupdf

        for lesson_index, lesson in enumerate(manifest, start=1):
            lesson_dir = resolve_lesson_folder(output_root, lesson_index, lesson)
            pdf_path = output_root / "PDF" / f"{lesson_dir.name}.pdf"
            if not pdf_path.exists():
                errors.append(f"缺少分讲 PDF: {pdf_path.name}")
                continue
            with pymupdf.open(pdf_path) as document:
                pdf_pages[pdf_path.name] = len(document)
            if pdf_pages[pdf_path.name] != len(lesson["slides"]):
                errors.append(
                    f"PDF 页数不一致: {pdf_path.name}, 期望 {len(lesson['slides'])}, 实际 {pdf_pages[pdf_path.name]}"
                )
        course_name = output_root.name[:-3] if output_root.name.endswith("_课件") else output_root.name
        combined_pdf = output_root / "PDF" / f"00_{safe_name(course_name)}_全部课件.pdf"
        if not combined_pdf.exists():
            errors.append(f"缺少合并 PDF: {combined_pdf.name}")
        else:
            with pymupdf.open(combined_pdf) as document:
                pdf_pages[combined_pdf.name] = len(document)
            if pdf_pages[combined_pdf.name] != expected_slides:
                errors.append(
                    f"合并 PDF 页数不一致: 期望 {expected_slides}, 实际 {pdf_pages[combined_pdf.name]}"
                )

    zip_entries = None
    if zip_path is not None:
        if not zip_path.exists():
            errors.append(f"缺少 ZIP: {zip_path}")
        else:
            try:
                with zipfile.ZipFile(zip_path) as archive:
                    bad = archive.testzip()
                    zip_entries = len(archive.infolist())
                    if bad:
                        errors.append(f"ZIP 损坏: {bad}")
            except Exception as error:
                errors.append(f"ZIP 校验失败: {error}")

    report = {
        "status": "passed" if not errors else "failed",
        "lessons": len(manifest),
        "expected_jpgs": expected_slides,
        "actual_jpgs": len(actual_jpgs),
        "missing_jpgs": missing,
        "empty_jpgs": empty,
        "pdf_pages": pdf_pages,
        "zip_entries": zip_entries,
        "errors": errors,
    }
    (output_root / "validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if errors:
        raise ExportError("成果校验失败: " + "; ".join(errors))
    log(f"成果校验通过: {len(manifest)} 讲, {expected_slides} 页。")
    return report


def export_to_obsidian(output_root: Path, vault_dir: Path, log: LogCallback) -> Path:
    if not (output_root / "PDF").exists():
        raise ExportError("导入 Obsidian 需要 PDF，请启用 PDF 生成。")
    vault_dir.mkdir(parents=True, exist_ok=True)
    attachments = vault_dir / "Attachments" / output_root.name
    shutil.copytree(output_root / "PDF", attachments, dirs_exist_ok=True)
    course_name = output_root.name[:-3] if output_root.name.endswith("_课件") else output_root.name
    note_path = vault_dir / f"{safe_name(course_name)}.md"
    lines = [
        "---",
        "type: courseware",
        f"course: {course_name}",
        "---",
        "",
        f"# {course_name}",
        "",
        f"![[Attachments/{output_root.name}/00_{safe_name(course_name)}_全部课件.pdf]]",
        "",
        "## 讲次 PDF",
        "",
    ]
    for pdf_path in sorted((output_root / "PDF").glob("[0-9][0-9]_*.pdf")):
        lines.append(f"- ![[Attachments/{output_root.name}/{pdf_path.name}]]")
    note_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"已导入 Obsidian: {note_path}")
    return note_path


def export_course(config: ExportConfig, log: LogCallback | None = None, progress: ProgressCallback | None = None) -> ExportResult:
    if not config.make_pdf and config.obsidian_vault is not None:
        raise ExportError("--no-pdf 与 --obsidian-vault 不能同时使用：导入 Obsidian 需要 PDF。")
    original_log = log or (lambda message: print(message, flush=True))
    log_path = start_file_log()

    def combined_log(message: str) -> None:
        write_log(str(message))
        original_log(message)

    log = combined_log
    log(f"日志文件: {log_path}")
    config.url = normalize_course_url(config.url)
    log("步骤 1/4: 检查并准备依赖...")
    ensure_dependencies(log=log, auto_install=config.auto_install)
    log("步骤 2/4: 执行课件导出...")
    browser_path = find_browser(config.browser)
    classroom_id, university_id, platform_id = parse_course_identity(config.url)
    config.output_base.mkdir(parents=True, exist_ok=True)
    profile_dir = Path.home() / ".ykt-courseware-exporter" / "browser-profile"
    profile_dir.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    skipped: list[str] = []
    manifest: list[dict] = []
    summary: list[dict] = []
    total_slides = 0

    with sync_playwright() as playwright:
        browser = None
        if config.storage_state:
            browser = playwright.chromium.launch(
                executable_path=str(browser_path),
                headless=config.headless_mode != "never",
                args=["--start-maximized"],
            )
            context = browser.new_context(storage_state=config.storage_state)
            page = context.pages[0] if context.pages else context.new_page()
            log(f"使用浏览器: {browser_path}")
            page.goto(config.url, wait_until="domcontentloaded", timeout=60_000)
            classroom_id, university_id, platform_id = wait_for_course_identity(page, config.login_timeout, log)
        else:
            log("打开独立浏览器检查登录态...")
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                executable_path=str(browser_path),
                headless=False,
                args=["--start-maximized"],
            )
            page = context.pages[0] if context.pages else context.new_page()
            log(f"使用浏览器: {browser_path}")
            page.goto(config.url, wait_until="domcontentloaded", timeout=60_000)
            classroom_id, university_id, platform_id = wait_for_course_identity(page, config.login_timeout, log)
            origin = f"{urlparse(page.url).scheme}://{urlparse(page.url).netloc}"
            content_url = (
                f"{origin}/v2/web/studentLog/{classroom_id}"
                f"?university_id={university_id}&platform_id={platform_id}&classroom_id={classroom_id}&tab=content"
            )
            if config.headless_mode != "never":
                log("登录态已确认，切换到无头浏览器继续导出...")
                context.close()
                context = playwright.chromium.launch_persistent_context(
                    user_data_dir=str(profile_dir),
                    executable_path=str(browser_path),
                    headless=True,
                    args=["--start-maximized"],
                )
                page = context.pages[0] if context.pages else context.new_page()
                page.goto(content_url, wait_until="domcontentloaded", timeout=60_000)
                if page_requires_login(page):
                    log("无头模式登录态无效，切换可见浏览器重新登录...")
                    context.close()
                    context = playwright.chromium.launch_persistent_context(
                        user_data_dir=str(profile_dir),
                        executable_path=str(browser_path),
                        headless=False,
                        args=["--start-maximized"],
                    )
                    page = context.pages[0] if context.pages else context.new_page()
                    page.goto(config.url, wait_until="domcontentloaded", timeout=60_000)
                    wait_for_login(page, config.login_timeout, log)
        try:
            classroom_id, university_id, platform_id = parse_course_identity(page.url)
            origin = f"{urlparse(page.url).scheme}://{urlparse(page.url).netloc}"
            content_url = (
                f"{origin}/v2/web/studentLog/{classroom_id}"
                f"?university_id={university_id}&platform_id={platform_id}&classroom_id={classroom_id}&tab=content"
            )
            headers = {
                "xtbz": "ykt",
                "X-Client": "web",
                "uv-id": university_id,
                "university-id": university_id,
                "classroom-id": classroom_id,
                "Referer": content_url,
            }
            leaves, course_name = discover_leaves(context, page, content_url, headers, log)
            if config.max_lessons is not None:
                leaves = leaves[: config.max_lessons]
            lessons = []
            for index, leaf in enumerate(leaves, start=1):
                try:
                    lessons.append(map_leaf_to_lesson(page, content_url, leaf, index, len(leaves), log))
                except Exception as error:
                    skipped.append(str(leaf.get("name", "未知讲堂")))
                    log(f"  跳过: {error}")
            log(f"讲堂映射完成，共 {len(lessons)} 个，跳过 {len(skipped)} 个。")

            for lesson_index, lesson in enumerate(lessons, start=1):
                try:
                    lesson_manifest, slides = collect_lesson_slides(context, lesson, headers, log)
                except Exception as error:
                    skipped.append(lesson["name"])
                    log(f"  跳过讲堂 {lesson['name']}: {error}")
                    continue
                if not slides:
                    reason = f"{lesson_manifest['name']}（跳过原因：可见课件为 0 页）"
                    skipped.append(reason)
                    log(f"  {reason}")
                    continue
                folder_name = f"{lesson_index:02d}_{safe_name(lesson_manifest['name'])}"
                lesson_manifest["folder"] = folder_name
                lesson_dir = config.output_base / f"{safe_name(course_name)}_课件" / folder_name
                lesson_dir.mkdir(parents=True, exist_ok=True)
                planned_filenames = {
                    f"{slide_index:04d}_P{int(slide.get('index', 0)):03d}.jpg"
                    for slide_index, slide in enumerate(slides, start=1)
                }
                cleanup_lesson_downloads(lesson_dir, planned_filenames)
                for slide_index, slide in enumerate(slides, start=1):
                    filename = f"{slide_index:04d}_P{int(slide.get('index', 0)):03d}.jpg"
                    destination = lesson_dir / filename
                    download_file(context, slide["cover"], destination, {**headers, "Referer": lesson["url"]})
                    lesson_manifest["slides"].append(
                        {
                            "page": slide.get("index"),
                            "presentationId": slide["presentationId"],
                            "slideId": slide.get("id"),
                            "file": filename,
                            "url": slide["cover"],
                        }
                    )
                    if progress:
                        progress(slide_index, len(slides), lesson_manifest["name"])
                cleanup_lesson_downloads(lesson_dir, planned_filenames)
                (lesson_dir / "sources.json").write_text(
                    json.dumps(lesson_manifest, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                manifest.append(lesson_manifest)
                summary.append({"name": lesson_manifest["name"], "slides": len(slides), "folder": folder_name})
                total_slides += len(slides)
                log(f"  已保存 {len(slides)} 页")
        finally:
            context.close()
            if browser is not None:
                browser.close()

    if not manifest:
        raise ExportError("没有成功导出任何讲堂。")

    output_root = config.output_base / f"{safe_name(course_name)}_课件"
    (output_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_root / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_csv(manifest, output_root / "课件URL清单.csv")
    readme_lines = [
        f"{course_name} 课件存档",
        "",
        "说明:",
        "- 图片来自雨课堂课件接口返回的原始签名 URL。",
        "- 仅保存学生端标记为 visible 的页面。",
        "- 每讲一个文件夹，文件名包含顺序号与原课件页码。",
        "- sources.json 保存每页原始 URL; manifest.json 保存全部讲次索引。",
        "",
        *[f"{index:02d}. {item['name']} ({item['slides']} 页)" for index, item in enumerate(summary, start=1)],
        "",
    ]
    (output_root / "README.txt").write_text("\r\n".join(readme_lines), encoding="utf-8")

    report = {"lessons": len(manifest), "slides": total_slides, "skipped_lessons": skipped}
    if config.make_pdf:
        log("开始生成 PDF...")
        report.update(build_pdfs_with_friendly_error(output_root, manifest, log))
    (output_root / "校验报告.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    zip_path = None
    if config.make_zip:
        log("开始打包 ZIP...")
        zip_path = Path(shutil.make_archive(str(output_root), "zip", root_dir=str(output_root.parent), base_dir=output_root.name))
        log(f"打包完成: {zip_path}")
    log("步骤 3/4: 校验导出成果...")
    validate_output(output_root, manifest, config.make_pdf, zip_path, log)
    log("步骤 4/4: 执行可选后处理...")
    if config.obsidian_vault:
        export_to_obsidian(output_root, config.obsidian_vault, log)
    log(f"导出完成: {output_root}")
    write_log("=== export session finished ===")
    return ExportResult(output_root, zip_path, len(manifest), total_slides, skipped)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="雨课堂课件一键导出工具")
    parser.add_argument("--url", default="", help="课程链接")
    parser.add_argument("--output", default="", help="输出根目录")
    parser.add_argument("--browser", choices=["auto", "chrome", "edge"], default="auto")
    parser.add_argument("--login-timeout", type=int, default=600)
    parser.add_argument("--max-lessons", type=int, default=None, help="仅导出前 N 讲，用于测试")
    parser.add_argument("--no-pdf", action="store_true")
    parser.add_argument("--no-zip", action="store_true")
    parser.add_argument("--storage-state", default="", help="可选：Playwright storage_state JSON，用于自动化测试")
    parser.add_argument("--obsidian-vault", default="", help="导出后导入指定 Obsidian vault")
    parser.add_argument("--no-auto-install", action="store_true", help="关闭依赖自动安装")
    parser.add_argument(
        "--headless-mode",
        choices=["auto", "never"],
        default="auto",
        help="auto: 登录后无头运行; never: 始终可见浏览器",
    )
    parser.add_argument("--self-test", action="store_true")
    return parser.parse_args(argv)


def configure_console_encoding() -> None:
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    configure_console_encoding()
    args = parse_args(argv)
    if args.self_test:
        check_dependencies()
        print(f"Browser: {find_browser(args.browser)}")
        print("Self-test OK")
        return 0
    url = args.url or input("请粘贴雨课堂课程链接: ").strip()
    if not url:
        print("未提供课程链接。")
        return 2
    output = Path(args.output).expanduser() if args.output else default_output_base()
    config = ExportConfig(
        url=url,
        output_base=output,
        browser=args.browser,
        login_timeout=args.login_timeout,
        max_lessons=args.max_lessons,
        make_pdf=not args.no_pdf,
        make_zip=not args.no_zip,
        storage_state=args.storage_state or None,
        obsidian_vault=Path(args.obsidian_vault).expanduser() if args.obsidian_vault else None,
        auto_install=not args.no_auto_install,
        headless_mode=args.headless_mode,
    )
    try:
        result = export_course(config)
        print(json.dumps({
            "output": str(result.output_root),
            "zip": str(result.zip_path) if result.zip_path else None,
            "lessons": result.lessons,
            "slides": result.slides,
            "skipped": result.skipped_lessons,
        }, ensure_ascii=False, indent=2))
        return 0
    except Exception as error:
        log_exception(error)
        print(f"导出失败: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
