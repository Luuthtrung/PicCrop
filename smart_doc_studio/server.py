"""Máy chủ cục bộ (127.0.0.1, 100% offline) phục vụ giao diện macOS 27 Liquid Glass & hộp thoại file gốc."""

from __future__ import annotations

import atexit
import base64
import ctypes
import gc
import io
import json
import mimetypes
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import uuid
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from . import __app_name__, __author__, __email__, __version__
from .ai_crop import (
    AICropConfig,
    detect_document_corners_ai,
    load_ai_config,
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
# Hộp thoại Mở / Lưu file gốc của hệ điều hành (macOS Finder & Windows Explorer)
# ---------------------------------------------------------------------------


_PYWEBVIEW_WINDOW: Any = None
_TK_DIALOG_LOCK = threading.Lock()
_INVALID_ENTRY_CHARS = set('<>:"/\\|?*')
_STALE_CLOUD_RE = re.compile(r"\(\d{2}-\d{2}-\d{4}\s+\d{2}[:.]\d{2}\)\s*$")


def set_pywebview_window(win: Any) -> None:
    """Đăng ký cửa sổ pywebview (Windows) để hộp thoại hệ thống chạy gốc trên UI thread."""
    global _PYWEBVIEW_WINDOW
    _PYWEBVIEW_WINDOW = win


def _pywebview_dialog_type(kind: str) -> Any:
    import webview  # type: ignore

    fd = getattr(webview, "FileDialog", None)
    if fd is not None:
        return getattr(fd, kind)
    mapping = {"OPEN": "OPEN_DIALOG", "SAVE": "SAVE_DIALOG", "FOLDER": "FOLDER_DIALOG"}
    return getattr(webview, mapping[kind])


def _validate_entry_name(name: str, kind: str = "thư mục") -> Optional[str]:
    if not name or name in (".", ".."):
        return f"Tên {kind} không hợp lệ."
    if any(ord(ch) < 32 or ch in _INVALID_ENTRY_CHARS for ch in name):
        return f'Tên {kind} không được chứa các ký tự < > : " / \\ | ? *.'
    if sys.platform == "win32" and name[-1] in (".", " "):
        return f"Tên {kind} trên Windows không được kết thúc bằng dấu chấm hoặc khoảng trắng."
    return None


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


def native_open_images_dialog(title: str = "Chọn ảnh", initial_dir: Optional[str] = None) -> List[str]:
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

    if _PYWEBVIEW_WINDOW is not None:
        try:
            exts_sc = ";".join(f"*{e}" for e in SUPPORTED_IMAGE_EXTENSIONS)
            ft = (
                f"Tất cả file ảnh ({exts_sc})",
                "HEIC / HEIF (*.heic;*.heif;*.hif;*.avif)",
                "JPEG (*.jpg;*.jpeg;*.jfif)",
                "PNG (*.png)",
                "WEBP / GIF / JP2 (*.webp;*.gif;*.jp2;*.j2k)",
                "TIFF / BMP / ICO / TGA (*.tif;*.tiff;*.bmp;*.ico;*.tga)",
            )
            res = _PYWEBVIEW_WINDOW.create_file_dialog(
                _pywebview_dialog_type("OPEN"),
                directory=initial_dir if (initial_dir and os.path.isdir(initial_dir)) else "",
                allow_multiple=True,
                file_types=ft,
            )
            if not res:
                return []
            return [res] if isinstance(res, str) else [str(p) for p in res if p]
        except Exception:
            pass

    # Dự phòng Windows / Linux: dùng tkinter filedialog gốc (đồng bộ khóa an toàn luồng)
    with _TK_DIALOG_LOCK:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            exts = " ".join(f"*{e}" for e in SUPPORTED_IMAGE_EXTENSIONS)
            kwargs: Dict[str, Any] = {
                "title": title,
                "filetypes": [
                    ("Tất cả file ảnh", exts),
                    ("HEIC / HEIF (iPhone)", "*.heic *.heif *.hif *.avif"),
                    ("JPEG", "*.jpg *.jpeg *.jfif"),
                    ("PNG", "*.png"),
                    ("WEBP / GIF / JP2", "*.webp *.gif *.jp2 *.j2k"),
                    ("TIFF / BMP / ICO / TGA", "*.tif *.tiff *.bmp *.ico *.tga"),
                ],
            }
            if initial_dir and os.path.isdir(initial_dir):
                kwargs["initialdir"] = initial_dir
            paths = filedialog.askopenfilenames(**kwargs)
            return list(paths) if paths else []
        finally:
            root.destroy()


def native_save_file_dialog(
    title: str,
    default_name: str,
    initial_dir: Optional[str] = None,
    filetypes: Optional[List[Tuple[str, str]]] = None,
) -> Optional[str]:
    """Mở hộp thoại Lưu file gốc của hệ điều hành."""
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

    if _PYWEBVIEW_WINDOW is not None:
        try:
            ft_tuple = tuple(
                f"{desc} ({pattern.replace(' ', ';')})"
                for desc, pattern in (filetypes or [("Tất cả file", "*.*")])
            )
            res = _PYWEBVIEW_WINDOW.create_file_dialog(
                _pywebview_dialog_type("SAVE"),
                directory=initial_dir if (initial_dir and os.path.isdir(initial_dir)) else os.path.expanduser("~"),
                save_filename=default_name,
                file_types=ft_tuple,
            )
            if not res:
                return None
            return str(res[0]) if isinstance(res, (list, tuple)) else str(res)
        except Exception:
            pass

    with _TK_DIALOG_LOCK:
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
                filetypes=filetypes or [("Tất cả file", "*.*")],
            )
            return path or None
        finally:
            root.destroy()


def native_choose_folder_dialog(title: str = "Chọn thư mục lưu ảnh") -> Optional[str]:
    if sys.platform == "darwin":
        safe_title = title.replace('"', '\\"')
        script = f'return POSIX path of (choose folder with prompt "{safe_title}")'
        return _osascript(script)

    if _PYWEBVIEW_WINDOW is not None:
        try:
            res = _PYWEBVIEW_WINDOW.create_file_dialog(
                _pywebview_dialog_type("FOLDER"),
                directory="",
                allow_multiple=False,
            )
            if not res:
                return None
            return str(res[0]) if isinstance(res, (list, tuple)) else str(res)
        except Exception:
            pass

    with _TK_DIALOG_LOCK:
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


def _app_settings_path() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "PicCrop", "settings.json")
    return os.path.join(os.path.expanduser("~"), ".config", "piccrop", "settings.json")


_VALID_FOLDER_COLORS = {"red", "orange", "yellow", "green", "blue", "purple", "pink", "gray"}
TRASH_VIRTUAL_PATH = "trash://"


def _is_trash_path(path_str: Optional[str]) -> bool:
    return str(path_str or "").strip().lower() == TRASH_VIRTUAL_PATH


def _trash_index_path() -> str:
    return os.path.join(os.path.dirname(_app_settings_path()), "trash_index.json")


def _macos_trash_dir() -> str:
    return os.path.expanduser("~/.Trash")


def _load_trash_index() -> Dict[str, Dict[str, Any]]:
    try:
        p = _trash_index_path()
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_trash_index(index: Dict[str, Dict[str, Any]]) -> None:
    try:
        p = _trash_index_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        # Giữ tối đa 500 bản ghi gần nhất để file nhẹ nhàng
        if len(index) > 500:
            items = sorted(index.items(), key=lambda kv: float(kv[1].get("deletedAt", 0.0)), reverse=True)[:500]
            index = dict(items)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def _record_trash_origin(trashed_path: Optional[str], orig_path: str) -> None:
    if not trashed_path or not orig_path:
        return
    abs_t = os.path.abspath(trashed_path)
    abs_o = os.path.abspath(orig_path)
    idx = _load_trash_index()
    idx[_norm_folder_key(abs_t)] = {
        "trashedPath": abs_t,
        "origPath": abs_o,
        "deletedAt": time.time(),
    }
    _save_trash_index(idx)


def _forget_trash_origin(trashed_path: Optional[str]) -> None:
    if not trashed_path:
        return
    k = _norm_folder_key(trashed_path)
    idx = _load_trash_index()
    if k in idx:
        idx.pop(k, None)
        _save_trash_index(idx)


def _list_trash_images() -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """Liệt kê toàn bộ ảnh trong Thùng rác hệ thống (macOS ~/.Trash, Windows $Recycle.Bin, Linux Trash)."""
    entries: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()
    warn_msg: Optional[str] = None

    idx = _load_trash_index()
    idx_dirty = False

    if sys.platform == "darwin":
        trash_dir = _macos_trash_dir()
        try:
            with os.scandir(trash_dir) as it:
                for ent in it:
                    name = ent.name
                    if name.startswith("."):
                        continue
                    try:
                        if not ent.is_file():
                            continue
                    except OSError:
                        continue
                    ext = os.path.splitext(name)[1].lower()
                    if ext not in SUPPORTED_IMAGE_EXTENSIONS:
                        continue
                    abs_p = os.path.abspath(ent.path)
                    key = _norm_folder_key(abs_p)
                    seen_keys.add(key)
                    rec = idx.get(key) or {}
                    fsize: Optional[int] = None
                    mtime: Optional[float] = None
                    try:
                        st_i = ent.stat()
                        fsize = int(st_i.st_size)
                        mtime = float(st_i.st_mtime)
                    except OSError:
                        pass
                    entries.append({
                        "path": abs_p,
                        "displayName": os.path.basename(rec["origPath"]) if rec.get("origPath") else name,
                        "origPath": rec.get("origPath"),
                        "metaPath": None,
                        "fileSize": fsize,
                        "modifiedAt": float(rec.get("deletedAt") or mtime or 0.0),
                    })
        except PermissionError:
            warn_msg = "macOS chưa cấp quyền đọc toàn bộ ~/.Trash — chỉ hiển thị các file đã xóa trong PicCrop."
        except OSError:
            pass

        # Bổ sung các file đã xóa qua PicCrop trên ổ ngoài (.Trashes) hoặc khi ~/.Trash bị hạn chế quyền
        for key, rec in list(idx.items()):
            if key in seen_keys:
                continue
            tp = str(rec.get("trashedPath") or "")
            if not tp:
                idx.pop(key, None)
                idx_dirty = True
                continue
            if not os.path.isfile(tp):
                # Nếu không phải lỗi quyền thì xóa bản ghi cũ không còn tồn tại
                if warn_msg is None:
                    idx.pop(key, None)
                    idx_dirty = True
                continue
            ext = os.path.splitext(tp)[1].lower()
            if ext not in SUPPORTED_IMAGE_EXTENSIONS:
                continue
            seen_keys.add(key)
            fsize = None
            mtime = None
            try:
                st_i = os.stat(tp)
                fsize = int(st_i.st_size)
                mtime = float(st_i.st_mtime)
            except OSError:
                pass
            entries.append({
                "path": os.path.abspath(tp),
                "displayName": os.path.basename(rec["origPath"]) if rec.get("origPath") else os.path.basename(tp),
                "origPath": rec.get("origPath"),
                "metaPath": None,
                "fileSize": fsize,
                "modifiedAt": float(rec.get("deletedAt") or mtime or 0.0),
            })

    elif sys.platform == "win32":
        import string

        for ch in string.ascii_uppercase:
            rbin_root = f"{ch}:\\$Recycle.Bin"
            if not os.path.isdir(rbin_root):
                continue
            try:
                for sid_entry in os.scandir(rbin_root):
                    if not sid_entry.is_dir():
                        continue
                    try:
                        for ent in os.scandir(sid_entry.path):
                            if not ent.name.startswith("$I") or not ent.is_file():
                                continue
                            r_path = os.path.join(sid_entry.path, "$R" + ent.name[2:])
                            if not os.path.isfile(r_path):
                                continue
                            try:
                                with open(ent.path, "rb") as f:
                                    data = f.read(4096)
                                if len(data) < 28:
                                    continue
                                ver = struct.unpack("<Q", data[:8])[0]
                                raw_p = data[28:] if ver >= 2 else data[24:]
                                orig_p = raw_p.decode("utf-16le", errors="ignore").split("\0", 1)[0].strip()
                            except OSError:
                                continue
                            if not orig_p:
                                continue
                            ext = os.path.splitext(orig_p)[1].lower()
                            if ext not in SUPPORTED_IMAGE_EXTENSIONS:
                                continue
                            abs_r = os.path.abspath(r_path)
                            key = _norm_folder_key(abs_r)
                            if key in seen_keys:
                                continue
                            seen_keys.add(key)
                            fsize = None
                            mtime = None
                            try:
                                st_r = os.stat(abs_r)
                                fsize = int(st_r.st_size)
                                mtime = float(ent.stat().st_mtime)
                            except OSError:
                                pass
                            entries.append({
                                "path": abs_r,
                                "displayName": os.path.basename(orig_p) or os.path.basename(abs_r),
                                "origPath": os.path.normpath(orig_p),
                                "metaPath": os.path.abspath(ent.path),
                                "fileSize": fsize,
                                "modifiedAt": mtime or 0.0,
                            })
                    except OSError:
                        continue
            except OSError:
                continue

    else:
        trash_files = os.path.expanduser("~/.local/share/Trash/files")
        trash_info = os.path.expanduser("~/.local/share/Trash/info")
        if os.path.isdir(trash_files):
            try:
                with os.scandir(trash_files) as it:
                    for ent in it:
                        name = ent.name
                        if name.startswith(".") or not ent.is_file():
                            continue
                        ext = os.path.splitext(name)[1].lower()
                        if ext not in SUPPORTED_IMAGE_EXTENSIONS:
                            continue
                        abs_p = os.path.abspath(ent.path)
                        key = _norm_folder_key(abs_p)
                        orig_p = (idx.get(key) or {}).get("origPath")
                        info_f = os.path.join(trash_info, f"{name}.trashinfo")
                        if not orig_p and os.path.isfile(info_f):
                            try:
                                with open(info_f, "r", encoding="utf-8") as tf:
                                    for ln in tf:
                                        if ln.startswith("Path="):
                                            orig_p = urllib.parse.unquote(ln.split("=", 1)[1].strip())
                                            break
                            except OSError:
                                pass
                        fsize = None
                        mtime = None
                        try:
                            st_i = ent.stat()
                            fsize = int(st_i.st_size)
                            mtime = float(st_i.st_mtime)
                        except OSError:
                            pass
                        entries.append({
                            "path": abs_p,
                            "displayName": os.path.basename(orig_p) if orig_p else name,
                            "origPath": orig_p,
                            "metaPath": info_f if os.path.isfile(info_f) else None,
                            "fileSize": fsize,
                            "modifiedAt": mtime or 0.0,
                        })
            except OSError:
                pass

    if idx_dirty:
        _save_trash_index(idx)

    entries.sort(key=lambda item: float(item.get("modifiedAt") or 0.0), reverse=True)
    return entries, warn_msg


def _norm_folder_key(path_str: str) -> str:
    if not path_str:
        return ""
    abs_p = os.path.abspath(os.path.expanduser(str(path_str)))
    norm = unicodedata.normalize("NFC", os.path.normcase(abs_p))
    stripped = norm.rstrip("/\\")
    return stripped or norm


def _load_app_settings() -> Dict[str, Any]:
    try:
        p = _app_settings_path()
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_app_settings(data: Dict[str, Any]) -> None:
    try:
        p = _app_settings_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


