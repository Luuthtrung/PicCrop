"""Máy chủ cục bộ (127.0.0.1, 100% offline) phục vụ giao diện macOS 27 Liquid Glass & hộp thoại tệp gốc."""

from __future__ import annotations

import base64
import gc
import io
import json
import mimetypes
import os
import subprocess
import sys
import threading
import time
import urllib.parse
from collections import OrderedDict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from . import __app_name__, __version__
from .ai_crop import (
    AICropConfig,
    detect_document_corners_ai,
    list_ai_models,
    load_ai_config,
    save_ai_config,
    test_ai_connection,
)
from .models import ImageDocument, get_session_store
from .pdf_builder import (
    PAGE_SIZES_MM,
    PdfExportConfig,
    export_images_to_pdf,
    get_grid_dimensions,
    get_page_size_px,
    get_total_pages,
    render_pdf_page,
)
from .processor import (
    SUPPORTED_IMAGE_EXTENSIONS,
    adjust_image,
    apply_document_mode,
    auto_crop_borders,
    auto_crop_document,
    auto_crop_smart,
    auto_deskew,
    auto_orient_document,
    auto_tune,
    detect_document_corners,
    flip_horizontal,
    flip_vertical,
    load_image,
    rotate_180,
    rotate_90_ccw,
    rotate_90_cw,
    rotate_angle,
    save_image,
    warp_quad,
)

_BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEB_DIR = os.path.join(_BASE_DIR, "smart_doc_studio", "web")
if not os.path.isdir(WEB_DIR):
    WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


# ---------------------------------------------------------------------------
# Hộp thoại Mở / Lưu tệp gốc của hệ điều hành (macOS Finder & Windows Explorer)
# ---------------------------------------------------------------------------


def _osascript(script: str) -> Optional[str]:
    try:
        proc = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            return None
        return proc.stdout.strip()
    except Exception:
        return None


def native_open_images_dialog(title: str = "Chọn ảnh") -> List[str]:
    """Mở hộp thoại chọn nhiều ảnh gốc của hệ điều hành."""
    if sys.platform == "darwin":
        safe_title = title.replace('"', '\\"')
        script = (
            f'set chosenFiles to choose file with prompt "{safe_title}" '
            'of type {"public.image"} with multiple selections allowed\n'
            'set outList to {}\n'
            'repeat with f in chosenFiles\n'
            '  set end of outList to POSIX path of f\n'
            'end repeat\n'
            'set AppleScript\'s text item delimiters to linefeed\n'
            'return outList as text'
        )
        res = _osascript(script)
        if not res:
            return []
        return [line.strip() for line in res.splitlines() if line.strip()]

    # Windows / Linux: dùng tkinter filedialog gốc
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        exts = " ".join(f"*{e}" for e in SUPPORTED_IMAGE_EXTENSIONS)
        paths = filedialog.askopenfilenames(
            title=title,
            filetypes=[
                ("Tất cả tệp ảnh", exts),
                ("JPEG", "*.jpg *.jpeg"),
                ("PNG", "*.png"),
                ("WEBP", "*.webp"),
                ("TIFF / BMP", "*.tif *.tiff *.bmp"),
            ],
        )
        return list(paths) if paths else []
    finally:
        root.destroy()


def native_save_file_dialog(
    title: str,
    default_name: str,
    initial_dir: Optional[str] = None,
    filetypes: Optional[List[Tuple[str, str]]] = None,
) -> Optional[str]:
    """Mở hộp thoại Lưu tệp gốc của hệ điều hành."""
    if sys.platform == "darwin":
        safe_title = title.replace('"', '\\"')
        safe_name = default_name.replace('"', '\\"')
        loc_part = ""
        if initial_dir and os.path.isdir(initial_dir):
            safe_dir = initial_dir.replace('"', '\\"')
            loc_part = f' default location (POSIX file "{safe_dir}")'
        script = (
            f'set destFile to choose file name with prompt "{safe_title}" '
            f'default name "{safe_name}"{loc_part}\n'
            'return POSIX path of destFile'
        )
        return _osascript(script)

    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        ext = os.path.splitext(default_name)[1] or ".png"
        path = filedialog.asksaveasfilename(
            title=title,
            initialdir=initial_dir or os.path.expanduser("~"),
            initialfile=default_name,
            defaultextension=ext,
            filetypes=filetypes or [("Tất cả tệp", "*.*")],
        )
        return path or None
    finally:
        root.destroy()


def native_choose_folder_dialog(title: str = "Chọn thư mục lưu ảnh") -> Optional[str]:
    if sys.platform == "darwin":
        safe_title = title.replace('"', '\\"')
        script = f'return POSIX path of (choose folder with prompt "{safe_title}")'
        return _osascript(script)

    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return filedialog.askdirectory(title=title) or None
    finally:
        root.destroy()


# ---------------------------------------------------------------------------
# Trạng thái ứng dụng (Thread-safe Session State)
# ---------------------------------------------------------------------------


