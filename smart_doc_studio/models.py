"""Mô hình dữ liệu tối ưu RAM: lưu ảnh lười (lazy/disk-backed) + bộ nhớ đệm LRU giới hạn."""

from __future__ import annotations

import atexit
import gc
import hashlib
import os
import shutil
import tempfile
import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from PIL import Image


MAX_HISTORY = 12
MAX_RAM_IMAGES = 2  # Chỉ giữ tối đa 2 ảnh độ phân giải đầy đủ trong RAM cùng lúc

# Mỗi bản ghi lịch sử chỉ lưu mã tham chiếu gọn (0 byte pixel trong RAM):
# (curr_ref, curr_size, active_doc_mode, pre_doc_ref, auto_tuned, pre_tune_ref)
HistoryEntry = Tuple[
    str,
    Tuple[int, int],
    Optional[str],
    Optional[str],
    bool,
    Optional[str],
]


class SessionImageStore:
    """Kho lưu trữ ảnh theo phiên làm việc: giữ tối đa MAX_RAM_IMAGES trong RAM, phần còn lại lưu nén lossless trên ổ tạm."""

    def __init__(self, max_ram_items: int = MAX_RAM_IMAGES) -> None:
        self._lock = threading.RLock()
        self._max_ram_items = max(1, max_ram_items)
        self._temp_dir: Optional[str] = None
        self._ram_lru: "OrderedDict[str, Image.Image]" = OrderedDict()
        self._disk_files: Dict[str, str] = {}
        self._ext_sources: Dict[str, str] = {}  # ref -> đường dẫn file gốc trên đĩa (chưa cần ghi bản sao)
        atexit.register(self.cleanup)

    def _ensure_dir(self) -> str:
        if self._temp_dir is None or not os.path.isdir(self._temp_dir):
            self._temp_dir = tempfile.mkdtemp(prefix="piccrop_mem_")
        return self._temp_dir

    def _cache_put(self, ref: str, img: Image.Image) -> None:
        self._ram_lru[ref] = img
        self._ram_lru.move_to_end(ref)
        while len(self._ram_lru) > self._max_ram_items:
            _, evicted = self._ram_lru.popitem(last=False)
            del evicted

    def register_external(self, file_path: str, img: Optional[Image.Image] = None) -> str:
        """Đăng ký ảnh đọc trực tiếp từ file gốc trên đĩa (0 MB RAM khi chưa chỉnh sửa)."""
        ref = f"ext_{uuid.uuid4().hex[:12]}"
        with self._lock:
            self._ext_sources[ref] = file_path
            if img is not None:
                self._cache_put(ref, img)
        return ref

    def put(self, img: Image.Image) -> str:
        """Lưu ảnh nén lossless nhanh vào thư mục tạm phiên và giữ trong LRU nóng (hỗ trợ RGBA trong suốt)."""
        stored = img.convert("RGBA") if img.mode == "RGBA" else img.convert("RGB")
        ref = f"buf_{uuid.uuid4().hex[:12]}"
        tdir = self._ensure_dir()
        fpath = os.path.join(tdir, f"{ref}.png")
        stored.save(fpath, format="PNG", compress_level=1)
        with self._lock:
            self._disk_files[ref] = fpath
            self._cache_put(ref, stored)
        return ref

    def materialize_external(self, ref: str) -> str:
        """Nếu ref đang trỏ tới file gốc trên đĩa sắp bị ghi đè, sao lưu vào kho tạm trước khi ghi đè."""
        with self._lock:
            if ref not in self._ext_sources:
                return ref
            img = self.get(ref)
        return self.put(img)

    def get(self, ref: str) -> Image.Image:
        """Trả về bản sao PIL.Image (RGB) từ LRU nóng hoặc đọc lại từ đĩa khi cần."""
        with self._lock:
            cached = self._ram_lru.get(ref)
            if cached is not None:
                self._ram_lru.move_to_end(ref)
                return cached.copy()
            disk_path = self._disk_files.get(ref)
            ext_path = self._ext_sources.get(ref)

        if disk_path and os.path.isfile(disk_path):
            with Image.open(disk_path) as im:
                rgb = im.convert("RGBA") if im.mode in ("RGBA", "LA") else im.convert("RGB")
        elif ext_path and os.path.isfile(ext_path):
            from .processor import load_image

            rgb = load_image(ext_path)
        else:
            raise FileNotFoundError(f"Không tìm thấy dữ liệu ảnh tạm: {ref}")

        with self._lock:
            self._cache_put(ref, rgb)
            return rgb.copy()

    def get_source_path(self, ref: str) -> Optional[str]:
        with self._lock:
            return self._disk_files.get(ref) or self._ext_sources.get(ref)

    def update_external_path(self, old_path: str, new_path: str) -> None:
        with self._lock:
            for ref, path in list(self._ext_sources.items()):
                if path == old_path:
                    self._ext_sources[ref] = new_path

    def release(self, ref: Optional[str]) -> None:
        if not ref:
            return
        with self._lock:
            self._ram_lru.pop(ref, None)
            self._ext_sources.pop(ref, None)
            fpath = self._disk_files.pop(ref, None)
        if fpath and os.path.isfile(fpath):
            try:
                os.remove(fpath)
            except OSError:
                pass

    def trim_ram(self) -> None:
        with self._lock:
            self._ram_lru.clear()
        gc.collect()

    def cleanup(self) -> None:
        with self._lock:
            self._ram_lru.clear()
            self._disk_files.clear()
            self._ext_sources.clear()
            tdir = self._temp_dir
            self._temp_dir = None
        if tdir and os.path.isdir(tdir):
            shutil.rmtree(tdir, ignore_errors=True)