class StudioState:
    """Quản lý toàn bộ ảnh, cấu hình và thao tác chỉnh sửa ở phía Python."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.documents: List[ImageDocument] = []
        self.selected_index: int = -1
        self.current_folder: Optional[str] = None
        saved_cfg = _load_app_settings()
        self.default_folder: Optional[str] = str(saved_cfg.get("defaultFolder") or "").strip() or None
        self.default_folder_label: str = str(saved_cfg.get("defaultFolderLabel") or "").strip()
        self.inspector_visible_on_open: bool = bool(saved_cfg.get("inspectorVisibleOnOpen", True))
        try:
            raw_sw = int(saved_cfg.get("folderSidebarWidth") or 232)
        except (TypeError, ValueError):
            raw_sw = 232
        self.folder_sidebar_width: int = int(np.clip(raw_sw, 170, 480))
        raw_favs = saved_cfg.get("customFavorites")
        self.custom_favorites: List[Dict[str, str]] = []
        if isinstance(raw_favs, list):
            for entry in raw_favs:
                if isinstance(entry, dict) and entry.get("path"):
                    p = os.path.abspath(os.path.expanduser(str(entry["path"])))
                    n = str(entry.get("name") or os.path.basename(p) or p).strip()
                    self.custom_favorites.append({"path": p, "name": n})
        raw_hidden = saved_cfg.get("hiddenDefaultFavorites")
        self.hidden_default_favorites: List[str] = (
            [str(x) for x in raw_hidden if x] if isinstance(raw_hidden, list) else []
        )
        raw_fav_order = saved_cfg.get("favoritesOrder")
        self.favorites_order: List[str] = (
            [_norm_folder_key(str(x)) for x in raw_fav_order if x]
            if isinstance(raw_fav_order, list)
            else []
        )
        raw_colors = saved_cfg.get("folderColors")
        self.folder_colors: Dict[str, str] = {}
        if isinstance(raw_colors, dict):
            for k, v in raw_colors.items():
                ck = str(v or "").strip().lower()
                if k and ck in _VALID_FOLDER_COLORS:
                    self.folder_colors[_norm_folder_key(str(k))] = ck
        self.auto_crop_on_open: bool = False
        self.crop_tolerance: int = 24
        self.save_quality: int = 100
        self.ai_config: AICropConfig = load_ai_config()
        self.last_heartbeat: float = time.time()
        self.last_activity: float = time.time()
        self.client_connected: bool = False
        # Bộ nhớ đệm ảnh thu nhỏ giới hạn (tối đa 48 ảnh × ~18 KB ≈ < 1 MB RAM)
        self._thumb_cache: "OrderedDict[Tuple[str, str, int, int], bytes]" = OrderedDict()
        # Bộ nhớ đệm trang xem trước ghép ảnh (giúp cuộn trang tức thì < 1ms, không lag)
        self._pdf_preview_cache: "OrderedDict[Tuple, bytes]" = OrderedDict()
        self._pdf_thumb_cache: "OrderedDict[Tuple[str, int], Image.Image]" = OrderedDict()
        # Công việc in & thư mục chia sẻ tạm thời (tự dọn khi thoát app)
        self._print_jobs: Dict[str, Dict[str, Any]] = {}
        self._share_temp_dirs: List[str] = []
        self._trash_meta_by_doc_id: Dict[str, str] = {}
        # Lịch sử Undo / Redo cho thao tác Copy / Cut / Paste file & thư mục
        self.fs_undo_stack: List[Dict[str, Any]] = []
        self.fs_redo_stack: List[Dict[str, Any]] = []
        self._fs_undo_dir: Optional[str] = None
        self._op_seq: int = 0
        self._last_img_undo_seq: int = 0
        self._last_img_redo_seq: int = 0
        self.on_request_quit = None
        atexit.register(self.cleanup_print_jobs)

    def cleanup_print_jobs(self) -> None:
        with self.lock:
            jobs = list(self._print_jobs.values())
            self._print_jobs.clear()
            share_dirs = list(self._share_temp_dirs)
            self._share_temp_dirs.clear()
            fs_undo_dir = self._fs_undo_dir
            self._fs_undo_dir = None
            self.fs_undo_stack.clear()
            self.fs_redo_stack.clear()
            self._thumb_cache.clear()
            self._pdf_preview_cache.clear()
            self._pdf_thumb_cache.clear()
        for job in jobs:
            p = job.get("pdfPath")
            if p and os.path.isfile(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
        for td in share_dirs:
            if td and os.path.isdir(td):
                shutil.rmtree(td, ignore_errors=True)
        if fs_undo_dir and os.path.isdir(fs_undo_dir):
            shutil.rmtree(fs_undo_dir, ignore_errors=True)

    def mark_image_edit_action(self, *, is_undo: bool = False, is_redo: bool = False) -> None:
        with self.lock:
            self._op_seq += 1
            if is_undo:
                self._last_img_redo_seq = self._op_seq
            elif is_redo:
                self._last_img_undo_seq = self._op_seq
            else:
                self._last_img_undo_seq = self._op_seq
                self._last_img_redo_seq = 0

    def _ensure_fs_undo_dir(self) -> str:
        with self.lock:
            if not self._fs_undo_dir or not os.path.isdir(self._fs_undo_dir):
                self._fs_undo_dir = tempfile.mkdtemp(prefix="piccrop_fs_undo_")
            return self._fs_undo_dir

    def stash_overwrite_backup(self, existing_path: str) -> str:
        """Di chuyển tạm file/thư mục bị ghi đè vào kho Undo phiên để có thể khôi phục nguyên vẹn khi nhấn Undo."""
        bdir = self._ensure_fs_undo_dir()
        base = os.path.basename(existing_path.rstrip("/\\")) or "item"
        dst = os.path.join(bdir, f"bak_{uuid.uuid4().hex[:10]}_{base}")
        shutil.move(existing_path, dst)
        return dst

    def copy_undo_backup(self, existing_path: str) -> str:
        """Sao lưu tạm bản sao lossless của file sắp xóa vào kho Undo phiên (phục vụ Undo trên cả macOS & Windows)."""
        bdir = self._ensure_fs_undo_dir()
        base = os.path.basename(existing_path.rstrip("/\\")) or "item"
        dst = os.path.join(bdir, f"del_{uuid.uuid4().hex[:10]}_{base}")
        shutil.copy2(existing_path, dst)
        return dst

    @staticmethod
    def _discard_fs_batch(batch: Dict[str, Any]) -> None:
        for step in batch.get("steps") or []:
            bak = step.get("backup")
            if not bak or not os.path.exists(bak):
                continue
            try:
                if os.path.isdir(bak):
                    shutil.rmtree(bak, ignore_errors=True)
                else:
                    os.remove(bak)
            except OSError:
                pass

    def record_fs_batch(self, label: str, steps: List[Dict[str, Any]], affected_dirs: List[str]) -> None:
        if not steps:
            return
        with self.lock:
            old_redo = list(self.fs_redo_stack)
            self.fs_redo_stack.clear()
            self._op_seq += 1
            batch = {
                "label": label,
                "steps": steps,
                "affectedDirs": sorted({os.path.normcase(os.path.abspath(d)) for d in affected_dirs if d}),
                "seq": self._op_seq,
            }
            self.fs_undo_stack.append(batch)
            evicted: List[Dict[str, Any]] = []
            while len(self.fs_undo_stack) > 25:
                evicted.append(self.fs_undo_stack.pop(0))
        for b in old_redo + evicted:
            self._discard_fs_batch(b)

    def _refresh_folder_after_fs_change(self, affected_dirs: List[str]) -> None:
        cur = self.current_folder
        if not cur:
            return
        if _is_trash_path(cur):
            try:
                self.browse_folder(TRASH_VIRTUAL_PATH)
            except Exception:
                pass
            return
        if not os.path.isdir(cur):
            return
        cur_norm = os.path.normcase(os.path.abspath(cur))
        if cur_norm in affected_dirs:
            try:
                self.browse_folder(cur)
            except Exception:
                pass

    def undo_fs_batch(self) -> Tuple[bool, str, List[str]]:
        with self.lock:
            if not self.fs_undo_stack:
                return False, "Không có thao tác file nào để hoàn tác.", []
            batch = self.fs_undo_stack.pop()

        errors: List[str] = []
        done = 0
        for step in reversed(batch["steps"]):
            kind = step.get("kind")
            src = step.get("src", "")
            dst = step.get("dst", "")
            bak = step.get("backup") or ""
            try:
                if kind == "copy_file":
                    if dst and os.path.isfile(dst):
                        os.remove(dst)
                    if bak and os.path.exists(bak):
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.move(bak, dst)
                    done += 1
                elif kind == "move_file":
                    if dst and os.path.isfile(dst):
                        os.makedirs(os.path.dirname(src), exist_ok=True)
                        shutil.move(dst, src)
                    else:
                        errors.append(f"Không tìm thấy '{os.path.basename(dst)}' để hoàn tác.")
                        continue
                    if bak and os.path.exists(bak):
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.move(bak, dst)
                    done += 1
                elif kind == "copy_dir":
                    if dst and os.path.isdir(dst):
                        shutil.rmtree(dst)
                    if bak and os.path.exists(bak):
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.move(bak, dst)
                    done += 1
                elif kind == "move_dir":
                    if dst and os.path.isdir(dst):
                        os.makedirs(os.path.dirname(src), exist_ok=True)
                        shutil.move(dst, src)
                        self.update_folder_path_references(dst, src)
                    else:
                        errors.append(f"Không tìm thấy thư mục '{os.path.basename(dst)}' để hoàn tác.")
                        continue
                    if bak and os.path.exists(bak):
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.move(bak, dst)
                    done += 1
                elif kind == "mkdir_created":
                    if dst and os.path.isdir(dst):
                        try:
                            os.rmdir(dst)
                        except OSError:
                            pass
                    done += 1
                elif kind == "rmdir_removed":
                    if src:
                        os.makedirs(src, exist_ok=True)
                    done += 1
                elif kind == "remap_ref":
                    if dst and src:
                        self.update_folder_path_references(dst, src)
                    done += 1
                elif kind == "delete_file":
                    if not src:
                        continue
                    if os.path.exists(src):
                        errors.append(f"Đã tồn tại '{os.path.basename(src)}' nên không thể khôi phục đè.")
                        continue
                    trashed = step.get("trashedPath") or ""
                    restored = False
                    os.makedirs(os.path.dirname(src), exist_ok=True)
                    if trashed:
                        if sys.platform == "darwin":
                            if _mac_restore_from_trash(trashed, src):
                                _forget_trash_origin(trashed)
                                step["trashedPath"] = ""
                                restored = True
                        elif os.path.exists(trashed):
                            try:
                                shutil.move(trashed, src)
                                _forget_trash_origin(trashed)
                                step["trashedPath"] = ""
                                restored = True
                            except OSError:
                                restored = False
                    if not restored and bak and os.path.isfile(bak):
                        shutil.copy2(bak, src)
                        restored = True
                        # Nếu khôi phục từ bản sao lưu mà bản trong Thùng rác vẫn còn -> xóa luôn khỏi Thùng rác
                        if trashed:
                            if sys.platform == "darwin":
                                _mac_remove_from_trash(trashed)
                            elif os.path.exists(trashed):
                                try:
                                    os.remove(trashed)
                                except OSError:
                                    pass
                            _forget_trash_origin(trashed)
                            step["trashedPath"] = ""
                        elif sys.platform == "win32":
                            _win32_remove_from_recycle_bin(src)
                    if not restored:
                        errors.append(f"Không còn bản sao lưu để khôi phục '{os.path.basename(src)}'.")
                        continue
                    if not self.current_folder:
                        try:
                            with self.lock:
                                self.documents.append(ImageDocument.from_disk_path_lazy(src))
                                if self.selected_index < 0:
                                    self.selected_index = 0
                        except Exception:
                            pass
                    done += 1
            except OSError as exc:
                errors.append(f"{os.path.basename(dst or src)}: {exc}")

        with self.lock:
            self._op_seq += 1
            batch["seq"] = self._op_seq
            self.fs_redo_stack.append(batch)

        self._refresh_folder_after_fs_change(batch.get("affectedDirs") or [])
        msg = f"Đã hoàn tác: {batch['label']}"
        if errors:
            msg += f" ({len(errors)} lỗi)"
        return done > 0 or not errors, msg, errors

    def redo_fs_batch(self) -> Tuple[bool, str, List[str]]:
        with self.lock:
            if not self.fs_redo_stack:
                return False, "Không có thao tác file nào để làm lại.", []
            batch = self.fs_redo_stack.pop()

        errors: List[str] = []
        done = 0
        for step in batch["steps"]:
            kind = step.get("kind")
            src = step.get("src", "")
            dst = step.get("dst", "")
            bak = step.get("backup") or ""
            try:
                if kind == "copy_file":
                    if not os.path.isfile(src):
                        errors.append(f"Không tìm thấy file nguồn '{os.path.basename(src)}' để làm lại.")
                        continue
                    if bak and os.path.exists(dst):
                        os.makedirs(os.path.dirname(bak), exist_ok=True)
                        shutil.move(dst, bak)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copy2(src, dst)
                    done += 1
                elif kind == "move_file":
                    if not os.path.isfile(src):
                        errors.append(f"Không tìm thấy file nguồn '{os.path.basename(src)}' để làm lại.")
                        continue
                    if bak and os.path.exists(dst):
                        os.makedirs(os.path.dirname(bak), exist_ok=True)
                        shutil.move(dst, bak)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.move(src, dst)
                    done += 1
                elif kind == "copy_dir":
                    if not os.path.isdir(src):
                        errors.append(f"Không tìm thấy thư mục nguồn '{os.path.basename(src)}' để làm lại.")
                        continue
                    if bak and os.path.exists(dst):
                        os.makedirs(os.path.dirname(bak), exist_ok=True)
                        shutil.move(dst, bak)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copytree(src, dst)
                    done += 1
                elif kind == "move_dir":
                    if not os.path.isdir(src):
                        errors.append(f"Không tìm thấy thư mục nguồn '{os.path.basename(src)}' để làm lại.")
                        continue
                    if bak and os.path.exists(dst):
                        os.makedirs(os.path.dirname(bak), exist_ok=True)
                        shutil.move(dst, bak)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.move(src, dst)
                    self.update_folder_path_references(src, dst)
                    done += 1
                elif kind == "mkdir_created":
                    if dst:
                        os.makedirs(dst, exist_ok=True)
                    done += 1
                elif kind == "rmdir_removed":
                    if src and os.path.isdir(src):
                        try:
                            os.rmdir(src)
                        except OSError:
                            pass
                    done += 1
                elif kind == "remap_ref":
                    if src and dst:
                        self.update_folder_path_references(src, dst)
                    done += 1
                elif kind == "delete_file":
                    if not src or not os.path.isfile(src):
                        errors.append(f"Không tìm thấy '{os.path.basename(src)}' để xóa lại.")
                        continue
                    if not bak or not os.path.isfile(bak):
                        bak = self.copy_undo_backup(src)
                        step["backup"] = bak
                    trashed_new = move_to_trash(src)
                    step["trashedPath"] = trashed_new or ""
                    if trashed_new:
                        _record_trash_origin(trashed_new, src)
                    if not self.current_folder:
                        norm_s = os.path.normcase(os.path.abspath(src))
                        with self.lock:
                            kept_docs = []
                            for d in self.documents:
                                if d.file_path and os.path.normcase(os.path.abspath(d.file_path)) == norm_s:
                                    d.dispose()
                                    self.clear_thumb_cache(d.doc_id)
                                else:
                                    kept_docs.append(d)
                            self.documents = kept_docs
                            self.selected_index = min(self.selected_index, len(self.documents) - 1) if self.documents else -1
                    done += 1
            except OSError as exc:
                errors.append(f"{os.path.basename(src or dst)}: {exc}")

        with self.lock:
            self._op_seq += 1
            batch["seq"] = self._op_seq
            self.fs_undo_stack.append(batch)

        self._refresh_folder_after_fs_change(batch.get("affectedDirs") or [])
        msg = f"Đã làm lại: {batch['label']}"
        if errors:
            msg += f" ({len(errors)} lỗi)"
        return done > 0 or not errors, msg, errors

    def clear_thumb_cache(self, doc_id: Optional[str] = None) -> None:
        with self.lock:
            if doc_id is None:
                self._thumb_cache.clear()
                self._pdf_preview_cache.clear()
                self._pdf_thumb_cache.clear()
            else:
                for key in [k for k in self._thumb_cache if k[0] == doc_id]:
                    self._thumb_cache.pop(key, None)
                for key in [k for k in self._pdf_thumb_cache if k[0] == doc_id]:
                    self._pdf_thumb_cache.pop(key, None)
                for key in [k for k in self._pdf_preview_cache if any(sig[0] == doc_id for sig in key[0])]:
                    self._pdf_preview_cache.pop(key, None)

    def get_doc_by_id(self, doc_id: str) -> Optional[ImageDocument]:
        for d in self.documents:
            if d.doc_id == doc_id:
                return d
        return None

    def current_doc(self) -> Optional[ImageDocument]:
        if 0 <= self.selected_index < len(self.documents):
            return self.documents[self.selected_index]
        return None

    def set_default_folder(self, folder_path: Optional[str], label: str = "") -> None:
        with self.lock:
            cleaned = (folder_path or "").strip() or None
            if cleaned:
                cleaned = os.path.abspath(os.path.expanduser(cleaned))
            self.default_folder = cleaned
            self.default_folder_label = (label or "").strip()
            cfg = _load_app_settings()
            cfg["defaultFolder"] = cleaned or ""
            cfg["defaultFolderLabel"] = self.default_folder_label
            _save_app_settings(cfg)
            if cleaned and os.path.isdir(cleaned):
                self.add_favorite_folder(cleaned, self.default_folder_label)

    def set_inspector_visible_on_open(self, visible: bool) -> None:
        with self.lock:
            self.inspector_visible_on_open = bool(visible)
            cfg = _load_app_settings()
            cfg["inspectorVisibleOnOpen"] = self.inspector_visible_on_open
            _save_app_settings(cfg)

    def set_folder_sidebar_width(self, width: int) -> None:
        with self.lock:
            self.folder_sidebar_width = int(np.clip(int(width), 170, 480))
            cfg = _load_app_settings()
            cfg["folderSidebarWidth"] = self.folder_sidebar_width
            _save_app_settings(cfg)

    def set_folder_color(self, folder_path: str, color: str) -> Tuple[bool, str]:
        key = _norm_folder_key(folder_path)
        if not key:
            return False, "Đường dẫn thư mục không hợp lệ."
        col = str(color or "").strip().lower()
        if col and col not in _VALID_FOLDER_COLORS:
            return False, "Màu thư mục không hợp lệ."
        with self.lock:
            if col:
                self.folder_colors[key] = col
            else:
                self.folder_colors.pop(key, None)
            cfg = _load_app_settings()
            cfg["folderColors"] = dict(self.folder_colors)
            _save_app_settings(cfg)
        return True, ("Đã tô màu thư mục." if col else "Đã khôi phục màu thư mục mặc định.")

    def _save_favorites_config(self) -> None:
        cfg = _load_app_settings()
        cfg["customFavorites"] = list(self.custom_favorites)
        cfg["hiddenDefaultFavorites"] = list(self.hidden_default_favorites)
        cfg["favoritesOrder"] = list(self.favorites_order)
        _save_app_settings(cfg)

    def reorder_favorites(self, ordered_paths: List[str]) -> List[Dict[str, Any]]:
        seen: set[str] = set()
        cleaned: List[str] = []
        for p in ordered_paths:
            k = _norm_folder_key(str(p or ""))
            if k and k not in seen:
                seen.add(k)
                cleaned.append(k)
        with self.lock:
            self.favorites_order = cleaned
            self._save_favorites_config()
        return self.get_favorites_list()

    def update_folder_path_references(self, old_path: str, new_path: str) -> None:
        """Cập nhật toàn bộ tham chiếu (thư mục đang mở, mặc định, yêu thích, màu thư mục, tài liệu đang mở) khi đổi tên / di chuyển thư mục."""
        old_abs = os.path.abspath(os.path.expanduser(old_path))
        new_abs = os.path.abspath(os.path.expanduser(new_path))
        old_key = _norm_folder_key(old_abs)
        new_key = _norm_folder_key(new_abs)
        if not old_key or not new_key or old_key == new_key:
            return

        def _remap_str(p: Optional[str]) -> Optional[str]:
            if not p:
                return p
            pk = _norm_folder_key(p)
            if pk == old_key:
                return new_abs
            if pk.startswith(old_key + os.sep) or pk.startswith(old_key + "/"):
                rel = os.path.abspath(p)[len(old_abs):].lstrip("/\\")
                return os.path.join(new_abs, rel)
            return p

        def _remap_key(k: str) -> str:
            if k == old_key:
                return new_key
            if k.startswith(old_key + os.sep) or k.startswith(old_key + "/"):
                return new_key + k[len(old_key):]
            return k

        with self.lock:
            changed_cfg = False
            new_cur = _remap_str(self.current_folder)
            if new_cur != self.current_folder:
                self.current_folder = new_cur

            new_def = _remap_str(self.default_folder)
            if new_def != self.default_folder:
                self.default_folder = new_def
                if new_def and _norm_folder_key(new_def) == new_key:
                    self.default_folder_label = os.path.basename(new_abs) or new_abs
                changed_cfg = True

            for cf in self.custom_favorites:
                remapped = _remap_str(cf.get("path"))
                if remapped and remapped != cf.get("path"):
                    if _norm_folder_key(cf.get("path", "")) == old_key:
                        cf["name"] = os.path.basename(new_abs) or new_abs
                    cf["path"] = remapped
                    changed_cfg = True

            new_order = [_remap_key(k) for k in self.favorites_order]
            if new_order != self.favorites_order:
                self.favorites_order = new_order
                changed_cfg = True

            new_colors: Dict[str, str] = {}
            for k, v in self.folder_colors.items():
                nk = _remap_key(k)
                new_colors[nk] = v
                if nk != k:
                    changed_cfg = True
            self.folder_colors = new_colors

            for d in self.documents:
                if d.file_path:
                    remapped_doc = _remap_str(d.file_path)
                    if remapped_doc and remapped_doc != d.file_path:
                        old_doc_p = d.file_path
                        d.file_path = remapped_doc
                        d._store.update_external_path(old_doc_p, remapped_doc)

            if changed_cfg:
                cfg = _load_app_settings()
                cfg["defaultFolder"] = self.default_folder or ""
                cfg["defaultFolderLabel"] = self.default_folder_label
                cfg["customFavorites"] = list(self.custom_favorites)
                cfg["favoritesOrder"] = list(self.favorites_order)
                cfg["folderColors"] = dict(self.folder_colors)
                _save_app_settings(cfg)

    def add_favorite_folder(self, folder_path: str, name: str = "") -> Tuple[bool, str]:
        abs_p = os.path.abspath(os.path.expanduser(folder_path))
        if not os.path.isdir(abs_p):
            return False, f"Thư mục không tồn tại: {abs_p}"
        real_key = os.path.normcase(os.path.realpath(abs_p))
        label = (name or "").strip() or os.path.basename(abs_p) or abs_p
        with self.lock:
            # Nếu trước đó nằm trong danh sách ẩn mặc định -> bỏ ẩn để hiện lại
            self.hidden_default_favorites = [
                h for h in self.hidden_default_favorites
                if os.path.normcase(os.path.realpath(h)) != real_key and os.path.normcase(h) != os.path.normcase(abs_p)
            ]
            # Kiểm tra xem đã có trong danh sách yêu thích hiện tại chưa
            cur_favs = self.get_favorites_list()
            if any(os.path.normcase(os.path.realpath(f["path"])) == real_key for f in cur_favs):
                self._save_favorites_config()
                return True, f"'{label}' đã có trong mục Yêu thích."
            self.custom_favorites.append({"path": abs_p, "name": label})
            self._save_favorites_config()
        return True, f"Đã thêm '{label}' vào mục Yêu thích."

    def remove_favorite_folder(self, folder_path: str) -> Tuple[bool, str]:
        abs_p = os.path.abspath(os.path.expanduser(folder_path))
        real_key = os.path.normcase(os.path.realpath(abs_p))
        label = os.path.basename(abs_p) or abs_p
        with self.lock:
            before = len(self.custom_favorites)
            self.custom_favorites = [
                f for f in self.custom_favorites
                if os.path.normcase(os.path.realpath(f["path"])) != real_key
                and os.path.normcase(f["path"]) != os.path.normcase(abs_p)
            ]
            if len(self.custom_favorites) == before:
                # Là mục yêu thích mặc định -> thêm vào danh sách ẩn
                if all(os.path.normcase(h) != os.path.normcase(abs_p) for h in self.hidden_default_favorites):
                    self.hidden_default_favorites.append(abs_p)
            self._save_favorites_config()
        return True, f"Đã gỡ '{label}' khỏi mục Yêu thích."

    def get_favorites_list(self, default_favorites: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
        if default_favorites is None:
            default_favorites = _fs_roots(self.current_folder).get("favorites", [])
        with self.lock:
            hidden_keys = {
                os.path.normcase(os.path.realpath(h)) for h in self.hidden_default_favorites
            } | {os.path.normcase(h) for h in self.hidden_default_favorites}
            out: List[Dict[str, Any]] = []
            seen: set[str] = set()
            for fav in default_favorites:
                p = fav["path"]
                rk = os.path.normcase(os.path.realpath(p))
                if rk in hidden_keys or os.path.normcase(p) in hidden_keys or rk in seen:
                    continue
                seen.add(rk)
                out.append({**fav, "isFavorite": True})
            for cf in self.custom_favorites:
                p = cf["path"]
                if not os.path.isdir(p):
                    continue
                rk = os.path.normcase(os.path.realpath(p))
                if rk in seen:
                    continue
                seen.add(rk)
                out.append({
                    "name": cf.get("name") or os.path.basename(p) or p,
                    "path": p,
                    "icon": "folder",
                    "hasChildren": True,
                    "isFavorite": True,
                    "isCustomFavorite": True,
                })
            if self.favorites_order:
                order_idx = {k: i for i, k in enumerate(self.favorites_order)}
                out.sort(key=lambda item: order_idx.get(_norm_folder_key(item["path"]), len(order_idx) + 1000))
            return out

    def serialize(self, message: str = "") -> Dict[str, Any]:
        with self.lock:
            return {
                "appName": __app_name__,
                "version": __version__,
                "author": __author__,
                "email": __email__,
                "platform": sys.platform,
                "currentFolder": self.current_folder,
                "documents": [d.to_meta(i) for i, d in enumerate(self.documents)],
                "selectedIndex": self.selected_index,
                "settings": {
                    "autoCropOnOpen": self.auto_crop_on_open,
                    "cropTolerance": self.crop_tolerance,
                    "saveQuality": self.save_quality,
                    "defaultFolder": self.default_folder,
                    "defaultFolderLabel": self.default_folder_label,
                    "inspectorVisibleOnOpen": self.inspector_visible_on_open,
                    "folderSidebarWidth": self.folder_sidebar_width,
                    "folderColors": dict(self.folder_colors),
                },
                "aiCrop": self.ai_config.to_public_dict(),
                "fsHistory": {
                    "canUndo": len(self.fs_undo_stack) > 0,
                    "canRedo": len(self.fs_redo_stack) > 0,
                    "undoLabel": self.fs_undo_stack[-1]["label"] if self.fs_undo_stack else "",
                    "redoLabel": self.fs_redo_stack[-1]["label"] if self.fs_redo_stack else "",
                    "undoSeq": self.fs_undo_stack[-1]["seq"] if self.fs_undo_stack else 0,
                    "redoSeq": self.fs_redo_stack[-1]["seq"] if self.fs_redo_stack else 0,
                    "imgUndoSeq": self._last_img_undo_seq,
                    "imgRedoSeq": self._last_img_redo_seq,
                },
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
        source: str = "local",
        external_id: Optional[str] = None,
    ) -> Tuple[ImageDocument, bool, str]:
        doc = ImageDocument.from_file(
            file_path,
            img,
            display_name=display_name,
            source=source,
            external_id=external_id,
        )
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
                self._pdf_preview_cache.clear()
                self._pdf_thumb_cache.clear()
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

    def browse_folder(self, folder_path: str) -> Tuple[int, List[str]]:
        """Duyệt nhanh toàn bộ ảnh trong 1 thư mục (hoặc Thùng rác hệ thống `trash://`) kiểu Finder."""
        if _is_trash_path(folder_path):
            trash_items, warn = _list_trash_images()
            new_docs: List[ImageDocument] = []
            meta_map: Dict[str, str] = {}
            errors: List[str] = [warn] if warn and not trash_items else []
            header_limit = len(trash_items) if len(trash_items) <= 48 else 24
            for idx, item in enumerate(trash_items):
                try:
                    doc = ImageDocument.from_disk_path_lazy(
                        item["path"],
                        display_name=item["displayName"],
                        read_header=(idx < header_limit),
                        file_size=item.get("fileSize"),
                        modified_at=item.get("modifiedAt"),
                    )
                    doc.source = "trash"
                    doc.external_id = item.get("origPath")
                    if item.get("metaPath"):
                        meta_map[doc.doc_id] = str(item["metaPath"])
                    new_docs.append(doc)
                except Exception as exc:
                    errors.append(f"{item.get('displayName') or item.get('path')}: {exc}")
            with self.lock:
                for old in self.documents:
                    old.dispose()
                self.documents = new_docs
                self._trash_meta_by_doc_id = meta_map
                self._thumb_cache.clear()
                self._pdf_preview_cache.clear()
                self._pdf_thumb_cache.clear()
                self.current_folder = TRASH_VIRTUAL_PATH
                self.selected_index = 0 if new_docs else -1
            gc.collect()
            return len(new_docs), errors

        abs_dir = os.path.abspath(os.path.expanduser(folder_path))
        if not os.path.isdir(abs_dir):
            raise FileNotFoundError(f"Thư mục không tồn tại: {abs_dir}")

        image_entries: List[Tuple[str, str, Optional[int], Optional[float]]] = []
        errors: List[str] = []
        try:
            with os.scandir(abs_dir) as it:
                for entry in it:
                    name = entry.name
                    if name.startswith("."):
                        continue
                    try:
                        if not entry.is_file():
                            continue
                    except OSError:
                        continue
                    ext = os.path.splitext(name)[1].lower()
                    if ext in SUPPORTED_IMAGE_EXTENSIONS:
                        fsize: Optional[int] = None
                        mtime: Optional[float] = None
                        try:
                            st_info = entry.stat()
                            fsize = int(st_info.st_size)
                            mtime = float(st_info.st_mtime)
                        except OSError:
                            pass
                        image_entries.append((name.lower(), entry.path, fsize, mtime))
        except PermissionError:
            raise PermissionError(f"Không có quyền truy cập thư mục: {abs_dir}")

        image_entries.sort(key=lambda item: item[0])
        # Trên ổ mạng / Google Drive / OneDrive hoặc thư mục lớn: chỉ đọc header cho 36 ảnh đầu tiên
        # để mở thư mục tức thì (<50ms); ảnh còn lại tự nhận tỷ lệ từ img.onload khi cuộn tới
        is_remote = _is_remote_or_cloud_path(abs_dir)
        header_limit = 24 if is_remote else (len(image_entries) if len(image_entries) <= 64 else 36)
        new_docs: List[ImageDocument] = []
        for idx, (_, fpath, fsize, mtime) in enumerate(image_entries):
            try:
                new_docs.append(
                    ImageDocument.from_disk_path_lazy(
                        fpath,
                        read_header=(idx < header_limit),
                        file_size=fsize,
                        modified_at=mtime,
                    )
                )
            except Exception as exc:
                errors.append(f"{os.path.basename(fpath)}: {exc}")

        with self.lock:
            for old in self.documents:
                old.dispose()
            self.documents = new_docs
            self._thumb_cache.clear()
            self._pdf_preview_cache.clear()
            self._pdf_thumb_cache.clear()
            self.current_folder = abs_dir
            self.selected_index = 0 if new_docs else -1

        gc.collect()
        return len(new_docs), errors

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
                try:
                    with Image.open(io.BytesIO(raw)) as opened:
                        if getattr(opened, "is_animated", False):
                            try:
                                opened.seek(0)
                            except Exception:
                                pass
                        opened = ImageOps.exif_transpose(opened)
                        if opened.mode in ("RGBA", "LA", "PA") or (opened.mode == "P" and "transparency" in opened.info):
                            rgba = opened.convert("RGBA")
                            bg = Image.new("RGB", rgba.size, (255, 255, 255))
                            bg.paste(rgba, mask=rgba.split()[3])
                            img = bg
                        else:
                            img = opened.convert("RGB").copy()
                except Exception:
                    ext = os.path.splitext(name)[1] or ".bin"
                    with tempfile.TemporaryDirectory(prefix="piccrop_drop_") as td:
                        tmp_f = os.path.join(td, f"upload{ext}")
                        with open(tmp_f, "wb") as f:
                            f.write(raw)
                        img = load_image(tmp_f)
                doc, did_crop, _ = self._ingest_image(img, file_path=None, display_name=name)
                doc.file_size = len(raw)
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
                self._pdf_preview_cache.clear()
                self._pdf_thumb_cache.clear()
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


_MAC_OBJC_LOCK = threading.Lock()
_MAC_OBJC_RT: Optional[Dict[str, Any]] = None


def _get_mac_objc_rt() -> Optional[Dict[str, Any]]:
    """Khởi tạo 1 lần runtime Objective-C Foundation trên macOS để thao tác NSFileManager trực tiếp (<1ms)."""
    global _MAC_OBJC_RT
    if sys.platform != "darwin":
        return None
    if _MAC_OBJC_RT is not None:
        return _MAC_OBJC_RT
    with _MAC_OBJC_LOCK:
        if _MAC_OBJC_RT is not None:
            return _MAC_OBJC_RT
        try:
            objc = ctypes.cdll.LoadLibrary("/usr/lib/libobjc.A.dylib")
            ctypes.cdll.LoadLibrary("/System/Library/Frameworks/Foundation.framework/Foundation")
            objc.objc_getClass.argtypes = [ctypes.c_char_p]
            objc.objc_getClass.restype = ctypes.c_void_p
            objc.sel_registerName.argtypes = [ctypes.c_char_p]
            objc.sel_registerName.restype = ctypes.c_void_p
            msg_addr = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
            _MAC_OBJC_RT = {
                "sel": objc.sel_registerName,
                "NSAutoreleasePool": objc.objc_getClass(b"NSAutoreleasePool"),
                "NSString": objc.objc_getClass(b"NSString"),
                "NSURL": objc.objc_getClass(b"NSURL"),
                "NSFileManager": objc.objc_getClass(b"NSFileManager"),
                "call_0": ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(msg_addr),
                "call_0_void": ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(msg_addr),
                "call_1_str": ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)(msg_addr),
                "call_1_obj": ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(msg_addr),
                "call_utf8": ctypes.CFUNCTYPE(ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p)(msg_addr),
                "trash_fn": ctypes.CFUNCTYPE(
                    ctypes.c_bool,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_void_p),
                    ctypes.POINTER(ctypes.c_void_p),
                )(msg_addr),
                "move_fn": ctypes.CFUNCTYPE(
                    ctypes.c_bool,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_void_p),
                )(msg_addr),
                "remove_fn": ctypes.CFUNCTYPE(
                    ctypes.c_bool,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_void_p),
                )(msg_addr),
            }
            return _MAC_OBJC_RT
        except Exception:
            return None


def _mac_trash_item(abs_path: str) -> Tuple[bool, Optional[str]]:
    """Đưa file vào Thùng rác macOS qua NSFileManager gốc và trả về đường dẫn thực tế trong Thùng rác."""
    rt = _get_mac_objc_rt()
    if rt is None:
        return False, None
    sel = rt["sel"]
    pool = rt["call_0"](rt["call_0"](rt["NSAutoreleasePool"], sel(b"alloc")), sel(b"init"))
    try:
        ns_p = rt["call_1_str"](rt["NSString"], sel(b"stringWithUTF8String:"), abs_path.encode("utf-8"))
        url = rt["call_1_obj"](rt["NSURL"], sel(b"fileURLWithPath:"), ns_p)
        fm = rt["call_0"](rt["NSFileManager"], sel(b"defaultManager"))
        res_url = ctypes.c_void_p(0)
        err_ptr = ctypes.c_void_p(0)
        ok = bool(
            rt["trash_fn"](
                fm,
                sel(b"trashItemAtURL:resultingItemURL:error:"),
                url,
                ctypes.byref(res_url),
                ctypes.byref(err_ptr),
            )
        )
        trashed_path: Optional[str] = None
        if ok and res_url.value:
            ns_res = rt["call_0"](res_url.value, sel(b"path"))
            if ns_res:
                raw = rt["call_utf8"](ns_res, sel(b"UTF8String"))
                if raw:
                    trashed_path = raw.decode("utf-8", errors="surrogateescape")
        return ok, trashed_path
    except Exception:
        return False, None
    finally:
        rt["call_0_void"](pool, sel(b"drain"))


def _mac_restore_from_trash(trashed_path: str, dst_path: str) -> bool:
    """Di chuyển file trực tiếp từ Thùng rác macOS về lại vị trí gốc (xóa sạch khỏi Thùng rác)."""
    rt = _get_mac_objc_rt()
    if rt is None or not trashed_path or not dst_path:
        return False
    sel = rt["sel"]
    pool = rt["call_0"](rt["call_0"](rt["NSAutoreleasePool"], sel(b"alloc")), sel(b"init"))
    try:
        ns_src = rt["call_1_str"](rt["NSString"], sel(b"stringWithUTF8String:"), trashed_path.encode("utf-8"))
        ns_dst = rt["call_1_str"](rt["NSString"], sel(b"stringWithUTF8String:"), dst_path.encode("utf-8"))
        url_src = rt["call_1_obj"](rt["NSURL"], sel(b"fileURLWithPath:"), ns_src)
        url_dst = rt["call_1_obj"](rt["NSURL"], sel(b"fileURLWithPath:"), ns_dst)
        fm = rt["call_0"](rt["NSFileManager"], sel(b"defaultManager"))
        err_ptr = ctypes.c_void_p(0)
        ok = bool(rt["move_fn"](fm, sel(b"moveItemAtURL:toURL:error:"), url_src, url_dst, ctypes.byref(err_ptr)))
        return ok and os.path.exists(dst_path)
    except Exception:
        return False
    finally:
        rt["call_0_void"](pool, sel(b"drain"))


def _mac_remove_from_trash(trashed_path: str) -> bool:
    """Xóa mục bản sao còn lại trong Thùng rác macOS sau khi đã khôi phục file thành công."""
    rt = _get_mac_objc_rt()
    if rt is None or not trashed_path:
        return False
    sel = rt["sel"]
    pool = rt["call_0"](rt["call_0"](rt["NSAutoreleasePool"], sel(b"alloc")), sel(b"init"))
    try:
        ns_p = rt["call_1_str"](rt["NSString"], sel(b"stringWithUTF8String:"), trashed_path.encode("utf-8"))
        url = rt["call_1_obj"](rt["NSURL"], sel(b"fileURLWithPath:"), ns_p)
        fm = rt["call_0"](rt["NSFileManager"], sel(b"defaultManager"))
        err_ptr = ctypes.c_void_p(0)
        return bool(rt["remove_fn"](fm, sel(b"removeItemAtURL:error:"), url, ctypes.byref(err_ptr)))
    except Exception:
        return False
    finally:
        rt["call_0_void"](pool, sel(b"drain"))


def _win32_remove_from_recycle_bin(orig_path: str) -> None:
    """Dọn bản sao tương ứng trong Windows Recycle Bin sau khi Undo khôi phục file thành công."""
    if sys.platform != "win32" or not orig_path:
        return
    try:
        abs_p = os.path.normpath(os.path.abspath(orig_path))
        drive = os.path.splitdrive(abs_p)[0]
        if not drive:
            return
        rbin_root = f"{drive}\\$Recycle.Bin"
        if not os.path.isdir(rbin_root):
            return
        want = os.path.normcase(abs_p)
        best: Optional[Tuple[float, str, str]] = None
        for sid_entry in os.scandir(rbin_root):
            if not sid_entry.is_dir():
                continue
            try:
                for entry in os.scandir(sid_entry.path):
                    if not entry.name.startswith("$I") or not entry.is_file():
                        continue
                    try:
                        with open(entry.path, "rb") as f:
                            data = f.read(4096)
                        if len(data) < 28:
                            continue
                        ver = struct.unpack("<Q", data[:8])[0]
                        raw_p = data[28:] if ver >= 2 else data[24:]
                        decoded = raw_p.decode("utf-16le", errors="ignore").split("\0", 1)[0]
                        if os.path.normcase(os.path.normpath(decoded)) == want:
                            r_path = os.path.join(sid_entry.path, "$R" + entry.name[2:])
                            mt = entry.stat().st_mtime
                            if best is None or mt > best[0]:
                                best = (mt, entry.path, r_path)
                    except OSError:
                        continue
            except OSError:
                continue
        if best is not None:
            _, i_path, r_path = best
            if os.path.isdir(r_path):
                shutil.rmtree(r_path, ignore_errors=True)
            elif os.path.exists(r_path):
                try:
                    os.remove(r_path)
                except OSError:
                    pass
            if os.path.exists(i_path):
                try:
                    os.remove(i_path)
                except OSError:
                    pass
    except Exception:
        pass


def move_to_trash(file_path: str) -> Optional[str]:
    """Chuyển file vào Thùng rác (Trash trên macOS / Recycle Bin trên Windows) để có thể khôi phục.

    Trả về đường dẫn mới trong Thùng rác (nếu hệ điều hành cung cấp), ngược lại trả về None.
    """
    abs_path = os.path.abspath(file_path)
    if not os.path.exists(abs_path):
        raise FileNotFoundError(f"Không tìm thấy file: {abs_path}")

    if sys.platform == "darwin":
        # Ưu tiên 1: Gọi trực tiếp NSFileManager.trashItemAtURL:resultingItemURL:error: (<1ms, trả về đúng đường dẫn trong Thùng rác)
        ok, trashed_path = _mac_trash_item(abs_path)
        if ok and not os.path.exists(abs_path):
            return trashed_path
        # Ưu tiên 2: JXA NSFileManager dự phòng
        jxa = (
            "ObjC.import('Foundation');"
            "var path = $.NSProcessInfo.processInfo.environment.objectForKey('PICCROP_TRASH_PATH');"
            "var url = $.NSURL.fileURLWithPath(path);"
            "var err = Ref();"
            "var ok = $.NSFileManager.defaultManager.trashItemAtURLResultingItemURLError(url, null, err);"
            "if (!ok) { throw new Error(ObjC.unwrap(err[0].localizedDescription)); }"
        )
        env = os.environ.copy()
        env["PICCROP_TRASH_PATH"] = abs_path
        proc = subprocess.run(
            ["osascript", "-l", "JavaScript", "-e", jxa],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        if not os.path.exists(abs_path):
            return None
        # Dự phòng: chuyển trực tiếp vào ~/.Trash
        trash_dir = os.path.expanduser("~/.Trash")
        if os.path.isdir(trash_dir):
            base = os.path.basename(abs_path)
            stem, ext = os.path.splitext(base)
            dst = os.path.join(trash_dir, base)
            counter = 1
            while os.path.exists(dst):
                dst = os.path.join(trash_dir, f"{stem} {counter}{ext}")
                counter += 1
            shutil.move(abs_path, dst)
            return dst
        raise OSError((proc.stderr or "Không thể chuyển file vào Thùng rác.").strip())

    if sys.platform == "win32":
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [
                ("hwnd", wintypes.HWND),
                ("wFunc", wintypes.UINT),
                ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR),
                ("fFlags", wintypes.WORD),
                ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", wintypes.LPVOID),
                ("lpszProgressTitle", wintypes.LPCWSTR),
            ]

        FO_DELETE = 3
        FOF_SILENT = 0x0004
        FOF_NOCONFIRMATION = 0x0010
        FOF_ALLOWUNDO = 0x0040
        FOF_NOERRORUI = 0x0400

        norm_win = os.path.normpath(abs_path)
        from_buf = ctypes.create_unicode_buffer(norm_win + "\0\0")
        op = SHFILEOPSTRUCTW()
        op.hwnd = None
        op.wFunc = FO_DELETE
        op.pFrom = ctypes.cast(from_buf, wintypes.LPCWSTR)
        op.pTo = None
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT
        shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
        shell32.SHFileOperationW.argtypes = [ctypes.POINTER(SHFILEOPSTRUCTW)]
        shell32.SHFileOperationW.restype = ctypes.c_int
        res = shell32.SHFileOperationW(ctypes.byref(op))
        if res != 0 or op.fAnyOperationsAborted:
            raise OSError(f"Không thể chuyển file vào Recycle Bin (mã lỗi {res}).")
        return None

    # Linux: ưu tiên gio trash / trash-put, dự phòng FreeDesktop Trash
    for cmd in (["gio", "trash", abs_path], ["trash-put", abs_path]):
        if shutil.which(cmd[0]):
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode == 0:
                return None
    trash_files = os.path.expanduser("~/.local/share/Trash/files")
    os.makedirs(trash_files, exist_ok=True)
    base = os.path.basename(abs_path)
    stem, ext = os.path.splitext(base)
    dst = os.path.join(trash_files, base)
    counter = 1
    while os.path.exists(dst):
        dst = os.path.join(trash_files, f"{stem}_{counter}{ext}")
        counter += 1
    shutil.move(abs_path, dst)
    return dst


_MAC_PACKAGE_SUFFIXES = (".app", ".photoslibrary", ".bundle", ".framework", ".pkg", ".rtfd", ".xcodeproj", ".xcworkspace")
_MAC_HIDDEN_VOLUMES = {"recovery", "preboot", "vm", "update", "xarts", "iscpreboot", "hardware"}
_MAC_NETWORK_FSTYPES = {"smbfs", "afpfs", "nfs", "webdav", "cifs", "ftp", "sshfs", "osxfuse", "macfuse", "fuse-t"}


def _is_stale_cloud_backup_name(name: str) -> bool:
    """Bỏ qua thư mục sao lưu cũ của macOS CloudStorage có hậu tố ngày giờ như '(09-10-2026 10:32)'."""
    return bool(_STALE_CLOUD_RE.search(name))


def _is_remote_or_cloud_path(path_str: str) -> bool:
    """Xác định đường dẫn thuộc CloudStorage / iCloud / ổ đĩa mạng để duyệt lười (không quét sâu gây chậm)."""
    if not path_str:
        return False
    norm = path_str.replace("\\", "/").lower()
    if norm.startswith("//"):
        return True
    if "/library/cloudstorage" in norm or "/library/mobile documents" in norm:
        return True
    if sys.platform == "darwin" and norm.startswith("/volumes/"):
        return True
    if sys.platform == "win32" and len(path_str) >= 2 and path_str[1] == ":":
        try:
            # DRIVE_REMOTE == 4
            if ctypes.windll.kernel32.GetDriveTypeW(path_str[:2] + "\\") == 4:
                return True
        except Exception:
            pass
    return False


def _mac_mount_info() -> Dict[str, Tuple[str, bool]]:
    """Đọc bảng mount macOS (<5ms) -> {mount_point: (fstype, is_nobrowse)}."""
    info: Dict[str, Tuple[str, bool]] = {}
    if sys.platform != "darwin":
        return info
    try:
        out = subprocess.check_output(["mount"], text=True, timeout=2, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            # Format: <dev> on <mount_point> (<fstype>, <opt1>, ...)
            if " on " not in line or " (" not in line:
                continue
            rest = line.split(" on ", 1)[1]
            mp, opts_part = rest.rsplit(" (", 1)
            opts = [o.strip().lower() for o in opts_part.rstrip(")").split(",")]
            fstype = opts[0] if opts else ""
            nobrowse = "nobrowse" in opts
            info[os.path.abspath(mp)] = (fstype, nobrowse)
    except Exception:
        pass
    return info


def _win_volume_label(drive_root: str) -> str:
    """Đọc tên nhãn ổ đĩa trên Windows (VD: 'Google Drive', 'Data') bằng GetVolumeInformationW."""
    if sys.platform != "win32":
        return ""
    try:
        buf = ctypes.create_unicode_buffer(261)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(drive_root),
            buf,
            261,
            None,
            None,
            None,
            None,
            0,
        )
        return buf.value.strip() if ok else ""
    except Exception:
        return ""


def _dir_has_visible_subdirs(dir_path: str) -> bool:
    try:
        with os.scandir(dir_path) as it:
            for entry in it:
                name = entry.name
                if name.startswith("."):
                    continue
                if sys.platform == "darwin" and name.lower().endswith(_MAC_PACKAGE_SUFFIXES):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=True):
                        return True
                except OSError:
                    continue
    except OSError:
        return False
    return False


def _detect_cloud_drives(home: str) -> List[Dict[str, Any]]:
    """Tự động phát hiện Google Drive, OneDrive, iCloud Drive, Dropbox đang gắn trên macOS & Windows (ẩn tên tài khoản)."""
    clouds: List[Dict[str, Any]] = []
    seen: set[str] = set()
    name_counts: Dict[str, int] = {}

    def add_cloud(base_name: str, path_str: str, icon: str) -> None:
        if not path_str or not os.path.isdir(path_str):
            return
        abs_p = os.path.abspath(path_str)
        real_key = os.path.normcase(os.path.realpath(abs_p))
        if real_key in seen:
            return
        seen.add(real_key)
        cnt = name_counts.get(base_name, 0) + 1
        name_counts[base_name] = cnt
        display_name = base_name if cnt == 1 else f"{base_name} {cnt}"
        clouds.append({
            "name": display_name,
            "path": abs_p,
            "icon": icon,
            "hasChildren": True,
        })

    if sys.platform == "darwin":
        # 1. iCloud Drive
        icloud_docs = os.path.join(home, "Library", "Mobile Documents", "com~apple~CloudDocs")
        add_cloud("iCloud Drive", icloud_docs, "icloud")

        # 2. macOS File Provider CloudStorage (Google Drive, OneDrive, Dropbox, Box…) — chỉ hiển thị tên dịch vụ, ẩn tên tài khoản
        cs_root = os.path.join(home, "Library", "CloudStorage")
        if os.path.isdir(cs_root):
            try:
                for entry in sorted(os.scandir(cs_root), key=lambda e: e.name.lower()):
                    raw_name = entry.name
                    if raw_name.startswith(".") or _is_stale_cloud_backup_name(raw_name):
                        continue
                    try:
                        if not entry.is_dir(follow_symlinks=True):
                            continue
                    except OSError:
                        continue
                    low = raw_name.lower()
                    if low.startswith("googledrive"):
                        add_cloud("Google Drive", entry.path, "gdrive")
                    elif low.startswith("onedrive"):
                        add_cloud("OneDrive", entry.path, "onedrive")
                    elif low.startswith("dropbox"):
                        add_cloud("Dropbox", entry.path, "dropbox")
                    elif low.startswith("box"):
                        add_cloud("Box", entry.path, "cloud")
                    elif low.startswith("pcloud"):
                        add_cloud("pCloud", entry.path, "cloud")
                    elif low.startswith("mega"):
                        add_cloud("MEGA", entry.path, "cloud")
                    elif low.startswith("iclouddrive"):
                        # Đã thêm iCloud Drive chuẩn ở trên
                        continue
                    else:
                        # Bỏ phần hậu tố tài khoản sau dấu '-' nếu có
                        service_only = raw_name.split("-", 1)[0].strip() or raw_name
                        add_cloud(service_only, entry.path, "cloud")
            except OSError:
                pass

        # 3. Các thư mục cloud truyền thống đặt trực tiếp trong Home (nếu có)
        add_cloud("Google Drive", os.path.join(home, "Google Drive"), "gdrive")
        add_cloud("OneDrive", os.path.join(home, "OneDrive"), "onedrive")
        add_cloud("Dropbox", os.path.join(home, "Dropbox"), "dropbox")

    elif sys.platform == "win32":
        # 1. OneDrive (Personal & Business) qua biến môi trường chuẩn của Windows — ẩn tên tài khoản/tổ chức
        for env_key in ("OneDriveConsumer", "OneDriveCommercial", "OneDrive"):
            p = os.environ.get(env_key, "").strip()
            if p and os.path.isdir(p):
                add_cloud("OneDrive", p, "onedrive")

        # 2. Google Drive for Desktop (thường gắn thành ổ đĩa G:\ hoặc thư mục My Drive)
        import string

        for ch in string.ascii_uppercase:
            drv = f"{ch}:\\"
            if not os.path.isdir(drv):
                continue
            vlabel = _win_volume_label(drv)
            if "google drive" in vlabel.lower():
                add_cloud("Google Drive", drv, "gdrive")
        add_cloud("Google Drive", os.path.join(home, "Google Drive"), "gdrive")
        add_cloud("iCloud Drive", os.path.join(home, "iCloudDrive"), "icloud")
        add_cloud("Dropbox", os.path.join(home, "Dropbox"), "dropbox")

    else:
        add_cloud("Google Drive", os.path.join(home, "Google Drive"), "gdrive")
        add_cloud("OneDrive", os.path.join(home, "OneDrive"), "onedrive")
        add_cloud("Dropbox", os.path.join(home, "Dropbox"), "dropbox")

    return clouds


def _probe_dir_permission(path_str: str) -> Tuple[str, str]:
    """Kiểm tra nhanh quyền đọc thư mục/ổ đĩa (chỉ đọc tối đa 1 mục, <1ms)."""
    if not path_str:
        return "unavailable", "Đường dẫn trống"
    abs_p = os.path.abspath(os.path.expanduser(path_str))
    try:
        if not os.path.exists(abs_p):
            return "unavailable", "Không tồn tại hoặc chưa gắn"
        with os.scandir(abs_p) as it:
            next(it, None)
        return "granted", "Đã cấp quyền truy cập"
    except PermissionError:
        return "denied", "Chưa được cấp quyền truy cập"
    except OSError as exc:
        if getattr(exc, "errno", None) in (1, 13):  # EPERM / EACCES
            return "denied", "Chưa được cấp quyền truy cập"
        return "unavailable", str(exc)


def _scan_fs_permissions(current_folder: Optional[str] = None) -> Dict[str, Any]:
    """Quét song song trạng thái quyền truy cập các ổ đĩa, đám mây, thư mục bảo vệ và Thùng rác."""
    home = os.path.abspath(os.path.expanduser("~"))
    roots = _fs_roots(current_folder)
    candidates: List[Tuple[str, str, str, str, str]] = []
    seen: set[str] = set()

    def _queue(name: str, p: str, category: str, icon: str, settings_pane: str = "files_and_folders") -> None:
        if not p:
            return
        abs_p = os.path.abspath(os.path.expanduser(p))
        key = _norm_folder_key(abs_p)
        if key in seen:
            return
        seen.add(key)
        candidates.append((name, abs_p, category, icon, settings_pane))

    # 1. Các ổ đĩa gắn trong, ổ đĩa gắn ngoài (USB/SSD) và ổ đĩa mạng
    for vol in roots.get("volumes", []):
        p = vol.get("path", "")
        is_ext = sys.platform == "darwin" and p.startswith("/Volumes/")
        _queue(vol.get("name") or p, p, "drive", "drive", "removable_volumes" if is_ext else "full_disk_access")
    for nd in roots.get("networkDrives", []):
        _queue(nd.get("name") or nd.get("path", ""), nd.get("path", ""), "drive", "network", "files_and_folders")

    # 2. Đám mây (iCloud Drive, Google Drive, OneDrive, Dropbox)
    for cd in roots.get("cloudDrives", []):
        _queue(cd.get("name") or cd.get("path", ""), cd.get("path", ""), "cloud", cd.get("icon") or "cloud", "files_and_folders")

    # 3. Các thư mục hệ thống được macOS/Windows bảo vệ + Thùng rác
    for sub, icon in (("Desktop", "desktop"), ("Documents", "documents"), ("Downloads", "downloads"), ("Pictures", "pictures")):
        _queue(sub, os.path.join(home, sub), "folder", icon, "files_and_folders")
    if sys.platform == "darwin":
        _queue("Thùng rác (~/.Trash)", _macos_trash_dir(), "folder", "trash", "full_disk_access")

    items: List[Dict[str, Any]] = []
    if candidates:
        workers = min(6, len(candidates))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            statuses = list(pool.map(lambda c: _probe_dir_permission(c[1]), candidates))
        for (name, abs_p, category, icon, settings_pane), (status, reason) in zip(candidates, statuses):
            if status == "unavailable":
                continue
            items.append({
                "name": name,
                "path": abs_p,
                "category": category,
                "icon": icon,
                "status": status,
                "reason": reason,
                "settingsPane": settings_pane,
            })

    denied_count = sum(1 for it in items if it["status"] == "denied")
    return {
        "platform": sys.platform,
        "items": items,
        "deniedCount": denied_count,
    }


def _open_os_privacy_settings(pane: str = "files_and_folders") -> Tuple[bool, str]:
    """Mở đúng trang Cài đặt quyền truy cập của macOS / Windows."""
    try:
        if sys.platform == "darwin":
            urls = {
                "files_and_folders": "x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders",
                "full_disk_access": "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles",
                "removable_volumes": "x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders",
            }
            target_url = urls.get(pane, urls["files_and_folders"])
            subprocess.Popen(["open", target_url])
            if pane == "full_disk_access":
                return True, "Đã mở Cài đặt hệ thống → Toàn quyền truy cập ổ đĩa (hãy bật PicCrop, sau đó mở lại ứng dụng nếu macOS yêu cầu)."
            return True, "Đã mở Cài đặt hệ thống → Tệp & Thư mục (hãy bật công tắc cho các thư mục/ổ đĩa trong mục PicCrop)."
        if sys.platform == "win32":
            os.startfile("ms-settings:privacy-broadfilesystemaccess")  # type: ignore[attr-defined]
            return True, "Đã mở Cài đặt quyền truy cập hệ thống file của Windows."
        return False, "Hệ điều hành hiện tại không có trang cài đặt quyền riêng tư tự động."
    except Exception as exc:
        return False, f"Không mở được Cài đặt hệ thống: {exc}"


def _fs_roots(current_folder: Optional[str]) -> Dict[str, Any]:
    home = os.path.expanduser("~")
    fav_specs = [
        ("Pictures", "pictures"),
        ("Desktop", "desktop"),
        ("Downloads", "downloads"),
        ("Documents", "documents"),
    ]
    favorites: List[Dict[str, Any]] = []
    for sub, icon in fav_specs:
        full = os.path.join(home, sub)
        if os.path.isdir(full):
            favorites.append({
                "name": os.path.basename(full),
                "path": os.path.abspath(full),
                "icon": icon,
                "hasChildren": True,
            })
    favorites.append({
        "name": os.path.basename(home) or "Home",
        "path": os.path.abspath(home),
        "icon": "home",
        "hasChildren": True,
    })

    cloud_drives = _detect_cloud_drives(home)
    cloud_paths_norm = {os.path.normcase(c["path"]) for c in cloud_drives}

    volumes: List[Dict[str, Any]] = []
    network_drives: List[Dict[str, Any]] = []

    if sys.platform == "darwin":
        mount_info = _mac_mount_info()
        vol_root = "/Volumes"
        if os.path.isdir(vol_root):
            try:
                for entry in sorted(os.scandir(vol_root), key=lambda e: e.name.lower()):
                    if entry.name.startswith("."):
                        continue
                    if entry.name.lower() in _MAC_HIDDEN_VOLUMES:
                        continue
                    try:
                        if not entry.is_dir(follow_symlinks=True):
                            continue
                    except OSError:
                        continue
                    abs_p = os.path.abspath(entry.path)
                    real_p = os.path.realpath(entry.path)
                    fstype, nobrowse = mount_info.get(abs_p, ("", False))
                    if nobrowse and real_p != "/":
                        continue
                    if fstype in _MAC_NETWORK_FSTYPES:
                        network_drives.append({
                            "name": entry.name,
                            "path": abs_p,
                            "icon": "network",
                            "hasChildren": True,
                        })
                    elif "googledrive" in entry.name.lower().replace(" ", ""):
                        if os.path.normcase(abs_p) not in cloud_paths_norm:
                            cloud_drives.append({
                                "name": "Google Drive",
                                "path": abs_p,
                                "icon": "gdrive",
                                "hasChildren": True,
                            })
                            cloud_paths_norm.add(os.path.normcase(abs_p))
                    else:
                        volumes.append({
                            "name": entry.name,
                            "path": real_p if real_p == "/" else abs_p,
                            "icon": "drive",
                            "hasChildren": True,
                        })
            except OSError:
                pass
    elif sys.platform == "win32":
        import string

        for ch in string.ascii_uppercase:
            drv = f"{ch}:\\"
            if not os.path.isdir(drv):
                continue
            if os.path.normcase(os.path.abspath(drv)) in cloud_paths_norm:
                continue
            vlabel = _win_volume_label(drv)
            dtype = 0
            try:
                dtype = int(ctypes.windll.kernel32.GetDriveTypeW(drv))
            except Exception:
                dtype = 0
            display_name = f"{vlabel} ({ch}:)" if vlabel else f"{ch}:"
            if dtype == 4:  # DRIVE_REMOTE (ổ đĩa mạng)
                network_drives.append({
                    "name": display_name,
                    "path": drv,
                    "icon": "network",
                    "hasChildren": True,
                })
            else:
                volumes.append({
                    "name": display_name,
                    "path": drv,
                    "icon": "drive",
                    "hasChildren": True,
                })
    else:
        volumes.append({"name": "/", "path": "/", "icon": "drive", "hasChildren": True})

    default_folder = current_folder
    if not default_folder or not os.path.isdir(default_folder):
        for cand in (os.path.join(home, "Pictures"), os.path.join(home, "Desktop"), home):
            if os.path.isdir(cand):
                default_folder = os.path.abspath(cand)
                break

    return {
        "home": os.path.abspath(home),
        "currentFolder": current_folder,
        "defaultFolder": default_folder,
        "favorites": favorites,
        "cloudDrives": cloud_drives,
        "volumes": volumes,
        "networkDrives": network_drives,
        "trash": {
            "name": "Thùng rác",
            "path": TRASH_VIRTUAL_PATH,
            "icon": "trash",
            "hasChildren": False,
        },
    }


def _fs_children(folder_path: str) -> List[Dict[str, Any]]:
    abs_dir = os.path.abspath(os.path.expanduser(folder_path))
    if not os.path.isdir(abs_dir):
        return []
    is_remote = _is_remote_or_cloud_path(abs_dir)
    folders: List[Dict[str, Any]] = []
    try:
        with os.scandir(abs_dir) as it:
            for entry in it:
                name = entry.name
                if name.startswith("."):
                    continue
                if sys.platform == "darwin" and name.lower().endswith(_MAC_PACKAGE_SUFFIXES):
                    continue
                try:
                    if not entry.is_dir(follow_symlinks=True):
                        continue
                except OSError:
                    continue
                folders.append({
                    "name": name,
                    "path": os.path.abspath(entry.path),
                    # Trên ổ mạng / Google Drive / OneDrive: không gọi scandir lồng thêm cho từng thư mục con để mở siêu nhanh
                    "hasChildren": True if is_remote else _dir_has_visible_subdirs(entry.path),
                })
    except OSError:
        return []
    folders.sort(key=lambda item: item["name"].lower())
    return folders


def _norm_search_text(text: str) -> str:
    """Chuẩn hóa chuỗi tìm kiếm (NFC -> lowercase -> bỏ dấu tiếng Việt -> chuẩn hóa dấu phân cách)."""
    nfc = unicodedata.normalize("NFC", text).lower()
    low = nfc.replace("đ", "d")
    decomposed = unicodedata.normalize("NFKD", low)
    no_acc = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    # Đổi các ký tự phân cách tên file (_, -, ., /, ngoặc) thành khoảng trắng để tách từ tự nhiên
    cleaned = "".join(" " if ch in "_-./\\()[]{}|," else ch for ch in no_acc)
    return " ".join(cleaned.split())


def _match_search_score(name: str, q_nfc: str, q_joined: str, q_tokens: List[str], q_compact: str) -> int:
    """Chấm điểm khớp tên file/thư mục (0 = không khớp; càng cao càng chính xác). Hỗ trợ cả có dấu & không dấu."""
    if not name or not q_tokens:
        return 0
    name_nfc = unicodedata.normalize("NFC", name).lower()
    name_norm = _norm_search_text(name)
    name_compact = name_norm.replace(" ", "")

    score = 0
    if q_nfc and q_nfc in name_nfc:
        score = 40
    elif q_joined and q_joined in name_norm:
        score = 30
    elif q_compact and len(q_compact) >= 2 and q_compact in name_compact:
        score = 26
    elif all(tok in name_norm or tok in name_compact for tok in q_tokens):
        score = 20
    else:
        return 0

    if name_norm.startswith(q_joined) or (q_compact and name_compact.startswith(q_compact)):
        score += 8
    return score


def _unique_dest_path(dest_dir: str, filename: str) -> str:
    """Tạo đường dẫn đích không trùng lặp (kiểu Finder: name_copy.ext, name_copy_2.ext)."""
    cand = os.path.join(dest_dir, filename)
    if not os.path.exists(cand):
        return cand
    stem, ext = os.path.splitext(filename)
    idx = 1
    while True:
        suffix = "_copy" if idx == 1 else f"_copy_{idx}"
        cand = os.path.join(dest_dir, f"{stem}{suffix}{ext}")
        if not os.path.exists(cand):
            return cand
        idx += 1


def _unique_dest_dir_path(dest_dir: str, folder_name: str) -> str:
    """Tạo đường dẫn thư mục đích không trùng lặp (name_copy, name_copy2...)."""
    cand = os.path.join(dest_dir, folder_name)
    if not os.path.exists(cand):
        return cand
    idx = 1
    while True:
        suffix = "_copy" if idx == 1 else f"_copy{idx}"
        cand = os.path.join(dest_dir, f"{folder_name}{suffix}")
        if not os.path.exists(cand):
            return cand
        idx += 1


def _merge_directory(
    src_dir: str,
    dst_dir: str,
    mode: str,
    log_steps: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """Trộn đệ quy toàn bộ nội dung thư mục nguồn vào thư mục đích (ghi nhật ký từng bước để Undo/Redo an toàn)."""
    if not os.path.isdir(dst_dir):
        os.makedirs(dst_dir, exist_ok=True)
        if log_steps is not None:
            log_steps.append({"kind": "mkdir_created", "dst": os.path.abspath(dst_dir)})
    with os.scandir(src_dir) as it:
        entries = list(it)
    for entry in entries:
        src_item = os.path.abspath(entry.path)
        dst_item = os.path.abspath(os.path.join(dst_dir, entry.name))
        try:
            is_sub = entry.is_dir(follow_symlinks=False)
        except OSError:
            continue
        if is_sub:
            if not os.path.exists(dst_item):
                if mode == "cut":
                    shutil.move(src_item, dst_item)
                    if log_steps is not None:
                        log_steps.append({"kind": "move_dir", "src": src_item, "dst": dst_item})
                else:
                    shutil.copytree(src_item, dst_item)
                    if log_steps is not None:
                        log_steps.append({"kind": "copy_dir", "src": src_item, "dst": dst_item})
            elif os.path.isdir(dst_item):
                _merge_directory(src_item, dst_item, mode, log_steps=log_steps)
            else:
                alt_dir = os.path.abspath(_unique_dest_dir_path(dst_dir, entry.name))
                if mode == "cut":
                    shutil.move(src_item, alt_dir)
                    if log_steps is not None:
                        log_steps.append({"kind": "move_dir", "src": src_item, "dst": alt_dir})
                else:
                    shutil.copytree(src_item, alt_dir)
                    if log_steps is not None:
                        log_steps.append({"kind": "copy_dir", "src": src_item, "dst": alt_dir})
        else:
            target_file = os.path.abspath(
                _unique_dest_path(dst_dir, entry.name) if os.path.exists(dst_item) else dst_item
            )
            if mode == "cut":
                shutil.move(src_item, target_file)
                if log_steps is not None:
                    log_steps.append({"kind": "move_file", "src": src_item, "dst": target_file})
            else:
                shutil.copy2(src_item, target_file)
                if log_steps is not None:
                    log_steps.append({"kind": "copy_file", "src": src_item, "dst": target_file})
    if mode == "cut":
        try:
            os.rmdir(src_dir)
            if log_steps is not None:
                log_steps.append({"kind": "rmdir_removed", "src": os.path.abspath(src_dir)})
        except OSError:
            pass


_SEARCH_SKIP_DIRS = {
    "node_modules",
    "__pycache__",
    ".git",
    ".venv",
    "venv",
    "library",
    "applications",
    "system",
    "volumes",
    "appdata",
    "$recycle.bin",
    "windows",
    "program files",
    "program files (x86)",
}


def _fs_search(
    query: str,
    root_specs: List[Tuple[str, int]],
    max_folders: int = 40,
    max_files: int = 80,
    max_dirs_scanned: int = 2400,
    time_budget_sec: float = 1.6,
) -> Dict[str, Any]:
    """Tìm kiếm nhanh & chính xác thư mục và file ảnh theo tên (hỗ trợ tiếng Việt có dấu / không dấu, NFC & NFD, nhiều từ)."""
    q_raw = query.strip()
    if not q_raw:
        return {"folders": [], "files": [], "truncated": False}

    q_nfc = unicodedata.normalize("NFC", q_raw).lower()
    q_joined = _norm_search_text(q_raw)
    q_tokens = [t for t in q_joined.split() if t]
    q_compact = q_joined.replace(" ", "")
    if not q_tokens:
        return {"folders": [], "files": [], "truncated": False}

    folders_scored: List[Tuple[int, int, str, Dict[str, Any]]] = []
    files_scored: List[Tuple[int, int, str, Dict[str, Any]]] = []
    seen_real_dirs: set[str] = set()
    seen_folder_paths: set[str] = set()
    seen_file_paths: set[str] = set()
    queue: deque[Tuple[str, int, int, int]] = deque()  # (dir_path, depth, max_depth, root_priority)

    for prio, (r, max_d) in enumerate(root_specs):
        if not r:
            continue
        abs_r = os.path.abspath(os.path.expanduser(r))
        if not os.path.isdir(abs_r):
            continue
        rk = os.path.normcase(os.path.realpath(abs_r))
        if rk in seen_real_dirs:
            continue
        seen_real_dirs.add(rk)
        queue.append((abs_r, 0, max_d, prio))

    scanned = 0
    truncated = False
    deadline = time.monotonic() + time_budget_sec

    while queue:
        if scanned >= max_dirs_scanned or time.monotonic() > deadline:
            truncated = True
            break
        cur_dir, depth, max_d, prio = queue.popleft()
        scanned += 1
        cur_name = os.path.basename(cur_dir) or cur_dir
        try:
            with os.scandir(cur_dir) as it:
                entries = list(it)
        except OSError:
            continue

        for entry in entries:
            name = entry.name
            if name.startswith("."):
                continue
            name_low = name.lower()
            if sys.platform == "darwin" and name_low.endswith(_MAC_PACKAGE_SUFFIXES):
                continue
            try:
                is_dir = entry.is_dir(follow_symlinks=True)
            except OSError:
                continue

            if is_dir:
                if name_low in _SEARCH_SKIP_DIRS:
                    continue
                abs_p = os.path.abspath(entry.path)
                rk = os.path.normcase(os.path.realpath(abs_p))
                score = _match_search_score(name, q_nfc, q_joined, q_tokens, q_compact)
                if score > 0 and rk not in seen_folder_paths:
                    seen_folder_paths.add(rk)
                    folders_scored.append((
                        score + (6 if prio == 0 else 0),
                        depth,
                        name_low,
                        {
                            "name": name,
                            "path": abs_p,
                            "parentName": cur_name,
                            "hasChildren": True,
                        },
                    ))
                if depth + 1 <= max_d and rk not in seen_real_dirs:
                    seen_real_dirs.add(rk)
                    queue.append((abs_p, depth + 1, max_d, prio))
            else:
                ext = os.path.splitext(name_low)[1]
                if ext not in SUPPORTED_IMAGE_EXTENSIONS:
                    continue
                score = _match_search_score(name, q_nfc, q_joined, q_tokens, q_compact)
                if score > 0:
                    abs_f = os.path.abspath(entry.path)
                    fk = os.path.normcase(abs_f)
                    if fk in seen_file_paths:
                        continue
                    seen_file_paths.add(fk)
                    fsize = None
                    try:
                        fsize = int(entry.stat(follow_symlinks=True).st_size)
                    except OSError:
                        pass
                    files_scored.append((
                        score + (6 if prio == 0 else 0),
                        depth,
                        name_low,
                        {
                            "name": name,
                            "path": abs_f,
                            "dirPath": cur_dir,
                            "dirName": cur_name,
                            "fileSize": fsize,
                        },
                    ))

    folders_scored.sort(key=lambda x: (-x[0], x[1], x[2]))
    files_scored.sort(key=lambda x: (-x[0], x[1], x[2]))
    return {
        "folders": [x[3] for x in folders_scored[:max_folders]],
        "files": [x[3] for x in files_scored[:max_files]],
        "truncated": truncated,
    }


def _encode_image_from_path_fast(src_path: str, max_dim: int, quality: int = 86) -> Tuple[bytes, str]:
    """Đọc và thu nhỏ trực tiếp trong 1 lần mở file (giữ PNG nếu có alpha, ngược lại dùng JPEG draft siêu nhanh)."""
    try:
        with Image.open(src_path) as opened:
            has_alpha = opened.mode in ("RGBA", "LA", "PA") or (
                opened.mode == "P" and "transparency" in opened.info
            )
            if getattr(opened, "is_animated", False):
                try:
                    opened.seek(0)
                except Exception:
                    pass
            if not has_alpha and getattr(opened, "format", None) == "JPEG" and max(opened.size) > max_dim * 2:
                try:
                    opened.draft("RGB", (max_dim * 2, max_dim * 2))
                except Exception:
                    pass
            work = ImageOps.exif_transpose(opened)
            if has_alpha:
                work = work.convert("RGBA")
                if max(work.size) > max_dim:
                    work.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                work.save(buf, format="PNG", compress_level=1, optimize=False)
                return buf.getvalue(), "image/png"
            work = work.convert("RGB")
            if max(work.size) > max_dim:
                work.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            work.save(buf, format="JPEG", quality=quality)
            return buf.getvalue(), "image/jpeg"
    except Exception:
        work = load_image(src_path, max_dim=max_dim)
        buf = io.BytesIO()
        work.save(buf, format="JPEG", quality=quality)
        return buf.getvalue(), "image/jpeg"


def _encode_image_bytes(img: Image.Image, max_dim: Optional[int] = None, fmt: str = "JPEG", quality: int = 90) -> bytes:
    work = img
    if max_dim and max(work.size) > max_dim:
        work = work.copy()
        work.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    if fmt.upper() == "PNG" or work.mode == "RGBA":
        (work if work.mode == "RGBA" else work.convert("RGB")).save(buf, format="PNG", optimize=False)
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


def _build_win32_dropfiles_blob(paths: List[str]) -> bytes:
    """Tạo khối nhị phân DROPFILES (CF_HDROP, UTF-16LE) chuẩn Windows cho danh sách file."""
    norm_paths = [os.path.normpath(os.path.abspath(str(p))) for p in paths if p]
    if not norm_paths:
        raise ValueError("Danh sách file rỗng.")
    # DROPFILES struct (20 bytes): DWORD pFiles=20, POINT pt=(0,0), BOOL fNC=0, BOOL fWide=1
    header = struct.pack("<IiiII", 20, 0, 0, 0, 1)
    payload = ("\0".join(norm_paths) + "\0\0").encode("utf-16le")
    return header + payload


def _win32_copy_files_to_clipboard(paths: List[str]) -> None:
    """Sao chép danh sách file vào Windows Clipboard (CF_HDROP) bằng Win32 API 64-bit safe, hỗ trợ tiếng Việt Unicode."""
    valid_paths = [os.path.normpath(os.path.abspath(p)) for p in paths if p and os.path.isfile(p)]
    if not valid_paths:
        raise RuntimeError("Không tìm thấy file ảnh hợp lệ để sao chép.")

    try:
        from ctypes import wintypes

        blob = _build_win32_dropfiles_blob(valid_paths)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32 = ctypes.WinDLL("user32", use_last_error=True)

        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.restype = wintypes.BOOL
        kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalFree.restype = wintypes.HGLOBAL

        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = wintypes.BOOL
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.SetClipboardData.restype = wintypes.HANDLE
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = wintypes.BOOL

        GMEM_MOVEABLE = 0x0002
        GMEM_ZEROINIT = 0x0040
        CF_HDROP = 15

        hglobal = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, len(blob))
        if not hglobal:
            raise ctypes.WinError(ctypes.get_last_error())

        ptr = kernel32.GlobalLock(hglobal)
        if not ptr:
            kernel32.GlobalFree(hglobal)
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ctypes.memmove(ptr, blob, len(blob))
        finally:
            kernel32.GlobalUnlock(hglobal)

        opened = False
        for _ in range(12):
            if user32.OpenClipboard(None):
                opened = True
                break
            time.sleep(0.025)
        if not opened:
            kernel32.GlobalFree(hglobal)
            raise RuntimeError("Clipboard Windows đang bận.")

        try:
            if not user32.EmptyClipboard():
                kernel32.GlobalFree(hglobal)
                raise ctypes.WinError(ctypes.get_last_error())
            if not user32.SetClipboardData(CF_HDROP, hglobal):
                kernel32.GlobalFree(hglobal)
                raise ctypes.WinError(ctypes.get_last_error())
            # Sau khi SetClipboardData thành công, Windows quản lý hglobal -> không gọi GlobalFree
            return
        finally:
            user32.CloseClipboard()
    except Exception:
        # Dự phòng PowerShell STA (.NET System.Windows.Forms.Clipboard.SetFileDropList) — tương thích Windows PowerShell 5.1 & 7
        add_lines = "\n".join(
            f"$list.Add('{p.replace(chr(39), chr(39) * 2)}') | Out-Null" for p in valid_paths
        )
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms\n"
            "$list = New-Object System.Collections.Specialized.StringCollection\n"
            f"{add_lines}\n"
            "[System.Windows.Forms.Clipboard]::SetFileDropList($list)\n"
        )
        enc_cmd = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-STA",
                "-WindowStyle",
                "Hidden",
                "-EncodedCommand",
                enc_cmd,
            ],
            check=True,
            timeout=12,
            creationflags=creationflags,
        )


def create_server(
    state: Optional[StudioState] = None,
    port: int = 0,
    shutdown_event: Optional[threading.Event] = None,
) -> Tuple[ThreadingHTTPServer, StudioState]:
    """Khởi tạo máy chủ HTTP cục bộ chạy 100% offline trên 127.0.0.1."""
    studio = state or StudioState()
    stop_evt = shutdown_event or threading.Event()

    static_cache: Dict[str, Tuple[float, bytes, str]] = {}

    class _FastThreadingHTTPServer(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    class RequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 12

        def setup(self) -> None:
            super().setup()
            try:
                self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass

        def log_message(self, format: str, *args: Any) -> None:
            # Tắt log console thừa để giữ terminal sạch
            return

        def _send_json(self, data: Any, status: int = 200) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

        def _send_bytes(
            self,
            raw: bytes,
            content_type: str,
            status: int = 200,
            cache_control: str = "no-store",
        ) -> None:
            try:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", cache_control)
                self.end_headers()
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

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

            if path == "/api/fs/roots":
                roots = _fs_roots(studio.current_folder)
                roots["favorites"] = studio.get_favorites_list(roots.get("favorites", []))
                with studio.lock:
                    roots["savedDefaultFolder"] = studio.default_folder
                    roots["savedDefaultFolderLabel"] = studio.default_folder_label
                    roots["folderColors"] = dict(studio.folder_colors)
                self._send_json(roots)
                return

            if path == "/api/fs/permissions":
                self._send_json(_scan_fs_permissions(studio.current_folder))
                return

            if path == "/api/fs/children":
                raw_dir = qs.get("path", [""])[0]
                if not raw_dir:
                    self._send_json({"path": "", "folders": []})
                    return
                self._send_json({"path": os.path.abspath(os.path.expanduser(raw_dir)), "folders": _fs_children(raw_dir)})
                return

            if path == "/api/fs/thumb":
                raw_p = qs.get("path", [""])[0].strip()
                if not raw_p:
                    self._send_json({"error": "Thiếu đường dẫn ảnh"}, status=400)
                    return
                abs_p = os.path.abspath(os.path.expanduser(raw_p))
                if not os.path.isfile(abs_p):
                    self._send_json({"error": "Không tìm thấy file"}, status=404)
                    return
                ext = os.path.splitext(abs_p)[1].lower()
                if ext not in SUPPORTED_IMAGE_EXTENSIONS:
                    self._send_json({"error": "Không phải file ảnh"}, status=400)
                    return
                try:
                    raw, ctype = _encode_image_from_path_fast(abs_p, max_dim=160, quality=82)
                    self._send_bytes(raw, ctype, cache_control="private, max-age=1800")
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            if path == "/api/fs/search":
                q = qs.get("q", [""])[0].strip()
                raw_root = qs.get("root", [""])[0].strip()
                scope = qs.get("scope", ["all"])[0].strip().lower()
                if not q:
                    self._send_json({"folders": [], "files": [], "truncated": False})
                    return
                search_specs: List[Tuple[str, int]] = []
                if raw_root:
                    search_specs.append((raw_root, 6))
                elif studio.current_folder:
                    search_specs.append((studio.current_folder, 6))

                # Khi tìm toàn cục (mặc định từ ô Search trên topbar), quét thêm Yêu thích & Đám mây để luôn tìm ra thư mục/file khác
                if scope != "root_only" and not raw_root:
                    home = os.path.abspath(os.path.expanduser("~"))
                    roots_meta = _fs_roots(studio.current_folder)
                    for fav in studio.get_favorites_list(roots_meta.get("favorites", [])):
                        fp = fav.get("path", "")
                        if not fp:
                            continue
                        is_home = os.path.normcase(os.path.abspath(fp)) == os.path.normcase(home)
                        search_specs.append((fp, 1 if is_home else 4))
                    for cd in roots_meta.get("cloudDrives", []):
                        cp = cd.get("path", "")
                        if cp:
                            search_specs.append((cp, 2))
                res = _fs_search(q, search_specs)
                self._send_json(res)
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
                                ctype = "image/png" if cached[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
                                self._send_bytes(cached, ctype, cache_control="private, max-age=3600, immutable")
                                return
                        src_path = doc.original_source_path() if kind == "original" else doc.current_source_path()

                    # Đọc trực tiếp bằng JPEG draft() nếu là thumbnail / ảnh lưới chưa nạp vào RAM nóng (giữ PNG nếu có alpha trong suốt)
                    if src_path and os.path.isfile(src_path) and max_dim <= 520:
                        raw, ctype = _encode_image_from_path_fast(src_path, max_dim=max_dim, quality=quality)
                    else:
                        with studio.lock:
                            doc = studio.get_doc_by_id(doc_id)
                            if doc is None:
                                self._send_json({"error": "Không tìm thấy ảnh"}, status=404)
                                return
                            img_copy = doc.original if kind == "original" else doc.current
                        use_png = img_copy.mode == "RGBA"
                        raw = _encode_image_bytes(img_copy, max_dim=max_dim, fmt="PNG" if use_png else "JPEG", quality=quality)
                        ctype = "image/png" if use_png else "image/jpeg"
                        del img_copy

                    if max_dim <= 520:
                        with studio.lock:
                            studio._thumb_cache[cache_key] = raw
                            studio._thumb_cache.move_to_end(cache_key)
                            while len(studio._thumb_cache) > 256:
                                studio._thumb_cache.popitem(last=False)

                    # URL ảnh đã gắn ?v=<version> bất biến -> cho phép WKWebView / WebView2 giữ trong RAM cache
                    self._send_bytes(raw, ctype, cache_control="private, max-age=3600, immutable")
                    return

            if path.startswith("/api/pdf/print-page/"):
                parts = path.strip("/").split("/")
                # /api/pdf/print-page/<token>/<page_idx>
                if len(parts) == 5:
                    _, _, _, token, idx_str = parts
                    with studio.lock:
                        job = studio._print_jobs.get(token)
                    if not job:
                        self._send_json({"error": "Phiên in đã hết hạn"}, status=404)
                        return
                    try:
                        page_idx = int(idx_str)
                    except ValueError:
                        self._send_json({"error": "Trang không hợp lệ"}, status=400)
                        return
                    cfg: PdfExportConfig = job["cfg"]
                    doc_ids = job["docIds"]
                    with studio.lock:
                        if doc_ids:
                            id_set = {str(i) for i in doc_ids}
                            selected_docs = [d for d in studio.documents if d.doc_id in id_set]
                        else:
                            selected_docs = list(studio.documents)
                    total_pages = get_total_pages(len(selected_docs), cfg.images_per_page)
                    if not selected_docs or page_idx < 0 or page_idx >= total_pages:
                        self._send_json({"error": "Không tìm thấy trang in"}, status=404)
                        return
                    start = page_idx * cfg.images_per_page
                    pw, ph = get_page_size_px(cfg.page_size, cfg.orientation, cfg.dpi)
                    cols, rows = get_grid_dimensions(cfg.images_per_page, cfg.orientation)
                    max_cell_px = max(480, int(round(max(pw / cols, ph / rows) * 1.15)))
                    chunk = []
                    for d in selected_docs[start : start + cfg.images_per_page]:
                        src_path = d.current_source_path()
                        if src_path and os.path.isfile(src_path):
                            im = load_image(src_path, max_dim=max_cell_px)
                        else:
                            im = d.current
                            if max(im.size) > max_cell_px:
                                im.thumbnail((max_cell_px, max_cell_px), Image.Resampling.LANCZOS)
                        chunk.append(im)
                    rendered = render_pdf_page(
                        chunk,
                        config=cfg,
                        page_index=page_idx,
                        total_pages=total_pages,
                    )
                    del chunk
                    raw = _encode_image_bytes(rendered, fmt="JPEG", quality=95)
                    del rendered
                    self._send_bytes(raw, "image/jpeg")
                    return

            if path.startswith("/print-view/"):
                token = path.strip("/").split("/", 1)[1]
                with studio.lock:
                    job = studio._print_jobs.get(token)
                if not job:
                    self._send_json({"error": "Phiên in không tồn tại"}, status=404)
                    return
                cfg = job["cfg"]
                w_mm, h_mm = PAGE_SIZES_MM.get(cfg.page_size, PAGE_SIZES_MM["A4"])
                if cfg.orientation == "landscape":
                    w_mm, h_mm = h_mm, w_mm
                pages_html = "\n".join(
                    f'<div class="print-page"><img src="/api/pdf/print-page/{token}/{i}" alt="" /></div>'
                    for i in range(job["pageCount"])
                )
                html = (
                    "<!doctype html><html><head><meta charset='utf-8'><title>PicCrop — Print</title>"
                    f"<style>@page {{ size: {w_mm}mm {h_mm}mm; margin: 0; }} "
                    "html, body { margin: 0; padding: 0; background: #fff; } "
                    f".print-page {{ width: {w_mm}mm; height: {h_mm}mm; page-break-after: always; break-after: page; overflow: hidden; display: flex; align-items: center; justify-content: center; }} "
                    ".print-page:last-child { page-break-after: auto; break-after: auto; } "
                    ".print-page img { width: 100%; height: 100%; object-fit: contain; display: block; }"
                    "</style></head><body>"
                    f"{pages_html}"
                    "</body></html>"
                )
                self._send_bytes(html.encode("utf-8"), "text/html; charset=utf-8")
                return

            # Phục vụ tài nguyên tĩnh cục bộ (HTML/CSS/JS) từ RAM cache (tự làm mới nếu file đổi mtime)
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            full_path = os.path.normpath(os.path.join(WEB_DIR, rel))
            if not full_path.startswith(os.path.normpath(WEB_DIR)) or not os.path.isfile(full_path):
                self._send_json({"error": "Not found"}, status=404)
                return

            try:
                mtime = os.path.getmtime(full_path)
            except OSError:
                mtime = 0.0
            cached_static = static_cache.get(full_path)
            if cached_static is not None and cached_static[0] == mtime:
                data, ctype = cached_static[1], cached_static[2]
            else:
                ctype = mimetypes.guess_type(full_path)[0] or "application/octet-stream"
                with open(full_path, "rb") as f:
                    data = f.read()
                static_cache[full_path] = (mtime, data, ctype)
            self._send_bytes(data, ctype)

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
                    msg = "Đã cập nhật cài đặt."
                    with studio.lock:
                        if "autoCropOnOpen" in payload:
                            studio.auto_crop_on_open = bool(payload["autoCropOnOpen"])
                        if "cropTolerance" in payload:
                            studio.crop_tolerance = int(np.clip(int(payload["cropTolerance"]), 8, 60))
                        if "saveQuality" in payload:
                            studio.save_quality = int(np.clip(int(payload["saveQuality"]), 50, 100))
                    if "inspectorVisibleOnOpen" in payload:
                        vis = bool(payload["inspectorVisibleOnOpen"])
                        studio.set_inspector_visible_on_open(vis)
                        msg = (
                            "Mỗi khi mở ứng dụng sẽ hiện thanh công cụ bên phải."
                            if vis
                            else "Mỗi khi mở ứng dụng sẽ ẩn thanh công cụ bên phải."
                        )
                    if "folderSidebarWidth" in payload:
                        try:
                            studio.set_folder_sidebar_width(int(payload["folderSidebarWidth"]))
                        except (TypeError, ValueError):
                            pass
                    if "defaultFolder" in payload:
                        df = payload.get("defaultFolder")
                        dl = str(payload.get("defaultFolderLabel") or "")
                        if df:
                            abs_df = os.path.abspath(os.path.expanduser(str(df)))
                            if not os.path.isdir(abs_df):
                                self._send_json({"error": f"Thư mục không tồn tại: {abs_df}"}, status=400)
                                return
                            lbl = dl or os.path.basename(abs_df) or abs_df
                            studio.set_default_folder(abs_df, lbl)
                            msg = f"Đã đặt '{lbl}' làm thư mục mặc định và thêm vào mục Yêu thích."
                        else:
                            studio.set_default_folder(None, "")
                            msg = "Đã hủy thư mục mặc định (dùng mặc định hệ thống)."
                        self._send_json({
                            **studio.serialize(msg),
                            "favorites": studio.get_favorites_list(),
                        })
                        return
                    self._send_json(studio.serialize(msg))
                    return

                if path == "/api/fs/pick-default-folder":
                    chosen = native_choose_folder_dialog("Chọn thư mục mặc định mỗi khi mở PicCrop")
                    if not chosen:
                        self._send_json({**studio.serialize(), "cancelled": True})
                        return
                    abs_chosen = os.path.abspath(chosen)
                    label = os.path.basename(abs_chosen) or abs_chosen
                    studio.set_default_folder(abs_chosen, label)
                    count, _ = studio.browse_folder(abs_chosen)
                    self._send_json({
                        **studio.serialize(f"Đã đặt '{label}' làm thư mục mặc định và thêm vào mục Yêu thích ({count} ảnh)."),
                        "cancelled": False,
                        "folderImageCount": count,
                        "favorites": studio.get_favorites_list(),
                    })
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
                    undo_steps: List[Dict[str, Any]] = []
                    affected_dirs: List[str] = []

                    for d in targets:
                        fpath = d.file_path
                        if fpath and os.path.isfile(fpath):
                            abs_fp = os.path.abspath(fpath)
                            bak_path = ""
                            try:
                                try:
                                    bak_path = studio.copy_undo_backup(abs_fp)
                                except OSError:
                                    bak_path = ""
                                trashed_path = move_to_trash(abs_fp)
                                if trashed_path:
                                    _record_trash_origin(trashed_path, abs_fp)
                                deleted_disk += 1
                                deleted_ids.add(d.doc_id)
                                undo_steps.append({
                                    "kind": "delete_file",
                                    "src": abs_fp,
                                    "backup": bak_path,
                                    "trashedPath": trashed_path or "",
                                })
                                affected_dirs.append(os.path.dirname(abs_fp))
                            except OSError as exc:
                                if bak_path and os.path.isfile(bak_path):
                                    try:
                                        os.remove(bak_path)
                                    except OSError:
                                        pass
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

                    if undo_steps:
                        del_label = (
                            f"Xóa '{os.path.basename(undo_steps[0]['src'])}'"
                            if len(undo_steps) == 1
                            else f"Xóa {len(undo_steps)} file"
                        )
                        studio.record_fs_batch(del_label, undo_steps, affected_dirs)

                    gc.collect()
                    if deleted_disk > 0:
                        msg = (
                            f"Đã chuyển {deleted_disk} file vào Thùng rác."
                            if deleted_disk > 1
                            else "Đã chuyển file vào Thùng rác."
                        )
                    elif no_disk_path > 0:
                        msg = f"Đã gỡ {no_disk_path} ảnh khỏi danh sách (ảnh không có file gốc trên ổ đĩa)."
                    else:
                        msg = ""
                    if errors:
                        msg = (msg + " " if msg else "") + f"Lỗi chuyển vào Thùng rác ({len(errors)} file): {errors[0]}"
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
                    name_err = _validate_entry_name(raw_name, kind="file")
                    if name_err:
                        self._send_json({"error": name_err}, status=400)
                        return

                    with studio.lock:
                        doc = studio.get_doc_by_id(doc_id) if doc_id else studio.current_doc()
                        if doc is None:
                            self._send_json({"error": "Không tìm thấy ảnh cần đổi tên."}, status=404)
                            return

                        old_ext = os.path.splitext(doc.display_name)[1] or ".png"
                        _, new_ext = os.path.splitext(raw_name)
                        final_name = raw_name if new_ext else f"{raw_name}{old_ext}"

                        if final_name == doc.display_name:
                            self._send_json(studio.serialize("Tên file không thay đổi."))
                            return

                        if doc.file_path and os.path.isfile(doc.file_path):
                            parent_dir = os.path.dirname(doc.file_path)
                            new_full_path = os.path.join(parent_dir, final_name)
                            same_ci = os.path.normcase(os.path.abspath(new_full_path)) == os.path.normcase(
                                os.path.abspath(doc.file_path)
                            )
                            if os.path.exists(new_full_path) and not same_ci:
                                self._send_json({"error": f"Đã tồn tại file '{final_name}' trong cùng thư mục."}, status=409)
                                return
                            old_full_path = doc.file_path
                            os.rename(old_full_path, new_full_path)
                            doc.file_path = new_full_path
                            doc._store.update_external_path(old_full_path, new_full_path)

                        doc.display_name = final_name
                    self._send_json(studio.serialize(f"Đã đổi tên thành '{final_name}'."))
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
                    studio.mark_image_edit_action()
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

                    if op == "undo":
                        studio.mark_image_edit_action(is_undo=True)
                    elif op == "redo":
                        studio.mark_image_edit_action(is_redo=True)
                    else:
                        studio.mark_image_edit_action()
                    self._send_json(studio.serialize(msg))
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

                    # Trường hợp 1 ảnh: Save đè file gốc / Save As chọn file mới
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

                    # Trường hợp nhiều ảnh đã chọn: lưu hàng loạt (Save ghi đè file gốc; Save As chọn thư mục đích)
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

                    # Batch Save: ghi đè file gốc của các ảnh đã chọn (nếu ảnh nào chưa có file_path mới hỏi thư mục)
                    need_folder = any(not d.file_path for d in targets)
                    fallback_folder = payload.get("outputDir")
                    if need_folder and not fallback_folder:
                        fallback_folder = native_choose_folder_dialog("Chọn thư mục lưu các ảnh chưa có file gốc")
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
                        chosen_folder = native_choose_folder_dialog("Chọn thư mục lưu các ảnh chưa có file gốc")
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
                            doc_map = {d.doc_id: d for d in studio.documents}
                            selected_docs = [doc_map[str(i)] for i in doc_ids if str(i) in doc_map]
                        else:
                            selected_docs = list(studio.documents)
                    total_imgs = len(selected_docs)
                    if not total_imgs:
                        self._send_json({"totalPages": 0, "pageIndex": 0, "imageCount": 0, "imageDataUrl": None})
                        return

                    total_pages = get_total_pages(total_imgs, cfg.images_per_page)
                    page_idx = max(0, min(page_idx, total_pages - 1))
                    start = page_idx * cfg.images_per_page
                    page_docs = selected_docs[start : start + cfg.images_per_page]
                    page_sigs = tuple((d.doc_id, d.version) for d in page_docs)
                    cfg_sig = (
                        cfg.images_per_page,
                        cfg.page_size,
                        cfg.orientation,
                        round(cfg.margin_mm, 2),
                        round(cfg.spacing_mm, 2),
                        cfg.fit_mode,
                        bool(cfg.auto_rotate_cell),
                        bool(cfg.draw_border),
                        bool(cfg.show_page_numbers),
                        page_idx,
                        total_pages,
                    )
                    cache_key = (page_sigs, cfg_sig)

                    raw: Optional[bytes] = None
                    with studio.lock:
                        cached_raw = studio._pdf_preview_cache.get(cache_key)
                        if cached_raw is not None:
                            studio._pdf_preview_cache.move_to_end(cache_key)
                            raw = cached_raw

                    if raw is None:
                        # Chỉ giải mã đúng số ảnh trên trang (dùng bản xem trước thu gọn & LRU cache 1100px để cực nhanh)
                        chunk: List[Image.Image] = []
                        for d in page_docs:
                            tkey = (d.doc_id, d.version)
                            with studio.lock:
                                cached_im = studio._pdf_thumb_cache.get(tkey)
                                if cached_im is not None:
                                    studio._pdf_thumb_cache.move_to_end(tkey)
                            if cached_im is None:
                                if not d.dirty and d.file_path and os.path.isfile(d.file_path):
                                    try:
                                        cached_im = load_image(d.file_path, max_dim=1100)
                                    except Exception:
                                        cached_im = None
                                if cached_im is None:
                                    im = d.current
                                    if max(im.size) > 1100:
                                        im = im.copy()
                                        im.thumbnail((1100, 1100), Image.Resampling.BILINEAR)
                                    cached_im = im
                                with studio.lock:
                                    studio._pdf_thumb_cache[tkey] = cached_im
                                    studio._pdf_thumb_cache.move_to_end(tkey)
                                    while len(studio._pdf_thumb_cache) > 48:
                                        studio._pdf_thumb_cache.popitem(last=False)
                            chunk.append(cached_im)

                        rendered = render_pdf_page(
                            chunk,
                            config=cfg,
                            page_index=page_idx,
                            total_pages=total_pages,
                            override_dpi=100,
                        )
                        del chunk
                        raw = _encode_image_bytes(rendered, fmt="JPEG", quality=84)
                        del rendered
                        with studio.lock:
                            studio._pdf_preview_cache[cache_key] = raw
                            studio._pdf_preview_cache.move_to_end(cache_key)
                            while len(studio._pdf_preview_cache) > 36:
                                studio._pdf_preview_cache.popitem(last=False)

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

                if path in ("/api/pdf/export", "/api/pdf/prepare-print"):
                    is_prepare_print = path == "/api/pdf/prepare-print"
                    cfg = _parse_pdf_config(payload)
                    doc_ids = payload.get("docIds") or []
                    with studio.lock:
                        if not studio.documents:
                            self._send_json({"error": "Chưa có ảnh nào để ghép ảnh / in"}, status=400)
                            return
                        if doc_ids:
                            id_set = {str(i) for i in doc_ids}
                            selected_docs = [d for d in studio.documents if d.doc_id in id_set]
                        else:
                            selected_docs = list(studio.documents)
                        if not selected_docs:
                            self._send_json({"error": "Không có ảnh hợp lệ để ghép ảnh / in"}, status=400)
                            return
                        first_path = selected_docs[0].file_path

                    if is_prepare_print:
                        token = uuid.uuid4().hex[:12]
                        out_path = os.path.join(tempfile.gettempdir(), f"piccrop_print_{token}.pdf")
                    else:
                        initial_dir = os.path.dirname(first_path) if first_path else os.path.expanduser("~")
                        default_name = f"TaiLieu_{cfg.images_per_page}anh_trang.pdf"
                        out_path = payload.get("outputPath") or native_save_file_dialog(
                            title="Lưu dưới dạng PDF",
                            default_name=default_name,
                            initial_dir=initial_dir,
                            filetypes=[("File PDF (*.pdf)", "*.pdf")],
                        )
                        if not out_path:
                            self._send_json(studio.serialize())
                            return

                    # Tính đúng kích thước pixel của từng ô trên trang để giải mã vừa đủ nét, giảm mạnh đỉnh RAM
                    pw, ph = get_page_size_px(cfg.page_size, cfg.orientation, cfg.dpi)
                    cols, rows = get_grid_dimensions(cfg.images_per_page, cfg.orientation)
                    max_cell_px = max(480, int(round(max(pw / cols, ph / rows) * 1.15)))
                    imgs = []
                    for d in selected_docs:
                        src_path = d.current_source_path()
                        if src_path and os.path.isfile(src_path):
                            im = load_image(src_path, max_dim=max_cell_px)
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

                    if is_prepare_print:
                        studio.cleanup_print_jobs()
                        with studio.lock:
                            studio._print_jobs[token] = {
                                "pdfPath": saved,
                                "cfg": cfg,
                                "docIds": [d.doc_id for d in selected_docs],
                                "pageCount": pages,
                                "imageCount": n_imgs,
                            }
                        self._send_json(
                            {
                                "printToken": token,
                                "pdfPath": saved,
                                "printViewUrl": f"/print-view/{token}",
                                "pageCount": pages,
                                "imageCount": n_imgs,
                                "pageSize": cfg.page_size,
                                "orientation": cfg.orientation,
                            }
                        )
                        return

                    self._send_json(
                        {
                            **studio.serialize(f"Đã lưu file PDF ({n_imgs} ảnh • {pages} trang): {saved}"),
                            "exportedPath": saved,
                            "pageCount": pages,
                            "imageCount": n_imgs,
                        }
                    )
                    return

                if path == "/api/fs/browse":
                    raw_dir = str(payload.get("path", "")).strip()
                    if not raw_dir:
                        self._send_json({"error": "Đường dẫn thư mục trống."}, status=400)
                        return
                    count, errs = studio.browse_folder(raw_dir)
                    msg = ""
                    if errs:
                        msg = errs[0] if _is_trash_path(raw_dir) and count == 0 else f"Đã tải {count} ảnh ({len(errs)} file không đọc được)."
                    self._send_json({**studio.serialize(msg), "folderImageCount": count})
                    return

                if path == "/api/fs/trash/restore":
                    ids_set = {str(i) for i in (payload.get("ids") or [])}
                    raw_dest = str(payload.get("destDir") or "").strip()
                    choose_dest = bool(payload.get("chooseDest", False))
                    with studio.lock:
                        if ids_set:
                            targets = [d for d in studio.documents if d.doc_id in ids_set and d.source == "trash"]
                        else:
                            cur = studio.current_doc()
                            targets = [cur] if (cur is not None and cur.source == "trash") else []
                        meta_snapshot = dict(studio._trash_meta_by_doc_id)

                    if not targets:
                        self._send_json({"error": "Chưa chọn ảnh nào trong Thùng rác để khôi phục."}, status=400)
                        return

                    chosen_dir: Optional[str] = os.path.abspath(os.path.expanduser(raw_dest)) if raw_dest else None
                    if choose_dest or (not chosen_dir and any(not d.external_id for d in targets)):
                        picked = native_choose_folder_dialog("Chọn thư mục khôi phục ảnh từ Thùng rác")
                        if not picked:
                            self._send_json({**studio.serialize(), "cancelled": True, "restoredCount": 0})
                            return
                        chosen_dir = os.path.abspath(picked)

                    if chosen_dir and not os.path.isdir(chosen_dir):
                        os.makedirs(chosen_dir, exist_ok=True)

                    restored_paths: List[str] = []
                    errors: List[str] = []
                    for d in targets:
                        src_trash = d.file_path or ""
                        if not src_trash:
                            continue
                        if chosen_dir:
                            dst_dir = chosen_dir
                            base_name = d.display_name or os.path.basename(src_trash)
                        else:
                            orig_full = str(d.external_id or "")
                            dst_dir = os.path.dirname(orig_full) or os.path.expanduser("~/Pictures")
                            base_name = os.path.basename(orig_full) or d.display_name or os.path.basename(src_trash)
                        os.makedirs(dst_dir, exist_ok=True)
                        dst_path = _unique_dest_path(dst_dir, base_name)
                        try:
                            moved = False
                            if sys.platform == "darwin":
                                moved = _mac_restore_from_trash(src_trash, dst_path)
                            if not moved:
                                shutil.move(src_trash, dst_path)
                            meta_f = meta_snapshot.get(d.doc_id)
                            if meta_f and os.path.isfile(meta_f):
                                try:
                                    os.remove(meta_f)
                                except OSError:
                                    pass
                            _forget_trash_origin(src_trash)
                            restored_paths.append(os.path.abspath(dst_path))
                        except OSError as exc:
                            errors.append(f"{d.display_name}: {exc}")

                    studio.browse_folder(TRASH_VIRTUAL_PATH)
                    if restored_paths:
                        if len(restored_paths) == 1:
                            folder_lbl = os.path.basename(os.path.dirname(restored_paths[0])) or os.path.dirname(restored_paths[0])
                            msg = f"Đã khôi phục '{os.path.basename(restored_paths[0])}' về '{folder_lbl}'."
                        else:
                            msg = f"Đã khôi phục {len(restored_paths)} ảnh từ Thùng rác."
                    elif errors:
                        msg = f"Không thể khôi phục: {errors[0]}"
                    else:
                        msg = "Không có ảnh nào được khôi phục."
                    self._send_json({
                        **studio.serialize(msg),
                        "restoredCount": len(restored_paths),
                        "restoredPaths": restored_paths,
                        "errors": errors,
                        "cancelled": False,
                    })
                    return

                if path == "/api/fs/trash/purge":
                    ids_set = {str(i) for i in (payload.get("ids") or [])}
                    empty_all = bool(payload.get("emptyAll", False))
                    with studio.lock:
                        if empty_all:
                            targets = [d for d in studio.documents if d.source == "trash"]
                        elif ids_set:
                            targets = [d for d in studio.documents if d.doc_id in ids_set and d.source == "trash"]
                        else:
                            cur = studio.current_doc()
                            targets = [cur] if (cur is not None and cur.source == "trash") else []
                        meta_snapshot = dict(studio._trash_meta_by_doc_id)

                    if not targets:
                        self._send_json({"error": "Thùng rác không có ảnh nào để xóa vĩnh viễn."}, status=400)
                        return

                    purged = 0
                    errors: List[str] = []
                    for d in targets:
                        src_trash = d.file_path or ""
                        if not src_trash:
                            continue
                        try:
                            removed = False
                            if sys.platform == "darwin":
                                removed = _mac_remove_from_trash(src_trash)
                            if not removed and os.path.exists(src_trash):
                                os.remove(src_trash)
                            meta_f = meta_snapshot.get(d.doc_id)
                            if meta_f and os.path.isfile(meta_f):
                                try:
                                    os.remove(meta_f)
                                except OSError:
                                    pass
                            _forget_trash_origin(src_trash)
                            purged += 1
                        except OSError as exc:
                            errors.append(f"{d.display_name}: {exc}")

                    studio.browse_folder(TRASH_VIRTUAL_PATH)
                    msg = (
                        f"Đã xóa vĩnh viễn {purged} ảnh khỏi Thùng rác."
                        if purged > 0
                        else (f"Lỗi xóa vĩnh viễn: {errors[0]}" if errors else "Không có ảnh nào bị xóa.")
                    )
                    self._send_json({
                        **studio.serialize(msg),
                        "purgedCount": purged,
                        "errors": errors,
                    })
                    return

                if path == "/api/fs/favorites/add":
                    raw_path = str(payload.get("path") or "").strip()
                    raw_name = str(payload.get("name") or "").strip()
                    if not raw_path:
                        self._send_json({"error": "Đường dẫn thư mục không hợp lệ."}, status=400)
                        return
                    ok, msg = studio.add_favorite_folder(raw_path, raw_name)
                    if not ok:
                        self._send_json({"error": msg}, status=400)
                        return
                    self._send_json({"ok": True, "favorites": studio.get_favorites_list(), "message": msg})
                    return

                if path == "/api/fs/favorites/remove":
                    raw_path = str(payload.get("path") or "").strip()
                    if not raw_path:
                        self._send_json({"error": "Đường dẫn thư mục trống."}, status=400)
                        return
                    _, msg = studio.remove_favorite_folder(raw_path)
                    self._send_json({"ok": True, "favorites": studio.get_favorites_list(), "message": msg})
                    return

                if path == "/api/fs/favorites/reorder":
                    raw_paths = payload.get("paths") or []
                    if not isinstance(raw_paths, list):
                        self._send_json({"error": "Danh sách thứ tự không hợp lệ."}, status=400)
                        return
                    favs = studio.reorder_favorites([str(x) for x in raw_paths if x])
                    self._send_json({"ok": True, "favorites": favs})
                    return

                if path == "/api/fs/inspect-paths":
                    raw_paths = payload.get("paths") or []
                    out_items: List[Dict[str, Any]] = []
                    seen_k: set[str] = set()
                    for raw_p in raw_paths:
                        if not raw_p:
                            continue
                        abs_p = os.path.abspath(os.path.expanduser(str(raw_p)))
                        if not os.path.exists(abs_p):
                            continue
                        k = _norm_folder_key(abs_p)
                        if k in seen_k:
                            continue
                        seen_k.add(k)
                        is_dir = os.path.isdir(abs_p)
                        name = os.path.basename(abs_p) or abs_p
                        ext = "" if is_dir else os.path.splitext(name)[1].lower()
                        is_img = (not is_dir) and (ext in SUPPORTED_IMAGE_EXTENSIONS)
                        fsize: Optional[int] = None
                        if not is_dir:
                            try:
                                fsize = int(os.path.getsize(abs_p))
                            except OSError:
                                pass
                        out_items.append({
                            "path": abs_p,
                            "name": name,
                            "isDir": is_dir,
                            "isImage": is_img,
                            "ext": ext.lstrip(".").upper(),
                            "fileSize": fsize,
                        })
                    self._send_json({"items": out_items})
                    return

                if path == "/api/fs/folder-color":
                    raw_path = str(payload.get("path") or "").strip()
                    raw_color = str(payload.get("color") or "").strip().lower()
                    ok, msg = studio.set_folder_color(raw_path, raw_color)
                    if not ok:
                        self._send_json({"error": msg}, status=400)
                        return
                    with studio.lock:
                        colors_copy = dict(studio.folder_colors)
                    self._send_json({"ok": True, "folderColors": colors_copy, "message": msg})
                    return

                if path == "/api/fs/favorites/pick":
                    chosen = native_choose_folder_dialog("Chọn thư mục thêm vào mục Yêu thích")
                    if not chosen:
                        self._send_json({"ok": True, "cancelled": True})
                        return
                    ok, msg = studio.add_favorite_folder(chosen)
                    if not ok:
                        self._send_json({"error": msg}, status=400)
                        return
                    self._send_json({
                        "ok": True,
                        "cancelled": False,
                        "addedPath": os.path.abspath(chosen),
                        "favorites": studio.get_favorites_list(),
                        "message": msg,
                    })
                    return

                if path == "/api/fs/connect-network":
                    raw_addr = str(payload.get("address") or "").strip()
                    if not raw_addr:
                        self._send_json({"error": "Vui lòng nhập địa chỉ ổ đĩa mạng."}, status=400)
                        return
                    # Nếu là đường dẫn đã gắn sẵn (/Volumes/..., \\server\share, Z:\...) -> mở duyệt luôn
                    if os.path.isdir(raw_addr):
                        count, _ = studio.browse_folder(raw_addr)
                        self._send_json({
                            **studio.serialize(f"Đã mở ổ đĩa mạng ({count} ảnh)."),
                            "opened": True,
                            "folderImageCount": count,
                        })
                        return
                    # Trên macOS: hỗ trợ mở smb://, afp://, nfs://, cifs://, webdav:// qua Finder mount chuẩn hệ thống
                    if sys.platform == "darwin" and any(
                        raw_addr.lower().startswith(p) for p in ("smb://", "afp://", "nfs://", "cifs://", "http://", "https://")
                    ):
                        try:
                            subprocess.Popen(["open", raw_addr])
                        except Exception as exc:
                            self._send_json({"error": f"Không thể gọi kết nối máy chủ: {exc}"}, status=500)
                            return
                        self._send_json({
                            "ok": True,
                            "opened": False,
                            "message": "Đã mở hộp thoại kết nối của macOS. Sau khi gắn ổ đĩa xong, bấm nút ↻ ở cột trái để hiển thị.",
                        })
                        return
                    self._send_json(
                        {"error": f"Không truy cập được đường dẫn mạng: {raw_addr}. Hãy kiểm tra kết nối hoặc gắn ổ đĩa trước."},
                        status=400,
                    )
                    return

                if path == "/api/fs/paste":
                    mode = str(payload.get("mode") or "copy").lower()
                    if mode not in ("copy", "cut"):
                        self._send_json({"error": "Chế độ dán không hợp lệ (chỉ hỗ trợ copy hoặc cut)."}, status=400)
                        return
                    conflict_policy = str(payload.get("conflictPolicy") or "keep_both").lower()
                    if conflict_policy not in ("ask", "keep_both", "overwrite", "merge", "skip"):
                        self._send_json({"error": "Tùy chọn xử lý trùng lặp không hợp lệ."}, status=400)
                        return
                    raw_dest = str(payload.get("destDir") or studio.current_folder or "").strip()
                    if not raw_dest or _is_trash_path(raw_dest):
                        self._send_json({"error": "Hãy chọn một thư mục trên máy tính để dán ảnh."}, status=400)
                        return
                    abs_dest = os.path.abspath(os.path.expanduser(raw_dest))
                    if not os.path.isdir(abs_dest):
                        self._send_json({"error": f"Thư mục đích không tồn tại: {abs_dest}"}, status=400)
                        return

                    raw_sources = payload.get("sourcePaths") or []
                    dest_real = os.path.normcase(os.path.realpath(abs_dest))

                    # Bước 1: Nếu conflictPolicy == "ask", kiểm tra trước các file/thư mục trùng tên tại đích mà chưa sửa đĩa
                    if conflict_policy == "ask":
                        conflicts: List[Dict[str, Any]] = []
                        for raw_src in raw_sources:
                            if not raw_src:
                                continue
                            abs_src = os.path.abspath(os.path.expanduser(str(raw_src)))
                            if not os.path.exists(abs_src):
                                continue
                            src_dir = os.path.dirname(abs_src)
                            is_dir = os.path.isdir(abs_src)
                            if is_dir:
                                src_real = os.path.normcase(os.path.realpath(abs_src))
                                try:
                                    if os.path.commonpath([src_real, dest_real]) == src_real:
                                        continue
                                except ValueError:
                                    pass
                            if mode == "cut" and os.path.normcase(src_dir) == os.path.normcase(abs_dest):
                                continue
                            base_name = os.path.basename(abs_src)
                            cand = os.path.join(abs_dest, base_name)
                            if os.path.exists(cand):
                                conflicts.append({
                                    "name": base_name,
                                    "sourcePath": abs_src,
                                    "destPath": os.path.abspath(cand),
                                    "isDir": is_dir,
                                    "destIsDir": os.path.isdir(cand),
                                    "sameFile": os.path.normcase(os.path.realpath(abs_src)) == os.path.normcase(os.path.realpath(cand)),
                                })
                        if conflicts:
                            self._send_json({
                                "needsConflictResolution": True,
                                "conflicts": conflicts,
                                "hasFolderConflict": any(c["isDir"] and c["destIsDir"] for c in conflicts),
                                "hasFileConflict": any((not c["isDir"]) or (not c["destIsDir"]) for c in conflicts),
                                "destName": os.path.basename(abs_dest) or abs_dest,
                                "totalSources": len([x for x in raw_sources if x]),
                            })
                            return

                    pasted_paths: List[str] = []
                    pasted_folders = 0
                    pasted_files = 0
                    merged_folders = 0
                    skipped = 0
                    errors: List[str] = []
                    affected_src_dirs: set[str] = set()
                    undo_steps: List[Dict[str, Any]] = []
                    affected_dirs_raw: List[str] = [abs_dest]

                    for raw_src in raw_sources:
                        if not raw_src:
                            continue
                        abs_src = os.path.abspath(os.path.expanduser(str(raw_src)))
                        if os.path.isdir(abs_src):
                            src_dir = os.path.dirname(abs_src)
                            src_real = os.path.normcase(os.path.realpath(abs_src))
                            try:
                                if os.path.commonpath([src_real, dest_real]) == src_real:
                                    errors.append(
                                        f"{os.path.basename(abs_src)}: Không thể dán thư mục vào chính nó hoặc thư mục con của nó"
                                    )
                                    continue
                            except ValueError:
                                pass
                            if mode == "cut" and os.path.normcase(src_dir) == os.path.normcase(abs_dest):
                                skipped += 1
                                continue
                            base_name = os.path.basename(abs_src)
                            cand = os.path.join(abs_dest, base_name)
                            exists_at_dest = os.path.exists(cand)
                            same_entity = exists_at_dest and (
                                src_real == os.path.normcase(os.path.realpath(cand))
                            )
                            try:
                                if exists_at_dest and conflict_policy == "skip":
                                    skipped += 1
                                    continue
                                if exists_at_dest and conflict_policy == "merge" and os.path.isdir(cand):
                                    if same_entity:
                                        skipped += 1
                                        continue
                                    _merge_directory(abs_src, cand, mode, log_steps=undo_steps)
                                    if mode == "cut":
                                        studio.update_folder_path_references(abs_src, os.path.abspath(cand))
                                        undo_steps.append({"kind": "remap_ref", "src": abs_src, "dst": os.path.abspath(cand)})
                                        affected_src_dirs.add(os.path.normcase(src_dir))
                                        affected_dirs_raw.append(src_dir)
                                    affected_dirs_raw.append(os.path.abspath(cand))
                                    pasted_paths.append(os.path.abspath(cand))
                                    pasted_folders += 1
                                    merged_folders += 1
                                    continue
                                backup_path = ""
                                if exists_at_dest and conflict_policy == "overwrite":
                                    if same_entity:
                                        skipped += 1
                                        continue
                                    backup_path = studio.stash_overwrite_backup(cand)
                                    target_dir = cand
                                else:
                                    target_dir = _unique_dest_dir_path(abs_dest, base_name) if exists_at_dest else cand
                                target_abs = os.path.abspath(target_dir)
                                if mode == "cut":
                                    shutil.move(abs_src, target_abs)
                                    studio.update_folder_path_references(abs_src, target_abs)
                                    affected_src_dirs.add(os.path.normcase(src_dir))
                                    affected_dirs_raw.append(src_dir)
                                    undo_steps.append({"kind": "move_dir", "src": abs_src, "dst": target_abs, "backup": backup_path})
                                else:
                                    shutil.copytree(abs_src, target_abs)
                                    undo_steps.append({"kind": "copy_dir", "src": abs_src, "dst": target_abs, "backup": backup_path})
                                pasted_paths.append(target_abs)
                                pasted_folders += 1
                            except OSError as exc:
                                errors.append(f"{base_name}: {exc}")
                            continue

                        if not os.path.isfile(abs_src):
                            errors.append(f"Không tìm thấy: {os.path.basename(abs_src)}")
                            continue
                        src_dir = os.path.dirname(abs_src)
                        if mode == "cut" and os.path.normcase(src_dir) == os.path.normcase(abs_dest):
                            skipped += 1
                            continue
                        base_name = os.path.basename(abs_src)
                        cand = os.path.join(abs_dest, base_name)
                        exists_at_dest = os.path.exists(cand)
                        same_entity = exists_at_dest and (
                            os.path.normcase(os.path.realpath(abs_src)) == os.path.normcase(os.path.realpath(cand))
                        )
                        try:
                            if exists_at_dest and conflict_policy == "skip":
                                skipped += 1
                                continue
                            backup_path = ""
                            if exists_at_dest and conflict_policy == "overwrite":
                                if same_entity:
                                    skipped += 1
                                    continue
                                backup_path = studio.stash_overwrite_backup(cand)
                                dst = cand
                            else:
                                dst = _unique_dest_path(abs_dest, base_name) if exists_at_dest else cand
                            dst_abs = os.path.abspath(dst)
                            if mode == "cut":
                                shutil.move(abs_src, dst_abs)
                                affected_src_dirs.add(os.path.normcase(src_dir))
                                affected_dirs_raw.append(src_dir)
                                undo_steps.append({"kind": "move_file", "src": abs_src, "dst": dst_abs, "backup": backup_path})
                            else:
                                shutil.copy2(abs_src, dst_abs)
                                undo_steps.append({"kind": "copy_file", "src": abs_src, "dst": dst_abs, "backup": backup_path})
                            pasted_paths.append(dst_abs)
                            pasted_files += 1
                        except OSError as exc:
                            errors.append(f"{base_name}: {exc}")

                    dest_name = os.path.basename(abs_dest) or abs_dest
                    verb = "di chuyển" if mode == "cut" else "sao chép"
                    if undo_steps:
                        if merged_folders > 0 and pasted_folders == merged_folders and pasted_files == 0:
                            batch_label = f"Trộn {merged_folders} thư mục vào '{dest_name}'"
                        elif pasted_folders > 0 and pasted_files == 0:
                            batch_label = f"{verb.capitalize()} {len(pasted_paths)} thư mục vào '{dest_name}'"
                        elif pasted_files > 0 and pasted_folders == 0:
                            batch_label = f"{verb.capitalize()} {len(pasted_paths)} ảnh vào '{dest_name}'"
                        else:
                            batch_label = f"{verb.capitalize()} {len(pasted_paths)} mục vào '{dest_name}'"
                        studio.record_fs_batch(batch_label, undo_steps, affected_dirs_raw)

                    # Làm mới danh sách ảnh nếu thư mục đang duyệt bị thay đổi
                    cur_norm = (
                        os.path.normcase(os.path.abspath(studio.current_folder))
                        if studio.current_folder
                        else ""
                    )
                    if cur_norm and (cur_norm == os.path.normcase(abs_dest) or cur_norm in affected_src_dirs):
                        studio.browse_folder(studio.current_folder)

                    if pasted_paths:
                        if merged_folders > 0 and pasted_folders == merged_folders and pasted_files == 0:
                            msg = f"Đã trộn {merged_folders} thư mục vào '{dest_name}'."
                        elif pasted_folders > 0 and pasted_files == 0:
                            noun = "thư mục"
                            msg = f"Đã {verb} {len(pasted_paths)} {noun} vào '{dest_name}'."
                        elif pasted_files > 0 and pasted_folders == 0:
                            noun = "ảnh"
                            msg = f"Đã {verb} {len(pasted_paths)} {noun} vào '{dest_name}'."
                        else:
                            msg = f"Đã {verb} {len(pasted_paths)} mục vào '{dest_name}'."
                    elif skipped > 0:
                        if conflict_policy == "skip":
                            msg = "Đã bỏ qua các mục trùng lặp."
                        elif conflict_policy == "overwrite":
                            msg = "Đã giữ nguyên mục gốc (nguồn và đích là cùng 1 vị trí)."
                        else:
                            msg = "Mục đã nằm sẵn trong thư mục này."
                    elif errors:
                        msg = errors[0]
                    else:
                        msg = "Không có mục nào được dán."
                    if errors and pasted_paths:
                        msg += f" ({len(errors)} lỗi)"
                    with studio.lock:
                        colors_copy = dict(studio.folder_colors)
                    self._send_json({
                        **studio.serialize(msg),
                        "pastedPaths": pasted_paths,
                        "pastedCount": len(pasted_paths),
                        "pastedFolders": pasted_folders,
                        "pastedFiles": pasted_files,
                        "mergedFolders": merged_folders,
                        "skippedCount": skipped,
                        "errors": errors,
                        "favorites": studio.get_favorites_list(),
                        "folderColors": colors_copy,
                    })
                    return

                if path in ("/api/fs/undo", "/api/fs/redo"):
                    is_undo = path == "/api/fs/undo"
                    ok, msg, errs = studio.undo_fs_batch() if is_undo else studio.redo_fs_batch()
                    with studio.lock:
                        colors_copy = dict(studio.folder_colors)
                    self._send_json({
                        **studio.serialize(msg),
                        "ok": ok,
                        "errors": errs,
                        "favorites": studio.get_favorites_list(),
                        "folderColors": colors_copy,
                    })
                    return

                if path == "/api/prepare-share-files":
                    raw_ids = payload.get("targetIds") or []
                    with studio.lock:
                        if raw_ids:
                            id_set = {str(x) for x in raw_ids}
                            docs = [d for d in studio.documents if d.doc_id in id_set]
                        else:
                            cur = studio.current_doc()
                            docs = [cur] if cur is not None else []
                    if not docs:
                        self._send_json({"error": "Chưa chọn ảnh nào để chia sẻ."}, status=400)
                        return

                    out_paths: List[str] = []
                    out_names: List[str] = []
                    temp_dir: Optional[str] = None
                    used_names: set[str] = set()

                    for idx, d in enumerate(docs):
                        if not d.dirty and d.file_path and os.path.isfile(d.file_path):
                            out_paths.append(os.path.abspath(d.file_path))
                            out_names.append(d.display_name)
                            continue
                        if temp_dir is None:
                            temp_dir = tempfile.mkdtemp(prefix="piccrop_share_")
                            with studio.lock:
                                studio._share_temp_dirs.append(temp_dir)
                        img = d.current_image()
                        base_name = d.display_name or f"PicCrop_{idx + 1}.jpg"
                        stem, ext = os.path.splitext(base_name)
                        if img.mode == "RGBA":
                            ext = ".png"
                        elif ext.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"):
                            ext = ".jpg"
                        cand_name = f"{stem}{ext}"
                        n = 2
                        while cand_name.lower() in used_names:
                            cand_name = f"{stem}_{n}{ext}"
                            n += 1
                        used_names.add(cand_name.lower())
                        saved = save_image(img, os.path.join(temp_dir, cand_name), quality=100)
                        out_paths.append(os.path.abspath(saved))
                        out_names.append(cand_name)

                    self._send_json({"paths": out_paths, "names": out_names, "count": len(out_paths)})
                    return

                if path == "/api/share-files":
                    action = str(payload.get("action") or "copy_clipboard").lower()
                    paths = [str(p) for p in (payload.get("paths") or []) if p and os.path.isfile(str(p))]
                    if not paths:
                        self._send_json({"error": "Không tìm thấy file ảnh hợp lệ để chia sẻ."}, status=400)
                        return
                    if action == "reveal":
                        try:
                            if sys.platform == "darwin":
                                subprocess.Popen(["open", "-R", paths[0]])
                            elif sys.platform == "win32":
                                norm = os.path.normpath(os.path.abspath(paths[0])).replace('"', "")
                                subprocess.Popen(f'explorer.exe /select,"{norm}"')
                            else:
                                subprocess.Popen(["xdg-open", os.path.dirname(paths[0])])
                            self._send_json({"ok": True, "message": "Đã mở thư mục chứa file ảnh."})
                        except Exception as exc:
                            self._send_json({"error": f"Không mở được thư mục: {exc}"}, status=500)
                        return

                    if action == "open_with":
                        try:
                            if sys.platform == "win32":
                                norm = os.path.normpath(os.path.abspath(paths[0]))
                                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                                subprocess.Popen(
                                    ["rundll32.exe", "shell32.dll,OpenAs_RunDLL", norm],
                                    creationflags=creationflags,
                                )
                            elif sys.platform == "darwin":
                                subprocess.Popen(["open", "-R", paths[0]])
                            else:
                                subprocess.Popen(["xdg-open", paths[0]])
                            self._send_json({"ok": True, "message": "Đã mở hộp thoại chọn ứng dụng."})
                        except Exception as exc:
                            self._send_json({"error": f"Không mở được danh sách ứng dụng: {exc}"}, status=500)
                        return

                    if action == "copy_clipboard":
                        try:
                            if sys.platform == "win32":
                                _win32_copy_files_to_clipboard(paths)
                            elif sys.platform == "darwin":
                                # Fallback khi chạy trình duyệt ngoài host Swift: sao chép danh sách file vào clipboard Finder
                                items_as = ", ".join(
                                    f'(POSIX file "{p.replace(chr(92), chr(92)*2).replace(chr(34), chr(92)+chr(34))}")'
                                    for p in paths
                                )
                                subprocess.run(
                                    ["osascript", "-e", f"set the clipboard to {{{items_as}}}"],
                                    check=True,
                                    timeout=10,
                                )
                            self._send_json({
                                "ok": True,
                                "message": f"Đã sao chép {len(paths)} file ảnh — bấm Ctrl+V / ⌘V vào Zalo, Mail, Telegram… để gửi ngay.",
                            })
                        except Exception as exc:
                            self._send_json({"error": f"Không thể sao chép file ảnh: {exc}"}, status=500)
                        return

                    self._send_json({"error": "Hành động chia sẻ không được hỗ trợ."}, status=400)
                    return

                if path == "/api/fs/permissions/open-settings":
                    pane = str(payload.get("pane") or "files_and_folders").strip().lower()
                    ok, msg = _open_os_privacy_settings(pane)
                    self._send_json({"ok": ok, "message": msg})
                    return

                if path == "/api/fs/permissions/grant":
                    chosen = native_choose_folder_dialog("Chọn ổ đĩa hoặc thư mục cần cấp quyền truy cập cho PicCrop")
                    if not chosen:
                        self._send_json({"ok": False, "cancelled": True, "permissions": _scan_fs_permissions(studio.current_folder)})
                        return
                    abs_chosen = os.path.abspath(chosen)
                    status, reason = _probe_dir_permission(abs_chosen)
                    browsed = False
                    if status == "granted" and bool(payload.get("openAfterGrant", False)):
                        try:
                            studio.browse_folder(abs_chosen)
                            browsed = True
                        except Exception:
                            pass
                    lbl = os.path.basename(abs_chosen) or abs_chosen
                    msg = (
                        f"Đã cấp quyền truy cập '{lbl}' thành công."
                        if status == "granted"
                        else f"'{lbl}' vẫn chưa có quyền truy cập ({reason}) — hãy bật PicCrop trong Cài đặt hệ thống."
                    )
                    self._send_json({
                        **(studio.serialize(msg) if browsed else {"message": msg}),
                        "ok": status == "granted",
                        "cancelled": False,
                        "grantedPath": abs_chosen,
                        "status": status,
                        "permissions": _scan_fs_permissions(studio.current_folder),
                    })
                    return

                if path == "/api/set-default-viewer":
                    if sys.platform == "win32":
                        try:
                            import winreg  # type: ignore

                            exe_path = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(sys.argv[0])
                            if exe_path.lower().endswith(".exe"):
                                cmd_val = f'"{exe_path}" "%1"'
                                icon_val = f"{exe_path},0"
                                exts = (".png", ".jpg", ".jpeg", ".jfif", ".heic", ".heif", ".avif", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".jp2")
                                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\Applications\PicCrop.exe") as k:
                                    winreg.SetValueEx(k, "FriendlyAppName", 0, winreg.REG_SZ, __app_name__)
                                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\Applications\PicCrop.exe\DefaultIcon") as k:
                                    winreg.SetValueEx(k, "", 0, winreg.REG_SZ, icon_val)
                                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\Applications\PicCrop.exe\shell\open\command") as k:
                                    winreg.SetValueEx(k, "", 0, winreg.REG_SZ, cmd_val)
                                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\Applications\PicCrop.exe\SupportedTypes") as k:
                                    for e in exts:
                                        winreg.SetValueEx(k, e, 0, winreg.REG_SZ, "")
                                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\PicCrop\Capabilities") as k:
                                    winreg.SetValueEx(k, "ApplicationName", 0, winreg.REG_SZ, __app_name__)
                                    winreg.SetValueEx(k, "ApplicationDescription", 0, winreg.REG_SZ, "Crop ảnh tự động, tối ưu tài liệu và ghép ảnh / Print offline")
                                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\PicCrop\Capabilities\FileAssociations") as k:
                                    for e in exts:
                                        winreg.SetValueEx(k, e, 0, winreg.REG_SZ, "PicCrop.Image")
                                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\RegisteredApplications") as k:
                                    winreg.SetValueEx(k, "PicCrop", 0, winreg.REG_SZ, r"Software\PicCrop\Capabilities")
                                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\PicCrop.Image\DefaultIcon") as k:
                                    winreg.SetValueEx(k, "", 0, winreg.REG_SZ, icon_val)
                                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\PicCrop.Image\shell\open\command") as k:
                                    winreg.SetValueEx(k, "", 0, winreg.REG_SZ, cmd_val)
                            os.startfile("ms-settings:defaultapps")  # type: ignore[attr-defined]
                            self._send_json(
                                studio.serialize("Đã mở Cài đặt Ứng dụng mặc định (Default Apps) — hãy chọn PicCrop cho các file ảnh.")
                            )
                        except Exception as exc:
                            self._send_json({"error": f"Không mở được Cài đặt ứng dụng mặc định: {exc}"}, status=500)
                        return
                    self._send_json(
                        studio.serialize("Trên macOS, hãy dùng menu PicCrop → Đặt làm trình xem ảnh mặc định…")
                    )
                    return

                if path == "/api/request-quit":
                    self._send_json({"ok": True})
                    cb = studio.on_request_quit
                    if callable(cb):
                        threading.Thread(target=cb, daemon=True).start()
                    elif shutdown_event is not None:
                        shutdown_event.set()
                    return

                self._send_json({"error": "Endpoint không tồn tại"}, status=404)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)

    server = _FastThreadingHTTPServer(("127.0.0.1", port), RequestHandler)
    return server, studio