class StudioState:
    """Quản lý toàn bộ ảnh, cấu hình và thao tác chỉnh sửa ở phía Python."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.documents: List[ImageDocument] = []
        self.selected_index: int = -1
        self.auto_crop_on_open: bool = False
        self.crop_tolerance: int = 24
        self.save_quality: int = 100
        self.ai_config: AICropConfig = load_ai_config()
        self.last_heartbeat: float = time.time()
        self.last_activity: float = time.time()
        self.client_connected: bool = False
        # Bộ nhớ đệm ảnh thu nhỏ giới hạn (tối đa 48 ảnh × ~18 KB ≈ < 1 MB RAM)
        self._thumb_cache: "OrderedDict[Tuple[str, str, int, int], bytes]" = OrderedDict()

    def clear_thumb_cache(self, doc_id: Optional[str] = None) -> None:
        with self.lock:
            if doc_id is None:
                self._thumb_cache.clear()
            else:
                for key in [k for k in self._thumb_cache if k[0] == doc_id]:
                    self._thumb_cache.pop(key, None)

    def get_doc_by_id(self, doc_id: str) -> Optional[ImageDocument]:
        for d in self.documents:
            if d.doc_id == doc_id:
                return d
        return None

    def current_doc(self) -> Optional[ImageDocument]:
        if 0 <= self.selected_index < len(self.documents):
            return self.documents[self.selected_index]
        return None

    def serialize(self, message: str = "") -> Dict[str, Any]:
        with self.lock:
            return {
                "appName": __app_name__,
                "version": __version__,
                "platform": sys.platform,
                "documents": [d.to_meta(i) for i, d in enumerate(self.documents)],
                "selectedIndex": self.selected_index,
                "settings": {
                    "autoCropOnOpen": self.auto_crop_on_open,
                    "cropTolerance": self.crop_tolerance,
                    "saveQuality": self.save_quality,
                },
                "aiCrop": self.ai_config.to_public_dict(),
                "pageSizes": list(PAGE_SIZES_MM.keys()),
                "message": message,
            }

    def detect_corners_hybrid(
        self,
        img: Image.Image,
    ) -> Tuple[Optional[np.ndarray], float, str, Optional[str]]:
        """Nhận diện 4 góc ưu tiên Vision AI (nếu bật & cấu hình), tự fallback sang OpenCV offline khi lỗi mạng."""
        with self.lock:
            ai_cfg = AICropConfig(
                enabled=self.ai_config.enabled,
                api_key=self.ai_config.api_key,
                model=self.ai_config.model,
                refine_edges=self.ai_config.refine_edges,
                timeout_sec=self.ai_config.timeout_sec,
            )
            tol = self.crop_tolerance

        ai_warning: Optional[str] = None
        if ai_cfg.is_ready():
            try:
                quad, conf, method = detect_document_corners_ai(img, ai_cfg)
                if quad is not None:
                    return quad, conf, method, None
                # Nếu AI bảo ảnh không phải tài liệu cần cắt phối cảnh, kiểm tra viền phẳng cơ bản
                _, box = auto_crop_borders(img, tolerance=tol, padding=4)
                w, h = img.size
                if box != (0, 0, w, h):
                    l, t, r, b = box
                    rect_q = np.array([[l, t], [r, t], [r, b], [l, b]], dtype=np.float32)
                    return rect_q, 0.85, "borders", None
                return None, conf, method, None
            except Exception as exc:
                ai_warning = f"AI API lỗi ({exc}) — đã tự chuyển sang nhận diện offline"

        quad, conf, method = detect_document_corners(img, tolerance=tol)
        return quad, conf, method, ai_warning

    def _normalize_quad(self, quad: Optional[np.ndarray], w: int, h: int) -> Optional[List[List[float]]]:
        if quad is None:
            return None
        pts = np.asarray(quad, dtype=np.float32).reshape(4, 2)
        return [
            [round(float(np.clip(x / max(1, w), 0.0, 1.0)), 5), round(float(np.clip(y / max(1, h), 0.0, 1.0)), 5)]
            for x, y in pts
        ]

    def _ingest_image(
        self,
        img: Image.Image,
        file_path: Optional[str],
        display_name: Optional[str] = None,
    ) -> Tuple[ImageDocument, bool, str]:
        doc = ImageDocument.from_file(file_path, img, display_name=display_name)
        ow, oh = doc.original.size
        did_crop = False
        used_method = ""

        if self.auto_crop_on_open:
            quad, _, method, _ = self.detect_corners_hybrid(doc.original)
            doc.detected_quad = self._normalize_quad(quad, ow, oh)
            if quad is not None:
                if method == "borders":
                    cropped, _ = auto_crop_borders(doc.original, tolerance=self.crop_tolerance, padding=4)
                else:
                    cropped = warp_quad(doc.original, quad)
                if cropped.size != doc.original.size:
                    doc.apply_edit(cropped)
                    doc.auto_cropped = True
                    did_crop = True
                    used_method = method
        return doc, did_crop, used_method

    def add_paths(self, paths: List[str], replace: bool = False) -> Tuple[int, int, List[str]]:
        loaded = 0
        cropped_cnt = 0
        errors: List[str] = []

        # Mở rộng nếu người dùng chọn cả thư mục (hoặc dùng Cmd/Ctrl+A chọn kèm thư mục)
        expanded_paths: List[str] = []
        seen = set()
        for raw_p in paths:
            if os.path.isdir(raw_p):
                try:
                    entries = sorted(os.listdir(raw_p))
                except OSError:
                    continue
                for fname in entries:
                    full = os.path.join(raw_p, fname)
                    if os.path.isfile(full) and os.path.splitext(fname)[1].lower() in SUPPORTED_IMAGE_EXTENSIONS:
                        if full not in seen:
                            seen.add(full)
                            expanded_paths.append(full)
            elif os.path.isfile(raw_p):
                if os.path.splitext(raw_p)[1].lower() in SUPPORTED_IMAGE_EXTENSIONS and raw_p not in seen:
                    seen.add(raw_p)
                    expanded_paths.append(raw_p)

        # Đọc siêu nhẹ từ đĩa khi không bật auto_crop_on_open (0 MB pixel trong RAM)
        ingested: List[Tuple[ImageDocument, bool]] = []
        for path in expanded_paths:
            try:
                if not self.auto_crop_on_open:
                    doc = ImageDocument.from_disk_path(path)
                    ingested.append((doc, False))
                else:
                    img = load_image(path)
                    doc, did_crop, _ = self._ingest_image(img, file_path=path)
                    del img
                    ingested.append((doc, did_crop))
            except Exception as exc:
                errors.append(f"{os.path.basename(path)}: {exc}")

        with self.lock:
            if replace:
                for old in self.documents:
                    old.dispose()
                self.documents.clear()
                self._thumb_cache.clear()
                self.selected_index = -1
            first_new = len(self.documents)
            for doc, did_crop in ingested:
                self.documents.append(doc)
                loaded += 1
                if did_crop:
                    cropped_cnt += 1
            if loaded > 0 and self.selected_index < 0:
                self.selected_index = first_new

        if replace:
            gc.collect()

        return loaded, cropped_cnt, errors

    def add_uploaded_files(self, files: List[Dict[str, str]], replace: bool = False) -> Tuple[int, int, List[str]]:
        loaded = 0
        cropped_cnt = 0
        errors: List[str] = []

        ingested: List[Tuple[ImageDocument, bool]] = []
        for item in files:
            name = item.get("name", "image.png")
            data_url = item.get("dataUrl", "")
            try:
                b64 = data_url.split(",", 1)[1] if "," in data_url else data_url
                raw = base64.b64decode(b64)
                with Image.open(io.BytesIO(raw)) as opened:
                    opened = ImageOps.exif_transpose(opened)
                    if opened.mode in ("RGBA", "LA"):
                        bg = Image.new("RGB", opened.size, (255, 255, 255))
                        bg.paste(opened.convert("RGBA"), mask=opened.convert("RGBA").split()[3])
                        img = bg
                    else:
                        img = opened.convert("RGB").copy()
                doc, did_crop, _ = self._ingest_image(img, file_path=None, display_name=name)
                del img
                ingested.append((doc, did_crop))
            except Exception as exc:
                errors.append(f"{name}: {exc}")

        with self.lock:
            if replace:
                for old in self.documents:
                    old.dispose()
                self.documents.clear()
                self._thumb_cache.clear()
                self.selected_index = -1
            first_new = len(self.documents)
            for doc, did_crop in ingested:
                self.documents.append(doc)
                loaded += 1
                if did_crop:
                    cropped_cnt += 1
            if loaded > 0 and self.selected_index < 0:
                self.selected_index = first_new

        if replace:
            gc.collect()

        return loaded, cropped_cnt, errors


def _encode_image_from_path_fast(src_path: str, max_dim: int, quality: int = 86) -> bytes:
    """Đọc và thu nhỏ trực tiếp từ đĩa bằng JPEG draft() giảm tới 16× RAM khi hiển thị lưới."""
    with Image.open(src_path) as im:
        if getattr(im, "format", None) == "JPEG" and max(im.size) > max_dim * 2:
            try:
                im.draft("RGB", (max_dim * 2, max_dim * 2))
            except Exception:
                pass
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA"):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            rgba = im.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            work = bg
        else:
            work = im.convert("RGB")
        if max(work.size) > max_dim:
            work.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        work.save(buf, format="JPEG", quality=quality)
        return buf.getvalue()


def _encode_image_bytes(img: Image.Image, max_dim: Optional[int] = None, fmt: str = "JPEG", quality: int = 90) -> bytes:
    work = img
    if max_dim and max(work.size) > max_dim:
        work = work.copy()
        work.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    if fmt.upper() == "PNG":
        work.convert("RGB").save(buf, format="PNG", optimize=False)
    else:
        work.convert("RGB").save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _parse_pdf_config(payload: Dict[str, Any]) -> PdfExportConfig:
    layout = int(payload.get("imagesPerPage", 1))
    if layout not in (1, 2, 4, 6):
        layout = 1
    page_size = str(payload.get("pageSize", "A4"))
    if page_size not in PAGE_SIZES_MM:
        page_size = "A4"
    orientation = "landscape" if str(payload.get("orientation", "portrait")).lower() == "landscape" else "portrait"
    dpi = int(payload.get("dpi", 200))
    dpi = max(72, min(400, dpi))
    margin_mm = float(payload.get("marginMm", 10.0))
    spacing_mm = float(payload.get("spacingMm", 5.0))
    fit_mode = "cover" if str(payload.get("fitMode", "contain")) == "cover" else "contain"
    return PdfExportConfig(
        images_per_page=layout,
        page_size=page_size,
        orientation=orientation,
        dpi=dpi,
        margin_mm=max(0.0, min(40.0, margin_mm)),
        spacing_mm=max(0.0, min(30.0, spacing_mm)),
        fit_mode=fit_mode,
        auto_rotate_cell=bool(payload.get("autoRotateCell", False)),
        draw_border=bool(payload.get("drawBorder", False)),
        show_page_numbers=bool(payload.get("showPageNumbers", False)),
    )


def create_server(
    state: Optional[StudioState] = None,
    port: int = 0,
    shutdown_event: Optional[threading.Event] = None,
) -> Tuple[ThreadingHTTPServer, StudioState]:
    """Khởi tạo máy chủ HTTP cục bộ chạy 100% offline trên 127.0.0.1."""
    studio = state or StudioState()
    stop_evt = shutdown_event or threading.Event()

    class RequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            # Tắt log console thừa để giữ terminal sạch
            return

        def _send_json(self, data: Any, status: int = 200) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, raw: bytes, content_type: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            body = self.rfile.read(length)
            return json.loads(body.decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == "/api/state":
                self._send_json(studio.serialize())
                return

            if path.startswith("/api/image/"):
                parts = path.strip("/").split("/")
                # /api/image/<doc_id>/<kind>
                if len(parts) == 4:
                    _, _, doc_id, kind = parts
                    max_dim = 140 if kind == "thumb" else int(qs.get("max", ["1600"])[0])
                    quality = 80 if kind == "thumb" else (85 if max_dim <= 520 else 91)

                    with studio.lock:
                        doc = studio.get_doc_by_id(doc_id)
                        if doc is None:
                            self._send_json({"error": "Không tìm thấy ảnh"}, status=404)
                            return
                        ver = doc.version
                        cache_key = (doc_id, kind, ver, max_dim)
                        if max_dim <= 520:
                            cached = studio._thumb_cache.get(cache_key)
                            if cached is not None:
                                studio._thumb_cache.move_to_end(cache_key)
                                self._send_bytes(cached, "image/jpeg")
                                return
                        src_path = doc.original_source_path() if kind == "original" else doc.current_source_path()

                    # Đọc trực tiếp bằng JPEG draft() nếu là thumbnail / ảnh lưới chưa nạp vào RAM nóng
                    if src_path and os.path.isfile(src_path) and max_dim <= 520:
                        raw = _encode_image_from_path_fast(src_path, max_dim=max_dim, quality=quality)
                    else:
                        with studio.lock:
                            doc = studio.get_doc_by_id(doc_id)
                            if doc is None:
                                self._send_json({"error": "Không tìm thấy ảnh"}, status=404)
                                return
                            img_copy = doc.original if kind == "original" else doc.current
                        raw = _encode_image_bytes(img_copy, max_dim=max_dim, fmt="JPEG", quality=quality)
                        del img_copy

                    if max_dim <= 520:
                        with studio.lock:
                            studio._thumb_cache[cache_key] = raw
                            studio._thumb_cache.move_to_end(cache_key)
                            while len(studio._thumb_cache) > 48:
                                studio._thumb_cache.popitem(last=False)

                    self._send_bytes(raw, "image/jpeg")
                    return

            # Phục vụ tài nguyên tĩnh cục bộ (HTML/CSS/JS) từ smart_doc_studio/web/
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            full_path = os.path.normpath(os.path.join(WEB_DIR, rel))
            if not full_path.startswith(os.path.normpath(WEB_DIR)) or not os.path.isfile(full_path):
                self._send_json({"error": "Not found"}, status=404)
                return

            ctype, _ = mimetypes.guess_type(full_path)
            with open(full_path, "rb") as f:
                data = f.read()
            self._send_bytes(data, ctype or "application/octet-stream")

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                payload = self._read_json()
            except Exception as exc:
                self._send_json({"error": f"JSON không hợp lệ: {exc}"}, status=400)
                return

            try:
                if path == "/api/heartbeat":
                    now = time.time()
                    studio.last_heartbeat = now
                    studio.client_connected = True
                    # Tự động xả bớt bộ đệm ảnh full-res trong RAM khi người dùng nhàn rỗi > 25 giây
                    if now - studio.last_activity > 25.0:
                        get_session_store().trim_ram()
                        studio.last_activity = now
                    self._send_json({"ok": True})
                    return

                studio.last_activity = time.time()

                if path == "/api/shutdown":
                    self._send_json({"ok": True})
                    get_session_store().cleanup()
                    stop_evt.set()
                    return

                if path == "/api/settings":
                    with studio.lock:
                        if "autoCropOnOpen" in payload:
                            studio.auto_crop_on_open = bool(payload["autoCropOnOpen"])
                        if "cropTolerance" in payload:
                            studio.crop_tolerance = int(np.clip(int(payload["cropTolerance"]), 8, 60))
                        if "saveQuality" in payload:
                            studio.save_quality = int(np.clip(int(payload["saveQuality"]), 50, 100))
                    self._send_json(studio.serialize("Đã cập nhật cài đặt."))
                    return

                if path == "/api/open-dialog":
                    replace = bool(payload.get("replace", True))
                    paths = native_open_images_dialog("Mở ảnh" if replace else "Thêm ảnh")
                    if not paths:
                        self._send_json(studio.serialize())
                        return
                    loaded, cropped_cnt, errs = studio.add_paths(paths, replace=replace)
                    msg = f"Đã mở {loaded} ảnh"
                    if cropped_cnt > 0:
                        msg += f" và tự động crop mép {cropped_cnt} ảnh"
                    if errs:
                        msg += f" ({len(errs)} lỗi)"
                    self._send_json(studio.serialize(msg))
                    return

                if path == "/api/open-paths":
                    replace = bool(payload.get("replace", True))
                    paths = [str(p) for p in payload.get("paths", []) if p]
                    if not paths:
                        self._send_json(studio.serialize())
                        return
                    loaded, cropped_cnt, errs = studio.add_paths(paths, replace=replace)
                    msg = f"Đã mở {loaded} ảnh"
                    if cropped_cnt > 0:
                        msg += f" và tự động crop mép {cropped_cnt} ảnh"
                    if errs:
                        msg += f" ({len(errs)} lỗi)"
                    self._send_json(studio.serialize(msg))
                    return

                if path == "/api/upload":
                    replace = bool(payload.get("replace", False))
                    files = payload.get("files", [])
                    loaded, cropped_cnt, errs = studio.add_uploaded_files(files, replace=replace)
                    msg = f"Đã tải {loaded} ảnh"
                    if cropped_cnt > 0:
                        msg += f" • Tự động crop {cropped_cnt} ảnh"
                    if errs:
                        msg += f" ({len(errs)} lỗi)"
                    self._send_json(studio.serialize(msg))
                    return

                if path == "/api/select":
                    idx = int(payload.get("index", -1))
                    with studio.lock:
                        if 0 <= idx < len(studio.documents):
                            studio.selected_index = idx
                    self._send_json(studio.serialize())
                    return

                if path == "/api/reorder":
                    from_idx = int(payload.get("fromIndex", -1))
                    to_idx = int(payload.get("toIndex", -1))
                    with studio.lock:
                        n = len(studio.documents)
                        if 0 <= from_idx < n and 0 <= to_idx < n and from_idx != to_idx:
                            item = studio.documents.pop(from_idx)
                            studio.documents.insert(to_idx, item)
                            studio.selected_index = to_idx
                    self._send_json(studio.serialize("Đã cập nhật thứ tự ảnh."))
                    return

                if path == "/api/remove":
                    idx = int(payload.get("index", studio.selected_index))
                    with studio.lock:
                        if 0 <= idx < len(studio.documents):
                            removed = studio.documents.pop(idx)
                            removed.dispose()
                            studio.clear_thumb_cache(removed.doc_id)
                            if not studio.documents:
                                studio.selected_index = -1
                            else:
                                studio.selected_index = min(studio.selected_index, len(studio.documents) - 1)
                            msg = f"Đã xóa '{removed.display_name}'."
                        else:
                            msg = ""
                    gc.collect()
                    self._send_json(studio.serialize(msg))
                    return

                if path == "/api/remove-many":
                    ids_set = {str(i) for i in payload.get("ids", [])}
                    with studio.lock:
                        kept = []
                        removed_cnt = 0
                        for d in studio.documents:
                            if d.doc_id in ids_set:
                                d.dispose()
                                studio.clear_thumb_cache(d.doc_id)
                                removed_cnt += 1
                            else:
                                kept.append(d)
                        studio.documents = kept
                        if not studio.documents:
                            studio.selected_index = -1
                        else:
                            studio.selected_index = min(studio.selected_index, len(studio.documents) - 1)
                    gc.collect()
                    self._send_json(studio.serialize(f"Đã xóa {removed_cnt} ảnh đã chọn."))
                    return

                if path == "/api/delete-files":
                    ids_set = {str(i) for i in payload.get("ids", [])}
                    with studio.lock:
                        if not ids_set:
                            cur = studio.current_doc()
                            if cur is not None:
                                ids_set.add(cur.doc_id)
                        targets = [d for d in studio.documents if d.doc_id in ids_set]

                    if not targets:
                        self._send_json({"error": "Chưa chọn ảnh nào để xóa khỏi máy tính."}, status=400)
                        return

                    deleted_disk = 0
                    no_disk_path = 0
                    errors: List[str] = []
                    deleted_ids = set()

                    for d in targets:
                        fpath = d.file_path
                        if fpath and os.path.isfile(fpath):
                            try:
                                os.remove(fpath)
                                deleted_disk += 1
                                deleted_ids.add(d.doc_id)
                            except OSError as exc:
                                errors.append(f"{d.display_name}: {exc}")
                        else:
                            no_disk_path += 1
                            deleted_ids.add(d.doc_id)

                    with studio.lock:
                        kept = []
                        for d in studio.documents:
                            if d.doc_id in deleted_ids:
                                d.dispose()
                                studio.clear_thumb_cache(d.doc_id)
                            else:
                                kept.append(d)
                        studio.documents = kept
                        if not studio.documents:
                            studio.selected_index = -1
                        else:
                            studio.selected_index = min(studio.selected_index, len(studio.documents) - 1)

                    gc.collect()
                    if deleted_disk > 0:
                        msg = (
                            f"Đã xóa trực tiếp {deleted_disk} tệp gốc khỏi máy tính."
                            if deleted_disk > 1
                            else f"Đã xóa trực tiếp tệp gốc khỏi máy tính."
                        )
                    elif no_disk_path > 0:
                        msg = f"Đã gỡ {no_disk_path} ảnh khỏi danh sách (ảnh không có tệp gốc trên ổ đĩa)."
                    else:
                        msg = ""
                    if errors:
                        msg = (msg + " " if msg else "") + f"Lỗi xóa {len(errors)} tệp: {errors[0]}"
                    self._send_json(
                        {
                            **studio.serialize(msg),
                            "deletedFromDisk": deleted_disk,
                            "errors": errors,
                        }
                    )
                    return

                if path == "/api/rename":
                    doc_id = str(payload.get("id", ""))
                    raw_name = str(payload.get("newName", "")).strip()
                    if not raw_name:
                        self._send_json({"error": "Tên tệp không được để trống."}, status=400)
                        return
                    # Loại bỏ ký tự đường dẫn không hợp lệ
                    safe_name = os.path.basename(raw_name).replace("/", "_").replace("\\", "_").strip()
                    if not safe_name or safe_name in (".", ".."):
                        self._send_json({"error": "Tên tệp không hợp lệ."}, status=400)
                        return

                    with studio.lock:
                        doc = studio.get_doc_by_id(doc_id) if doc_id else studio.current_doc()
                        if doc is None:
                            self._send_json({"error": "Không tìm thấy ảnh cần đổi tên."}, status=404)
                            return

                        old_ext = os.path.splitext(doc.display_name)[1] or ".png"
                        new_stem, new_ext = os.path.splitext(safe_name)
                        if not new_ext:
                            final_name = f"{safe_name}{old_ext}"
                        else:
                            final_name = safe_name

                        if final_name == doc.display_name:
                            self._send_json(studio.serialize("Tên tệp không thay đổi."))
                            return

                        if doc.file_path and os.path.isfile(doc.file_path):
                            parent_dir = os.path.dirname(doc.file_path)
                            new_full_path = os.path.join(parent_dir, final_name)
                            if os.path.exists(new_full_path) and os.path.abspath(new_full_path) != os.path.abspath(doc.file_path):
                                self._send_json({"error": f"Đã tồn tại tệp '{final_name}' trong cùng thư mục."}, status=409)
                                return
                            old_full_path = doc.file_path
                            os.rename(old_full_path, new_full_path)
                            doc.file_path = new_full_path
                            doc._store.update_external_path(old_full_path, new_full_path)

                        doc.display_name = final_name
                    self._send_json(studio.serialize(f"Đã đổi tên thành '{final_name}'."))
                    return

                if path == "/api/clear":
                    with studio.lock:
                        for d in studio.documents:
                            d.dispose()
                        studio.documents.clear()
                        studio._thumb_cache.clear()
                        studio.selected_index = -1
                    gc.collect()
                    self._send_json(studio.serialize("Đã xóa toàn bộ danh sách ảnh."))
                    return

                if path == "/api/ai-config":
                    with studio.lock:
                        cfg = studio.ai_config
                        if "enabled" in payload:
                            cfg.enabled = bool(payload["enabled"])
                        if payload.get("clearApiKey"):
                            cfg.api_key = ""
                        elif "apiKey" in payload and str(payload["apiKey"]).strip():
                            cfg.api_key = str(payload["apiKey"]).strip()
                        if "model" in payload:
                            cfg.model = str(payload["model"]).strip()
                        if "refineEdges" in payload:
                            cfg.refine_edges = bool(payload["refineEdges"])
                        save_ai_config(cfg)
                        status_txt = (
                            f"Đã bật Vision AI ({cfg.effective_model()})."
                            if cfg.is_ready()
                            else "Đã lưu cấu hình Vision AI (đang dùng nhận diện offline)."
                        )
                    self._send_json(studio.serialize(status_txt))
                    return

                if path == "/api/ai-models":
                    with studio.lock:
                        base_cfg = studio.ai_config
                        q_cfg = AICropConfig(
                            enabled=True,
                            api_key=str(payload.get("apiKey", "")).strip() or base_cfg.effective_api_key(),
                        )
                    models = list_ai_models(q_cfg)
                    self._send_json({"models": models})
                    return

                if path == "/api/ai-test":
                    with studio.lock:
                        base_cfg = studio.ai_config
                        test_cfg = AICropConfig(
                            enabled=True,
                            api_key=str(payload.get("apiKey", "")).strip() or base_cfg.effective_api_key(),
                            model=str(payload.get("model", "")).strip() or base_cfg.effective_model(),
                            refine_edges=bool(payload.get("refineEdges", base_cfg.refine_edges)),
                        )
                    result = test_ai_connection(test_cfg)
                    self._send_json(result)
                    return

                if path == "/api/detect-corners":
                    source = str(payload.get("source", "original"))
                    with studio.lock:
                        doc = studio.current_doc()
                        if doc is None:
                            self._send_json({"error": "Chưa có ảnh nào"}, status=400)
                            return
                        target_img = doc.original.copy() if source == "original" else doc.current.copy()

                    quad, conf, method, warning = studio.detect_corners_hybrid(target_img)
                    w, h = target_img.size
                    if quad is not None:
                        norm_quad = studio._normalize_quad(quad, w, h)
                    else:
                        norm_quad = [[0.06, 0.06], [0.94, 0.06], [0.94, 0.94], [0.06, 0.94]]

                    with studio.lock:
                        doc = studio.current_doc()
                        if doc is not None and source == "original" and quad is not None:
                            doc.detected_quad = norm_quad

                    self._send_json(
                        {
                            "quad": norm_quad,
                            "detected": quad is not None,
                            "confidence": round(conf, 3),
                            "method": method,
                            "usedAi": method.startswith("ai_"),
                            "warning": warning,
                            "width": w,
                            "height": h,
                        }
                    )
                    return

                if path == "/api/apply-quad-crop":
                    norm_quad = payload.get("quad")
                    source = str(payload.get("source", "original"))
                    if not norm_quad or len(norm_quad) != 4:
                        self._send_json({"error": "Thiếu tọa độ 4 góc hợp lệ"}, status=400)
                        return

                    with studio.lock:
                        doc = studio.current_doc()
                        if doc is None:
                            self._send_json({"error": "Chưa có ảnh nào"}, status=400)
                            return
                        base_img = doc.original.copy() if source == "original" else doc.current.copy()
                        bw, bh = base_img.size
                        px_quad = [[float(pt[0]) * bw, float(pt[1]) * bh] for pt in norm_quad]
                        warped = warp_quad(base_img, px_quad)
                        doc.apply_edit(warped)
                        doc.auto_cropped = True
                        if source == "original":
                            doc.detected_quad = [[float(pt[0]), float(pt[1])] for pt in norm_quad]
                        msg = f"Đã crop & nắn phẳng 4 góc ({doc.size_label} px)"
                    self._send_json(studio.serialize(msg))
                    return

                if path == "/api/edit":
                    op = str(payload.get("op", ""))
                    target_ids = payload.get("targetIds") or []
                    with studio.lock:
                        if target_ids:
                            id_set = {str(i) for i in target_ids}
                            targets = [d for d in studio.documents if d.doc_id in id_set]
                        else:
                            cur = studio.current_doc()
                            targets = [cur] if cur is not None else []
                        tol = studio.crop_tolerance

                    if not targets:
                        self._send_json({"error": "Chưa có ảnh nào được chọn"}, status=400)
                        return

                    multi = len(targets) > 1
                    doc_mode_all_active = False
                    auto_tune_all_active = False
                    if op == "doc_mode":
                        req_mode = str(payload.get("mode", "magic_color"))
                        doc_mode_all_active = all(
                            d.active_doc_mode == req_mode and d.pre_doc_image is not None for d in targets
                        )
                    elif op == "auto_tune":
                        auto_tune_all_active = all(
                            d.auto_tuned and d.pre_tune_image is not None for d in targets
                        )
                    msg = ""
                    for doc in targets:
                        if op == "undo":
                            with studio.lock:
                                if doc.undo():
                                    msg = f"Đã hoàn tác ({len(targets)} ảnh)." if multi else "Đã hoàn tác."
                        elif op == "redo":
                            with studio.lock:
                                if doc.redo():
                                    msg = f"Đã làm lại ({len(targets)} ảnh)." if multi else "Đã làm lại."
                        elif op == "reset":
                            with studio.lock:
                                doc.reset_to_original()
                            msg = f"Đã khôi phục ảnh gốc ({len(targets)} ảnh)." if multi else "Đã khôi phục ảnh gốc."
                        elif op == "auto_crop_smart":
                            from_orig = bool(payload.get("fromOriginal", False))
                            src_img = doc.original.copy() if from_orig else doc.current.copy()
                            quad, _, method, warning = studio.detect_corners_hybrid(src_img)
                            did_crop = False
                            res = src_img
                            if quad is not None:
                                res = (
                                    auto_crop_borders(src_img, tolerance=tol, padding=4)[0]
                                    if method == "borders"
                                    else warp_quad(src_img, quad)
                                )
                                did_crop = res.size != src_img.size or from_orig

                            # Tự động kiểm tra & xoay ảnh về đúng chiều đọc (0°/90°/180°/270° + cân nghiêng nhẹ)
                            oriented, rot_deg, skew_deg = auto_orient_document(
                                res,
                                deskew=(method == "borders" or not did_crop),
                            )
                            did_orient = rot_deg != 0 or abs(skew_deg) >= 0.6
                            final_img = oriented if did_orient else res

                            if did_crop or did_orient:
                                with studio.lock:
                                    doc.apply_edit(final_img)
                                    if did_crop:
                                        doc.auto_cropped = True
                                        if from_orig and quad is not None:
                                            doc.detected_quad = studio._normalize_quad(quad, src_img.width, src_img.height)
                                if multi:
                                    msg = f"Đã Crop ảnh tự động ({len(targets)} ảnh)."
                                else:
                                    orient_note = f" & xoay {rot_deg}°" if rot_deg else (" & cân thẳng" if did_orient else "")
                                    prefix = "Đã Crop ảnh tự động" if did_crop else "Đã tự động xoay đúng chiều"
                                    msg = (
                                        f"{prefix}{orient_note} ({doc.size_label} px)"
                                        if did_crop
                                        else f"{prefix} ({rot_deg}° • {doc.size_label} px)"
                                    )
                            elif not multi:
                                msg = warning or "Ảnh đã gọn và đúng chiều, bạn có thể mở 'Chỉnh 4 góc' để tinh chỉnh thủ công."
                        elif op == "auto_crop_borders":
                            res, _ = auto_crop_borders(doc.current, tolerance=tol, padding=4)
                            if res.size != doc.current.size:
                                with studio.lock:
                                    doc.apply_edit(res)
                                msg = f"Đã cắt viền {len(targets)} ảnh." if multi else f"Đã tự động cắt viền ({doc.size_label} px)"
                            elif not multi:
                                msg = "Không phát hiện thêm viền thừa."
                        elif op == "auto_crop_document":
                            res, warped = auto_crop_document(doc.current, fallback_tolerance=tol)
                            if warped or res.size != doc.current.size:
                                with studio.lock:
                                    doc.apply_edit(res)
                                msg = f"Đã tách trang {len(targets)} ảnh." if multi else f"Đã tách trang ({doc.size_label} px)"
                            elif not multi:
                                msg = "Không phát hiện khung trang mới — hãy thử 'Chỉnh 4 góc'."
                        elif op == "rotate_cw":
                            out = rotate_90_cw(doc.current)
                            new_pre = rotate_90_cw(doc.pre_doc_image) if doc.pre_doc_image is not None else None
                            new_tune = rotate_90_cw(doc.pre_tune_image) if doc.pre_tune_image is not None else None
                            with studio.lock:
                                doc.apply_edit(
                                    out,
                                    keep_doc_mode=True,
                                    new_pre_doc_image=new_pre,
                                    keep_auto_tune=True,
                                    new_pre_tune_image=new_tune,
                                )
                            msg = f"Đã xoay phải 90° ({len(targets)} ảnh)." if multi else "Đã xoay phải 90°."
                        elif op == "rotate_ccw":
                            out = rotate_90_ccw(doc.current)
                            new_pre = rotate_90_ccw(doc.pre_doc_image) if doc.pre_doc_image is not None else None
                            new_tune = rotate_90_ccw(doc.pre_tune_image) if doc.pre_tune_image is not None else None
                            with studio.lock:
                                doc.apply_edit(
                                    out,
                                    keep_doc_mode=True,
                                    new_pre_doc_image=new_pre,
                                    keep_auto_tune=True,
                                    new_pre_tune_image=new_tune,
                                )
                            msg = f"Đã xoay trái 90° ({len(targets)} ảnh)." if multi else "Đã xoay trái 90°."
                        elif op == "rotate_180":
                            out = rotate_180(doc.current)
                            new_pre = rotate_180(doc.pre_doc_image) if doc.pre_doc_image is not None else None
                            new_tune = rotate_180(doc.pre_tune_image) if doc.pre_tune_image is not None else None
                            with studio.lock:
                                doc.apply_edit(
                                    out,
                                    keep_doc_mode=True,
                                    new_pre_doc_image=new_pre,
                                    keep_auto_tune=True,
                                    new_pre_tune_image=new_tune,
                                )
                            msg = f"Đã xoay 180° ({len(targets)} ảnh)." if multi else "Đã xoay 180°."
                        elif op == "rotate_angle":
                            angle = float(payload.get("angle", 0.0))
                            if abs(angle) >= 0.1:
                                out = rotate_angle(doc.current, angle, expand=True)
                                new_pre = (
                                    rotate_angle(doc.pre_doc_image, angle, expand=True)
                                    if doc.pre_doc_image is not None
                                    else None
                                )
                                new_tune = (
                                    rotate_angle(doc.pre_tune_image, angle, expand=True)
                                    if doc.pre_tune_image is not None
                                    else None
                                )
                                with studio.lock:
                                    doc.apply_edit(
                                        out,
                                        keep_doc_mode=True,
                                        new_pre_doc_image=new_pre,
                                        keep_auto_tune=True,
                                        new_pre_tune_image=new_tune,
                                    )
                                msg = f"Đã xoay {angle:+.1f}° ({len(targets)} ảnh)." if multi else f"Đã xoay {angle:+.1f}°."
                        elif op == "auto_deskew":
                            rotated, ang = auto_deskew(doc.current)
                            if abs(ang) >= 0.25:
                                new_pre = (
                                    rotate_angle(doc.pre_doc_image, ang, expand=True)
                                    if doc.pre_doc_image is not None
                                    else None
                                )
                                new_tune = (
                                    rotate_angle(doc.pre_tune_image, ang, expand=True)
                                    if doc.pre_tune_image is not None
                                    else None
                                )
                                with studio.lock:
                                    doc.apply_edit(
                                        rotated,
                                        keep_doc_mode=True,
                                        new_pre_doc_image=new_pre,
                                        keep_auto_tune=True,
                                        new_pre_tune_image=new_tune,
                                    )
                                msg = f"Đã cân thẳng {len(targets)} ảnh." if multi else f"Đã tự động cân thẳng ({ang:+.2f}°)."
                            elif not multi:
                                msg = "Ảnh đã thẳng."
                        elif op == "flip_h":
                            out = flip_horizontal(doc.current)
                            new_pre = flip_horizontal(doc.pre_doc_image) if doc.pre_doc_image is not None else None
                            new_tune = flip_horizontal(doc.pre_tune_image) if doc.pre_tune_image is not None else None
                            with studio.lock:
                                doc.apply_edit(
                                    out,
                                    keep_doc_mode=True,
                                    new_pre_doc_image=new_pre,
                                    keep_auto_tune=True,
                                    new_pre_tune_image=new_tune,
                                )
                            msg = f"Đã lật ngang ({len(targets)} ảnh)." if multi else "Đã lật ngang."
                        elif op == "flip_v":
                            out = flip_vertical(doc.current)
                            new_pre = flip_vertical(doc.pre_doc_image) if doc.pre_doc_image is not None else None
                            new_tune = flip_vertical(doc.pre_tune_image) if doc.pre_tune_image is not None else None
                            with studio.lock:
                                doc.apply_edit(
                                    out,
                                    keep_doc_mode=True,
                                    new_pre_doc_image=new_pre,
                                    keep_auto_tune=True,
                                    new_pre_tune_image=new_tune,
                                )
                            msg = f"Đã lật dọc ({len(targets)} ảnh)." if multi else "Đã lật dọc."
                        elif op == "auto_tune":
                            # Bấm lần 1 -> bật tối ưu ảnh tự động; bấm lần nữa -> hủy và khôi phục ảnh trước đó
                            if auto_tune_all_active and doc.pre_tune_image is not None:
                                restored_base = doc.pre_tune_image.copy()
                                if doc.active_doc_mode is not None:
                                    out = apply_document_mode(restored_base, mode=doc.active_doc_mode)
                                    with studio.lock:
                                        doc.apply_edit(
                                            out,
                                            keep_doc_mode=True,
                                            new_pre_doc_image=restored_base,
                                            new_auto_tuned=False,
                                            new_pre_tune_image=None,
                                        )
                                else:
                                    with studio.lock:
                                        doc.apply_edit(
                                            restored_base,
                                            new_doc_mode=None,
                                            new_pre_doc_image=None,
                                            new_auto_tuned=False,
                                            new_pre_tune_image=None,
                                        )
                                msg = (
                                    f"Đã hủy tối ưu ảnh tự động ({len(targets)} ảnh)."
                                    if multi
                                    else "Đã hủy tối ưu ảnh tự động."
                                )
                            else:
                                if doc.auto_tuned and doc.pre_tune_image is not None:
                                    raw_base = doc.pre_tune_image.copy()
                                elif doc.active_doc_mode is not None and doc.pre_doc_image is not None:
                                    raw_base = doc.pre_doc_image.copy()
                                else:
                                    raw_base = doc.current.copy()
                                tuned_base = auto_tune(raw_base, strength=1.0)
                                if doc.active_doc_mode is not None:
                                    out = apply_document_mode(tuned_base, mode=doc.active_doc_mode)
                                    with studio.lock:
                                        doc.apply_edit(
                                            out,
                                            keep_doc_mode=True,
                                            new_pre_doc_image=tuned_base,
                                            new_auto_tuned=True,
                                            new_pre_tune_image=raw_base,
                                        )
                                else:
                                    with studio.lock:
                                        doc.apply_edit(
                                            tuned_base,
                                            new_doc_mode=None,
                                            new_pre_doc_image=None,
                                            new_auto_tuned=True,
                                            new_pre_tune_image=raw_base,
                                        )
                                msg = (
                                    f"Đã bật tối ưu ảnh tự động ({len(targets)} ảnh)."
                                    if multi
                                    else "Đã bật tối ưu ảnh tự động."
                                )
                        elif op == "doc_mode":
                            mode = str(payload.get("mode", "magic_color"))
                            labels = {
                                "magic_color": "Tài liệu Màu nét",
                                "grayscale": "Tài liệu Xám sạch",
                                "bw": "Tài liệu Đen trắng",
                                "high_contrast": "Tài liệu Tăng nét chữ",
                            }
                            lbl = labels.get(mode, mode)
                            # Bấm lần 1 -> chọn chế độ; bấm thêm lần nữa -> hủy chế độ và trả lại ảnh trước đó
                            if doc_mode_all_active and doc.pre_doc_image is not None:
                                restored = doc.pre_doc_image.copy()
                                with studio.lock:
                                    doc.apply_edit(
                                        restored,
                                        new_doc_mode=None,
                                        new_pre_doc_image=None,
                                        keep_auto_tune=True,
                                    )
                                msg = f"Đã hủy {lbl} ({len(targets)} ảnh)." if multi else f"Đã hủy {lbl}."
                            else:
                                # Nếu đang chuyển từ chế độ tài liệu khác sang chế độ này, áp dụng từ bản pre_doc_image để không bị chồng hiệu ứng
                                base_img = (
                                    doc.pre_doc_image.copy()
                                    if doc.pre_doc_image is not None
                                    else doc.current.copy()
                                )
                                out = apply_document_mode(base_img, mode=mode)
                                with studio.lock:
                                    doc.apply_edit(
                                        out,
                                        new_doc_mode=mode,
                                        new_pre_doc_image=base_img,
                                        keep_auto_tune=True,
                                    )
                                msg = f"Đã bật {lbl} ({len(targets)} ảnh)." if multi else f"Đã bật {lbl}."
                        elif op == "adjust":
                            b = float(payload.get("brightness", 1.0))
                            c = float(payload.get("contrast", 1.0))
                            sh = float(payload.get("sharpness", 1.0))
                            sat = float(payload.get("saturation", 1.0))
                            out = adjust_image(doc.current, brightness=b, contrast=c, sharpness=sh, saturation=sat)
                            with studio.lock:
                                doc.apply_edit(out)
                            msg = f"Đã áp dụng tinh chỉnh ({len(targets)} ảnh)." if multi else "Đã áp dụng tinh chỉnh ánh sáng & màu sắc."
                        else:
                            self._send_json({"error": f"Lệnh không hợp lệ: {op}"}, status=400)
                            return

                    self._send_json(studio.serialize(msg))
                    return

                if path == "/api/batch":
                    op = str(payload.get("op", ""))
                    with studio.lock:
                        if not studio.documents:
                            self._send_json({"error": "Danh sách ảnh trống"}, status=400)
                            return
                        docs_snapshot = list(studio.documents)
                        tol = studio.crop_tolerance

                    for doc in docs_snapshot:
                        if op == "auto_crop":
                            quad, _, method, _ = studio.detect_corners_hybrid(doc.original)
                            if quad is not None:
                                res = (
                                    auto_crop_borders(doc.original, tolerance=tol, padding=4)[0]
                                    if method == "borders"
                                    else warp_quad(doc.original, quad)
                                )
                                if res.size != doc.original.size:
                                    with studio.lock:
                                        doc.apply_edit(res)
                                        doc.auto_cropped = True
                        elif op == "auto_tune":
                            out = auto_tune(doc.current, strength=1.0)
                            with studio.lock:
                                doc.apply_edit(out)
                        elif op == "doc_color":
                            out = apply_document_mode(doc.current, mode="magic_color")
                            with studio.lock:
                                doc.apply_edit(out)
                        elif op == "doc_bw":
                            out = apply_document_mode(doc.current, mode="bw")
                            with studio.lock:
                                doc.apply_edit(out)

                    total = len(docs_snapshot)
                    self._send_json(studio.serialize(f"Đã xử lý hàng loạt {total} ảnh."))
                    return

                if path in ("/api/save", "/api/save-as"):
                    is_save_as = path == "/api/save-as"
                    target_ids = payload.get("targetIds") or []
                    with studio.lock:
                        if target_ids:
                            id_set = {str(i) for i in target_ids}
                            targets = [d for d in studio.documents if d.doc_id in id_set]
                        else:
                            cur = studio.current_doc()
                            targets = [cur] if cur is not None else []
                        quality = 100

                    if not targets:
                        self._send_json({"error": "Chưa có ảnh nào được chọn để lưu"}, status=400)
                        return

                    # Trường hợp 1 ảnh: Save đè tệp gốc / Save As chọn tệp mới
                    if len(targets) == 1:
                        doc = targets[0]
                        with studio.lock:
                            target_path = payload.get("outputPath") or (None if is_save_as else doc.file_path)
                            default_name = f"{os.path.splitext(doc.display_name)[0]}_edited.png"
                            initial_dir = os.path.dirname(doc.file_path) if doc.file_path else os.path.expanduser("~")
                            img_copy = doc.current

                        if not target_path:
                            target_path = native_save_file_dialog(
                                title="Save As…" if is_save_as else "Save",
                                default_name=default_name,
                                initial_dir=initial_dir,
                                filetypes=[
                                    ("PNG (*.png)", "*.png"),
                                    ("JPEG (*.jpg)", "*.jpg *.jpeg"),
                                    ("WEBP (*.webp)", "*.webp"),
                                    ("TIFF (*.tiff)", "*.tiff *.tif"),
                                    ("BMP (*.bmp)", "*.bmp"),
                                ],
                            )
                            if not target_path:
                                self._send_json(studio.serialize())
                                return

                        if not is_save_as and doc.file_path and target_path == doc.file_path:
                            with studio.lock:
                                doc.ensure_original_preserved_before_overwrite()

                        saved = save_image(img_copy, target_path, quality=quality)
                        del img_copy
                        with studio.lock:
                            doc.mark_saved(saved)
                        self._send_json({**studio.serialize(f"Đã lưu: {saved}"), "savedCount": 1})
                        return

                    # Trường hợp nhiều ảnh đã chọn: lưu hàng loạt (Save ghi đè tệp gốc; Save As chọn thư mục đích)
                    if is_save_as:
                        folder = payload.get("outputDir") or native_choose_folder_dialog(
                            f"Chọn thư mục lưu {len(targets)} ảnh đã chọn"
                        )
                        if not folder:
                            self._send_json(studio.serialize())
                            return

                        used_names: set[str] = set()
                        saved_count = 0
                        for idx, doc in enumerate(targets):
                            with studio.lock:
                                disp_name = doc.display_name
                                img_copy = doc.current
                            stem, ext = os.path.splitext(disp_name)
                            if ext.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
                                ext = ".png"
                            cand_name = f"{stem}{ext}"
                            if cand_name.lower() in used_names:
                                cand_name = f"{stem}_{idx + 1:02d}{ext}"
                            used_names.add(cand_name.lower())
                            out_file = os.path.join(folder, cand_name)
                            saved_path = save_image(img_copy, out_file, quality=quality)
                            del img_copy
                            with studio.lock:
                                doc.mark_saved(saved_path)
                            saved_count += 1

                        gc.collect()
                        self._send_json(
                            {
                                **studio.serialize(f"Đã lưu {saved_count} ảnh vào {folder}"),
                                "savedCount": saved_count,
                                "savedDir": folder,
                            }
                        )
                        return

                    # Batch Save: ghi đè tệp gốc của các ảnh đã chọn (nếu ảnh nào chưa có file_path mới hỏi thư mục)
                    need_folder = any(not d.file_path for d in targets)
                    fallback_folder = payload.get("outputDir")
                    if need_folder and not fallback_folder:
                        fallback_folder = native_choose_folder_dialog("Chọn thư mục lưu các ảnh chưa có tệp gốc")
                        if not fallback_folder:
                            self._send_json(studio.serialize())
                            return

                    saved_count = 0
                    for idx, doc in enumerate(targets):
                        with studio.lock:
                            tpath = doc.file_path
                            disp_name = doc.display_name
                            if tpath:
                                doc.ensure_original_preserved_before_overwrite()
                            img_copy = doc.current

                        if not tpath:
                            stem, ext = os.path.splitext(disp_name)
                            if ext.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
                                ext = ".png"
                            tpath = os.path.join(fallback_folder or os.path.expanduser("~"), f"{stem}{ext}")
                            if os.path.exists(tpath):
                                tpath = os.path.join(
                                    fallback_folder or os.path.expanduser("~"),
                                    f"{stem}_{idx + 1:02d}{ext}",
                                )

                        saved_path = save_image(img_copy, tpath, quality=quality)
                        del img_copy
                        with studio.lock:
                            doc.mark_saved(saved_path)
                        saved_count += 1

                    gc.collect()
                    self._send_json(
                        {
                            **studio.serialize(f"Đã lưu {saved_count} ảnh đã chọn (chất lượng 100%)."),
                            "savedCount": saved_count,
                        }
                    )
                    return

                if path == "/api/save-all":
                    with studio.lock:
                        if not studio.documents:
                            self._send_json({"error": "Danh sách ảnh trống"}, status=400)
                            return
                        docs_ref = list(studio.documents)
                        quality = studio.save_quality

                    folder = native_choose_folder_dialog("Chọn thư mục lưu tất cả ảnh")
                    if not folder:
                        self._send_json(studio.serialize())
                        return

                    # Lưu tuần tự từng ảnh 1 để RAM luôn giữ ở mức thấp nhất
                    for idx, doc in enumerate(docs_ref):
                        with studio.lock:
                            name = doc.display_name
                            img_copy = doc.current
                        stem, ext = os.path.splitext(name)
                        if ext.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
                            ext = ".png"
                        save_image(img_copy, os.path.join(folder, f"{idx + 1:02d}_{stem}{ext}"), quality=quality)
                        del img_copy

                    with studio.lock:
                        for d in docs_ref:
                            d.dirty = False
                    gc.collect()
                    self._send_json(studio.serialize(f"Đã lưu {len(docs_ref)} ảnh vào {folder}"))
                    return

                if path == "/api/save-dirty":
                    fallback_dir = payload.get("fallbackDir")
                    with studio.lock:
                        dirty_docs = [d for d in studio.documents if d.dirty]
                        quality = studio.save_quality

                    if not dirty_docs:
                        self._send_json({**studio.serialize("Không có thay đổi chưa lưu."), "savedCount": 0, "cancelled": False})
                        return

                    need_folder = any(not d.file_path for d in dirty_docs)
                    chosen_folder = str(fallback_dir) if fallback_dir else None
                    if need_folder and not chosen_folder:
                        chosen_folder = native_choose_folder_dialog("Chọn thư mục lưu các ảnh chưa có tệp gốc")
                        if not chosen_folder:
                            self._send_json({**studio.serialize("Đã hủy lưu trước khi thoát."), "savedCount": 0, "cancelled": True})
                            return

                    saved_count = 0
                    for idx, doc in enumerate(dirty_docs):
                        with studio.lock:
                            target_path = doc.file_path
                            disp_name = doc.display_name
                            if target_path:
                                doc.ensure_original_preserved_before_overwrite()
                            img_copy = doc.current

                        if not target_path:
                            stem, ext = os.path.splitext(disp_name)
                            if ext.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
                                ext = ".png"
                            target_path = os.path.join(chosen_folder or os.path.expanduser("~"), f"{stem}{ext}")
                            if os.path.exists(target_path):
                                target_path = os.path.join(
                                    chosen_folder or os.path.expanduser("~"),
                                    f"{stem}_{idx + 1:02d}{ext}",
                                )

                        saved_path = save_image(img_copy, target_path, quality=quality)
                        del img_copy
                        with studio.lock:
                            doc.mark_saved(saved_path)
                        saved_count += 1

                    gc.collect()
                    self._send_json(
                        {
                            **studio.serialize(f"Đã lưu {saved_count} ảnh đã chỉnh sửa."),
                            "savedCount": saved_count,
                            "cancelled": False,
                        }
                    )
                    return

                if path == "/api/pdf/preview":
                    cfg = _parse_pdf_config(payload)
                    page_idx = int(payload.get("pageIndex", 0))
                    doc_ids = payload.get("docIds") or []
                    with studio.lock:
                        if doc_ids:
                            id_set = {str(i) for i in doc_ids}
                            selected_docs = [d for d in studio.documents if d.doc_id in id_set]
                        else:
                            selected_docs = list(studio.documents)
                    total_imgs = len(selected_docs)
                    if not total_imgs:
                        self._send_json({"totalPages": 0, "pageIndex": 0, "imageCount": 0, "imageDataUrl": None})
                        return

                    total_pages = get_total_pages(total_imgs, cfg.images_per_page)
                    page_idx = max(0, min(page_idx, total_pages - 1))
                    start = page_idx * cfg.images_per_page
                    # Chỉ giải mã đúng số ảnh nằm trên trang đang xem trước (1–6 ảnh thay vì toàn bộ!)
                    chunk = []
                    for d in selected_docs[start : start + cfg.images_per_page]:
                        im = d.current
                        if max(im.size) > 1400:
                            im.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
                        chunk.append(im)
                    rendered = render_pdf_page(
                        chunk,
                        config=cfg,
                        page_index=page_idx,
                        total_pages=total_pages,
                        override_dpi=110,
                    )
                    del chunk
                    raw = _encode_image_bytes(rendered, fmt="JPEG", quality=86)
                    del rendered
                    b64 = base64.b64encode(raw).decode("ascii")
                    self._send_json(
                        {
                            "totalPages": total_pages,
                            "pageIndex": page_idx,
                            "imageCount": total_imgs,
                            "imageDataUrl": f"data:image/jpeg;base64,{b64}",
                        }
                    )
                    return

                if path == "/api/pdf/export":
                    cfg = _parse_pdf_config(payload)
                    doc_ids = payload.get("docIds") or []
                    with studio.lock:
                        if not studio.documents:
                            self._send_json({"error": "Chưa có ảnh nào để xuất PDF"}, status=400)
                            return
                        if doc_ids:
                            id_set = {str(i) for i in doc_ids}
                            selected_docs = [d for d in studio.documents if d.doc_id in id_set]
                        else:
                            selected_docs = list(studio.documents)
                        if not selected_docs:
                            self._send_json({"error": "Không có ảnh hợp lệ để xuất PDF"}, status=400)
                            return
                        first_path = selected_docs[0].file_path

                    initial_dir = os.path.dirname(first_path) if first_path else os.path.expanduser("~")
                    default_name = f"TaiLieu_{cfg.images_per_page}anh_trang.pdf"
                    out_path = payload.get("outputPath") or native_save_file_dialog(
                        title="Save as PDF",
                        default_name=default_name,
                        initial_dir=initial_dir,
                        filetypes=[("Tệp PDF (*.pdf)", "*.pdf")],
                    )
                    if not out_path:
                        self._send_json(studio.serialize())
                        return

                    # Tính đúng kích thước pixel của từng ô trên trang PDF để giải mã vừa đủ nét, giảm mạnh đỉnh RAM
                    pw, ph = get_page_size_px(cfg.page_size, cfg.orientation, cfg.dpi)
                    cols, rows = get_grid_dimensions(cfg.images_per_page, cfg.orientation)
                    max_cell_px = max(480, int(round(max(pw / cols, ph / rows) * 1.15)))
                    imgs = []
                    for d in selected_docs:
                        src_path = d.current_source_path()
                        if src_path and os.path.isfile(src_path):
                            with Image.open(src_path) as opened:
                                if getattr(opened, "format", None) == "JPEG" and max(opened.size) > max_cell_px * 2:
                                    try:
                                        opened.draft("RGB", (max_cell_px * 2, max_cell_px * 2))
                                    except Exception:
                                        pass
                                opened = ImageOps.exif_transpose(opened)
                                im = opened.convert("RGB")
                        else:
                            im = d.current
                        if max(im.size) > max_cell_px:
                            im.thumbnail((max_cell_px, max_cell_px), Image.Resampling.LANCZOS)
                        imgs.append(im)

                    saved = export_images_to_pdf(imgs, out_path, cfg)
                    n_imgs = len(imgs)
                    del imgs
                    gc.collect()
                    pages = get_total_pages(n_imgs, cfg.images_per_page)
                    self._send_json(
                        {
                            **studio.serialize(f"Đã Save as PDF ({n_imgs} ảnh • {pages} trang): {saved}"),
                            "exportedPath": saved,
                            "pageCount": pages,
                            "imageCount": n_imgs,
                        }
                    )
                    return

                self._send_json({"error": "Endpoint không tồn tại"}, status=404)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)

    server = ThreadingHTTPServer(("127.0.0.1", port), RequestHandler)
    return server, studio