def _image_digest(img: Image.Image) -> bytes:
    """Băm nhanh nội dung pixel (Blake2b C-speed) để nhận diện chính xác ảnh đã quay về đúng ảnh gốc."""
    h = hashlib.blake2b(digest_size=16)
    h.update(f"{img.mode}:{img.size[0]}x{img.size[1]}:".encode("ascii"))
    h.update(img.tobytes())
    return h.digest()


# Kho dùng chung cho phiên hiện tại
_DEFAULT_STORE = SessionImageStore()


def get_session_store() -> SessionImageStore:
    return _DEFAULT_STORE


@dataclass
class ImageDocument:
    """Đại diện cho một ảnh trong phiên làm việc — chỉ giữ metadata & tham chiếu gọn trong RAM."""

    file_path: Optional[str]
    display_name: str
    _orig_ref: str
    _curr_ref: str
    _orig_size: Tuple[int, int]
    _curr_size: Tuple[int, int]
    _store: SessionImageStore = field(default_factory=get_session_store, repr=False)
    doc_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    version: int = 1
    dirty: bool = False
    _saved_ref: str = field(default="", repr=False)
    _saved_size: Tuple[int, int] = field(default=(0, 0), repr=False)
    _orig_hash: Optional[bytes] = field(default=None, repr=False)
    _saved_hash: Optional[bytes] = field(default=None, repr=False)
    undo_stack: List[HistoryEntry] = field(default_factory=list)
    redo_stack: List[HistoryEntry] = field(default_factory=list)
    jpeg_quality: int = 100
    detected_quad: Optional[List[List[float]]] = None  # 4 góc chuẩn hóa [0..1] trên ảnh gốc
    auto_cropped: bool = False
    active_doc_mode: Optional[str] = None  # None | "magic_color" | "grayscale" | "bw"
    _pre_doc_ref: Optional[str] = None
    auto_tuned: bool = False
    _pre_tune_ref: Optional[str] = None
    source: str = "local"
    external_id: Optional[str] = None
    hydrated: bool = True
    file_size: Optional[int] = None
    modified_at: Optional[float] = None

    def __post_init__(self) -> None:
        if not self._saved_ref:
            self._saved_ref = self._orig_ref
        if self._saved_size == (0, 0):
            self._saved_size = self._orig_size

    @classmethod
    def from_file(
        cls,
        file_path: Optional[str],
        image: Image.Image,
        display_name: Optional[str] = None,
        store: Optional[SessionImageStore] = None,
        source: str = "local",
        external_id: Optional[str] = None,
        hydrated: bool = True,
        declared_size: Optional[Tuple[int, int]] = None,
    ) -> "ImageDocument":
        st = store or get_session_store()
        stored_img = image.convert("RGBA") if image.mode == "RGBA" else image.convert("RGB")
        size = declared_size if (declared_size and declared_size[0] > 0 and declared_size[1] > 0) else stored_img.size
        name = display_name or (os.path.basename(file_path) if file_path else "image.png")
        if file_path and os.path.isfile(file_path):
            # Không ghi bản sao đĩa & không giữ full bitmap trong RAM cho ảnh mới mở từ đĩa
            ref = st.register_external(file_path, img=None)
        else:
            ref = st.put(stored_img)
        fsize: Optional[int] = None
        mtime: Optional[float] = None
        if file_path:
            try:
                st_info = os.stat(file_path)
                fsize = int(st_info.st_size)
                mtime = float(st_info.st_mtime)
            except OSError:
                pass
        return cls(
            file_path=file_path,
            display_name=name,
            _orig_ref=ref,
            _curr_ref=ref,
            _orig_size=size,
            _curr_size=size,
            _store=st,
            dirty=False,
            source=source,
            external_id=external_id,
            hydrated=hydrated,
            file_size=fsize,
            modified_at=mtime,
        )

    @classmethod
    def from_disk_path_lazy(
        cls,
        file_path: str,
        display_name: Optional[str] = None,
        store: Optional[SessionImageStore] = None,
        *,
        read_header: bool = True,
        file_size: Optional[int] = None,
        modified_at: Optional[float] = None,
    ) -> "ImageDocument":
        """Duyệt thư mục cực nhanh kiểu Finder: chỉ đọc header ảnh nhẹ khi cần, không giải mã pixel (0 MB RAM)."""
        st = store or get_session_store()
        w, h = 0, 0
        if read_header:
            try:
                with Image.open(file_path) as im:
                    exif = im.getexif()
                    orient = exif.get(274, 1) if exif else 1
                    w, h = im.size
                    if orient in (5, 6, 7, 8):
                        w, h = h, w
            except Exception:
                # Định dạng cần sips (.heic/.heif khi chưa có pillow-heif): giải mã lười khi hiển thị/sửa
                w, h = 0, 0
        if file_size is None or modified_at is None:
            try:
                st_info = os.stat(file_path)
                if file_size is None:
                    file_size = int(st_info.st_size)
                if modified_at is None:
                    modified_at = float(st_info.st_mtime)
            except OSError:
                pass
        ref = st.register_external(file_path, img=None)
        name = display_name or os.path.basename(file_path)
        return cls(
            file_path=file_path,
            display_name=name,
            _orig_ref=ref,
            _curr_ref=ref,
            _orig_size=(w, h),
            _curr_size=(w, h),
            _store=st,
            dirty=False,
            file_size=file_size,
            modified_at=modified_at,
        )

    @classmethod
    def from_disk_path(
        cls,
        file_path: str,
        display_name: Optional[str] = None,
        store: Optional[SessionImageStore] = None,
    ) -> "ImageDocument":
        """Mở siêu nhẹ từ đường dẫn đĩa: chỉ đọc kích thước EXIF (hỗ trợ cả HEIC iPhone)."""
        st = store or get_session_store()
        try:
            with Image.open(file_path) as im:
                exif = im.getexif()
                orient = exif.get(274, 1) if exif else 1
                w, h = im.size
                if orient in (5, 6, 7, 8):
                    w, h = h, w
            ref = st.register_external(file_path, img=None)
        except Exception:
            from .processor import load_image

            loaded = load_image(file_path)
            w, h = loaded.size
            ref = st.register_external(file_path, img=loaded)
        name = display_name or os.path.basename(file_path)
        return cls(
            file_path=file_path,
            display_name=name,
            _orig_ref=ref,
            _curr_ref=ref,
            _orig_size=(w, h),
            _curr_size=(w, h),
            _store=st,
            dirty=False,
        )

    @property
    def original(self) -> Image.Image:
        img = self._store.get(self._orig_ref)
        if self._orig_size == (0, 0):
            self._orig_size = img.size
            if self._curr_ref == self._orig_ref and self._curr_size == (0, 0):
                self._curr_size = img.size
        return img

    @property
    def current(self) -> Image.Image:
        img = self._store.get(self._curr_ref)
        if self._curr_size == (0, 0):
            self._curr_size = img.size
            if self._curr_ref == self._orig_ref and self._orig_size == (0, 0):
                self._orig_size = img.size
        return img

    @property
    def pre_doc_image(self) -> Optional[Image.Image]:
        return self._store.get(self._pre_doc_ref) if self._pre_doc_ref else None

    @property
    def pre_tune_image(self) -> Optional[Image.Image]:
        return self._store.get(self._pre_tune_ref) if self._pre_tune_ref else None

    def current_source_path(self) -> Optional[str]:
        return self._store.get_source_path(self._curr_ref)

    def original_source_path(self) -> Optional[str]:
        return self._store.get_source_path(self._orig_ref)

    def _referenced_refs(self) -> set[str]:
        refs = {self._orig_ref, self._curr_ref}
        if self._saved_ref:
            refs.add(self._saved_ref)
        if self._pre_doc_ref:
            refs.add(self._pre_doc_ref)
        if self._pre_tune_ref:
            refs.add(self._pre_tune_ref)
        for entry in self.undo_stack:
            refs.add(entry[0])
            if entry[3]:
                refs.add(entry[3])
            if entry[5]:
                refs.add(entry[5])
        for entry in self.redo_stack:
            refs.add(entry[0])
            if entry[3]:
                refs.add(entry[3])
            if entry[5]:
                refs.add(entry[5])
        return refs

    def _gc_orphan_refs(self, candidates: List[Optional[str]]) -> None:
        live = self._referenced_refs()
        for ref in candidates:
            if ref and ref not in live:
                self._store.release(ref)

    def _snapshot(self) -> HistoryEntry:
        return (
            self._curr_ref,
            self._curr_size,
            self.active_doc_mode,
            self._pre_doc_ref,
            self.auto_tuned,
            self._pre_tune_ref,
        )

    def ensure_original_preserved_before_overwrite(self) -> None:
        """Gọi trước khi ghi đè lên file gốc để 'Ảnh gốc' vẫn khôi phục được bản gốc ban đầu."""
        old_ref = self._orig_ref
        new_ref = self._store.materialize_external(old_ref)
        if new_ref != old_ref:
            self._orig_ref = new_ref
            if self._saved_ref == old_ref:
                self._saved_ref = new_ref
            if self._curr_ref == old_ref:
                self._curr_ref = new_ref
            if self._pre_doc_ref == old_ref:
                self._pre_doc_ref = new_ref
            if self._pre_tune_ref == old_ref:
                self._pre_tune_ref = new_ref
            self.undo_stack = [
                (
                    new_ref if e[0] == old_ref else e[0],
                    e[1],
                    e[2],
                    new_ref if e[3] == old_ref else e[3],
                    e[4],
                    new_ref if e[5] == old_ref else e[5],
                )
                for e in self.undo_stack
            ]
            self.redo_stack = [
                (
                    new_ref if e[0] == old_ref else e[0],
                    e[1],
                    e[2],
                    new_ref if e[3] == old_ref else e[3],
                    e[4],
                    new_ref if e[5] == old_ref else e[5],
                )
                for e in self.redo_stack
            ]
            self._store.release(old_ref)

    def _get_orig_hash(self) -> bytes:
        if self._orig_hash is None:
            orig_img = self.original
            orig_norm = orig_img.convert("RGBA") if orig_img.mode == "RGBA" else orig_img.convert("RGB")
            self._orig_hash = _image_digest(orig_norm)
        return self._orig_hash

    def _get_saved_hash(self) -> bytes:
        if self._saved_ref == self._orig_ref:
            return self._get_orig_hash()
        if self._saved_hash is None:
            sv_img = self._store.get(self._saved_ref)
            sv_norm = sv_img.convert("RGBA") if sv_img.mode == "RGBA" else sv_img.convert("RGB")
            self._saved_hash = _image_digest(sv_norm)
        return self._saved_hash

    def _sync_dirty_flag(self) -> None:
        if self._curr_ref == self._orig_ref:
            self.dirty = False
            self.auto_cropped = False
            if self._curr_size == (0, 0) and self._orig_size != (0, 0):
                self._curr_size = self._orig_size
            return
        if self._curr_ref == self._saved_ref:
            self.dirty = False
            return
        self.dirty = True

    def apply_edit(
        self,
        new_image: Image.Image,
        *,
        keep_doc_mode: bool = False,
        new_doc_mode: Optional[str] = None,
        new_pre_doc_image: Optional[Image.Image] = None,
        keep_auto_tune: bool = False,
        new_auto_tuned: bool = False,
        new_pre_tune_image: Optional[Image.Image] = None,
    ) -> None:
        """Lưu tham chiếu lịch sử vào Undo stack và cập nhật ảnh mới (tiết kiệm RAM, tự nhận diện khi trùng lại ảnh gốc)."""
        orphans: List[Optional[str]] = []
        # Đảm bảo snapshot ban đầu có đúng kích thước nếu ảnh trước đó mở kiểu lazy
        if self._curr_size == (0, 0) and self._orig_size != (0, 0) and self._curr_ref == self._orig_ref:
            self._curr_size = self._orig_size
        self.undo_stack.append(self._snapshot())
        if len(self.undo_stack) > MAX_HISTORY:
            dropped = self.undo_stack.pop(0)
            orphans.extend([dropped[0], dropped[3], dropped[5]])
        for r in self.redo_stack:
            orphans.extend([r[0], r[3], r[5]])
        self.redo_stack.clear()

        stored = new_image.convert("RGBA") if new_image.mode == "RGBA" else new_image.convert("RGB")
        # Nếu ảnh sau thao tác khớp hoàn toàn từng pixel với ảnh gốc (VD: tắt Tối ưu ảnh, tắt Tài liệu, lật 2 lần, xoay 4 lần)
        # -> tái sử dụng thẳng _orig_ref và bỏ đánh dấu đã chỉnh sửa!
        matched_ref: Optional[str] = None
        if self._orig_size == (0, 0):
            _ = self.original
            if self._saved_ref == self._orig_ref:
                self._saved_size = self._orig_size
        new_digest: Optional[bytes] = None
        if stored.size == self._orig_size:
            new_digest = _image_digest(stored)
            if new_digest == self._get_orig_hash():
                matched_ref = self._orig_ref
        if matched_ref is None and self._saved_ref != self._orig_ref and stored.size == self._saved_size:
            try:
                if new_digest is None:
                    new_digest = _image_digest(stored)
                if new_digest == self._get_saved_hash():
                    matched_ref = self._saved_ref
            except Exception:
                pass

        if matched_ref is not None:
            self._curr_ref = matched_ref
        else:
            self._curr_ref = self._store.put(stored)
        self._curr_size = stored.size

        if keep_doc_mode:
            if new_pre_doc_image is not None:
                orphans.append(self._pre_doc_ref)
                self._pre_doc_ref = self._store.put(new_pre_doc_image)
        else:
            orphans.append(self._pre_doc_ref)
            self.active_doc_mode = new_doc_mode
            self._pre_doc_ref = self._store.put(new_pre_doc_image) if new_pre_doc_image is not None else None

        if keep_auto_tune:
            if new_pre_tune_image is not None:
                orphans.append(self._pre_tune_ref)
                self._pre_tune_ref = self._store.put(new_pre_tune_image)
        else:
            orphans.append(self._pre_tune_ref)
            self.auto_tuned = new_auto_tuned
            self._pre_tune_ref = self._store.put(new_pre_tune_image) if new_pre_tune_image is not None else None

        self._sync_dirty_flag()
        self.version += 1
        self._gc_orphan_refs(orphans)

    def can_undo(self) -> bool:
        return len(self.undo_stack) > 0

    def can_redo(self) -> bool:
        return len(self.redo_stack) > 0

    def undo(self) -> bool:
        if not self.undo_stack:
            return False
        self.redo_stack.append(self._snapshot())
        curr_ref, curr_size, mode, pre_doc_ref, tuned, pre_tune_ref = self.undo_stack.pop()
        self._curr_ref = curr_ref
        self._curr_size = curr_size
        self.active_doc_mode = mode
        self._pre_doc_ref = pre_doc_ref
        self.auto_tuned = tuned
        self._pre_tune_ref = pre_tune_ref
        self._sync_dirty_flag()
        self.version += 1
        return True

    def redo(self) -> bool:
        if not self.redo_stack:
            return False
        self.undo_stack.append(self._snapshot())
        curr_ref, curr_size, mode, pre_doc_ref, tuned, pre_tune_ref = self.redo_stack.pop()
        self._curr_ref = curr_ref
        self._curr_size = curr_size
        self.active_doc_mode = mode
        self._pre_doc_ref = pre_doc_ref
        self.auto_tuned = tuned
        self._pre_tune_ref = pre_tune_ref
        self._sync_dirty_flag()
        self.version += 1
        return True

    def reset_to_original(self) -> bool:
        """Khôi phục ảnh gốc ban đầu và bỏ đánh dấu đã chỉnh sửa (xem như chưa chỉnh sửa)."""
        if self._orig_size == (0, 0):
            _ = self.original
        orphans: List[Optional[str]] = [self._pre_doc_ref, self._pre_tune_ref]
        self.undo_stack.append(self._snapshot())
        if len(self.undo_stack) > MAX_HISTORY:
            dropped = self.undo_stack.pop(0)
            orphans.extend([dropped[0], dropped[3], dropped[5]])
        for r in self.redo_stack:
            orphans.extend([r[0], r[3], r[5]])
        self.redo_stack.clear()

        self._curr_ref = self._orig_ref
        self._curr_size = self._orig_size
        self.active_doc_mode = None
        self._pre_doc_ref = None
        self.auto_tuned = False
        self._pre_tune_ref = None
        self.auto_cropped = False
        self.dirty = False
        self.version += 1
        self._gc_orphan_refs(orphans)
        return True

    def dispose(self) -> None:
        """Giải phóng ngay toàn bộ file tạm & RAM khi xóa ảnh khỏi phiên."""
        refs = list(self._referenced_refs())
        self.undo_stack.clear()
        self.redo_stack.clear()
        for ref in refs:
            self._store.release(ref)

    def mark_saved(self, new_path: Optional[str] = None) -> None:
        if new_path:
            self.file_path = new_path
            self.display_name = os.path.basename(new_path)
        if self.file_path:
            try:
                st_info = os.stat(self.file_path)
                self.file_size = int(st_info.st_size)
                self.modified_at = float(st_info.st_mtime)
            except OSError:
                pass
        self._saved_ref = self._curr_ref
        self._saved_size = self._curr_size
        self._saved_hash = None
        self.dirty = False

    @property
    def size_label(self) -> str:
        w, h = self._curr_size
        return f"{w} × {h}"

    def current_file_size(self) -> Optional[int]:
        if self.file_size is not None and self.file_size >= 0:
            return int(self.file_size)
        if self.file_path:
            try:
                self.file_size = int(os.path.getsize(self.file_path))
                return self.file_size
            except OSError:
                pass
        return None

    def current_modified_ts(self) -> Optional[float]:
        if self.modified_at is not None:
            return float(self.modified_at)
        if self.file_path:
            try:
                self.modified_at = float(os.path.getmtime(self.file_path))
                return self.modified_at
            except OSError:
                pass
        return None

    def to_meta(self, index: int) -> dict:
        ow, oh = self._orig_size
        cw, ch = self._curr_size
        return {
            "id": self.doc_id,
            "index": index,
            "name": self.display_name,
            "filePath": self.file_path,
            "fileSize": self.current_file_size(),
            "modifiedAt": self.current_modified_ts(),
            "width": cw,
            "height": ch,
            "origWidth": ow,
            "origHeight": oh,
            "dirty": self.dirty,
            "version": self.version,
            "canUndo": self.can_undo(),
            "canRedo": self.can_redo(),
            "autoCropped": self.auto_cropped,
            "activeDocMode": self.active_doc_mode,
            "autoTuned": self.auto_tuned,
            "detectedQuad": self.detected_quad,
            "source": self.source,
            "externalId": self.external_id,
            "hydrated": self.hydrated,
        }
