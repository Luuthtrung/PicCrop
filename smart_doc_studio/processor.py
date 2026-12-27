"""Engine xử lý ảnh hoàn toàn offline (OpenCV + Pillow + NumPy).

Bao gồm:
- Tự động nhận diện 4 góc tài liệu chuẩn Google Photos (Multi-channel LAB/HSV + Text-Erasure Close + GrabCut + Hough Line Intersection + Universal Edge/Contrast Scorer)
- Cắt phối cảnh 4 góc tùy chỉnh (warp_quad) dùng chung cho Auto Crop và trình chỉnh 4 góc có kính lúp
- Tự động cắt viền thừa (viền đen, trắng, máy scan, gradient ánh sáng)
- Xoay 90°/180°/góc tùy chỉnh & tự động cân thẳng (Auto Deskew)
- Lật ngang / dọc
- Auto Tune ảnh & 4 Chế độ tài liệu (Màu sắc nét, Xám sạch, Đen trắng Scan, Nét chữ cao)
- Tinh chỉnh thủ công & Mở/Lưu ảnh hỗ trợ EXIF orientation
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from typing import List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageEnhance, ImageOps, UnidentifiedImageError

_HEIF_PILLOW_READY = False
try:
    import pillow_heif as _pillow_heif  # type: ignore

    _pillow_heif.register_heif_opener()
    if hasattr(_pillow_heif, "register_avif_opener"):
        _pillow_heif.register_avif_opener()
    _HEIF_PILLOW_READY = True
except Exception:
    pass


class _LazyCV2:
    """Nạp OpenCV theo yêu cầu (lazy import) và giới hạn luồng để tiết kiệm ~50 MB RAM lúc khởi động."""

    __slots__ = ("_mod",)

    def __init__(self) -> None:
        self._mod = None

    def _load(self):
        if self._mod is None:
            import cv2 as _real_cv2
            try:
                _real_cv2.setNumThreads(2)
            except Exception:
                pass
            self._mod = _real_cv2
        return self._mod

    def __getattr__(self, name: str):
        return getattr(self._load(), name)


cv2 = _LazyCV2()


SUPPORTED_IMAGE_EXTENSIONS = (
    ".jpg",
    ".jpeg",
    ".jfif",
    ".png",
    ".heic",
    ".heif",
    ".hif",
    ".avif",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
    ".gif",
    ".jp2",
    ".j2k",
    ".ico",
    ".tga",
    ".ppm",
    ".pgm",
    ".pbm",
)

_SIPS_FALLBACK_EXTENSIONS = (".heic", ".heif", ".hif", ".jp2", ".j2k", ".psd", ".icns")


def pil_to_bgr(img: Image.Image) -> np.ndarray:
    """Chuyển PIL Image (RGB) sang OpenCV ndarray (BGR)."""
    rgb = np.array(img.convert("RGB"), dtype=np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def bgr_to_pil(bgr: np.ndarray) -> Image.Image:
    """Chuyển OpenCV ndarray (BGR hoặc Gray) sang PIL Image (RGB)."""
    if bgr.ndim == 2:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_GRAY2RGB)
    else:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb)


def _normalize_pil_rgb(img: Image.Image) -> Image.Image:
    """Chuẩn hóa hướng xoay EXIF và chuyển mượt mọi kênh alpha/palette sang RGB nền trắng."""
    if getattr(img, "is_animated", False):
        try:
            img.seek(0)
        except Exception:
            pass
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[3])
        return background
    return img.convert("RGB").copy()


def _load_via_macos_sips(file_path: str, max_dim: Optional[int] = None) -> Image.Image:
    """Giải mã gốc bằng /usr/bin/sips trên macOS (hỗ trợ .heic/.heif iPhone không cần thư viện ngoài)."""
    sips_bin = shutil.which("sips") or "/usr/bin/sips"
    if sys.platform != "darwin" or not os.path.isfile(sips_bin):
        raise UnidentifiedImageError(
            f"Không thể đọc định dạng ảnh '{os.path.splitext(file_path)[1]}'. Hãy cài thư viện pillow-heif."
        )
    with tempfile.TemporaryDirectory(prefix="piccrop_heic_") as tmpdir:
        out_fmt = "jpeg" if max_dim else "png"
        out_path = os.path.join(tmpdir, f"decoded.{out_fmt}")
        cmd = [sips_bin, "-s", "format", out_fmt]
        if max_dim:
            cmd.extend(["-Z", str(max(64, int(max_dim)))])
        cmd.extend([file_path, "--out", out_path])
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0 or not os.path.isfile(out_path):
            detail = (proc.stderr or proc.stdout or "").strip()
            raise UnidentifiedImageError(f"Không thể giải mã ảnh '{os.path.basename(file_path)}': {detail}")
        with Image.open(out_path) as decoded:
            return _normalize_pil_rgb(decoded)


def load_image(file_path: str, max_dim: Optional[int] = None) -> Image.Image:
    """Đọc ảnh từ ổ đĩa (hỗ trợ JPEG/PNG/HEIC iPhone/AVIF/WebP/TIFF/BMP/GIF/JP2...) và chuẩn hóa EXIF."""
    try:
        with Image.open(file_path) as img:
            if max_dim and getattr(img, "format", None) == "JPEG" and max(img.size) > max_dim * 2:
                try:
                    img.draft("RGB", (max_dim * 2, max_dim * 2))
                except Exception:
                    pass
            rgb = _normalize_pil_rgb(img)
            if max_dim and max(rgb.size) > max_dim:
                rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            return rgb
    except (UnidentifiedImageError, OSError):
        ext = os.path.splitext(file_path)[1].lower()
        if sys.platform == "darwin" and ext in _SIPS_FALLBACK_EXTENSIONS:
            return _load_via_macos_sips(file_path, max_dim=max_dim)
        raise


def _flatten_rgba_to_rgb(img: Image.Image, bg_color: Tuple[int, int, int] = (255, 255, 255)) -> Image.Image:
    if img.mode == "RGBA":
        background = Image.new("RGB", img.size, bg_color)
        background.paste(img, mask=img.split()[3])
        return background
    return img.convert("RGB")


def _preserve_alpha(src_img: Image.Image, processed_rgb: Image.Image) -> Image.Image:
    """Giữ nguyên kênh alpha trong suốt nếu ảnh đầu vào đã xóa nền (RGBA)."""
    if src_img.mode == "RGBA" and src_img.size == processed_rgb.size:
        out = processed_rgb.convert("RGBA")
        out.putalpha(src_img.split()[3])
        return out
    return processed_rgb


def save_image(
    img: Image.Image,
    file_path: str,
    quality: int = 100,
    dpi: Optional[Tuple[int, int]] = None,
) -> str:
    """Lưu ảnh ra file theo định dạng của phần mở rộng (giữ nền trong suốt với PNG/WebP/TIFF/ICO)."""
    ext = os.path.splitext(file_path)[1].lower()
    if not ext:
        file_path = f"{file_path}.png"
        ext = ".png"

    out_dir = os.path.dirname(os.path.abspath(file_path))
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    has_alpha = img.mode == "RGBA"
    rgb = _flatten_rgba_to_rgb(img) if has_alpha else img.convert("RGB")
    q = max(10, min(100, int(quality)))
    save_kwargs = {}
    if dpi:
        save_kwargs["dpi"] = dpi

    if ext in (".jpg", ".jpeg", ".jfif"):
        save_kwargs["quality"] = q
        save_kwargs["optimize"] = True
        save_kwargs["subsampling"] = 0 if q >= 90 else 2
        rgb.save(file_path, format="JPEG", **save_kwargs)
    elif ext == ".png":
        save_kwargs["optimize"] = True
        (img if has_alpha else rgb).save(file_path, format="PNG", **save_kwargs)
    elif ext == ".webp":
        save_kwargs["quality"] = q
        (img if has_alpha else rgb).save(file_path, format="WEBP", **save_kwargs)
    elif ext in (".tif", ".tiff"):
        save_kwargs["compression"] = "tiff_deflate"
        (img if has_alpha else rgb).save(file_path, format="TIFF", **save_kwargs)
    elif ext == ".ico":
        (img if has_alpha else rgb).save(file_path, format="ICO")
    elif ext == ".bmp":
        rgb.save(file_path, format="BMP")
    elif ext == ".gif":
        rgb.save(file_path, format="GIF")
    elif ext in (".jp2", ".j2k"):
        rgb.save(file_path, format="JPEG2000")
    elif ext in (".heic", ".heif", ".hif"):
        if _HEIF_PILLOW_READY:
            rgb.save(file_path, format="HEIF", quality=q)
        elif sys.platform == "darwin":
            sips_bin = shutil.which("sips") or "/usr/bin/sips"
            with tempfile.TemporaryDirectory(prefix="piccrop_heic_out_") as tmpdir:
                tmp_png = os.path.join(tmpdir, "src.png")
                rgb.save(tmp_png, format="PNG")
                proc = subprocess.run(
                    [sips_bin, "-s", "format", "heic", "-s", "formatOptions", str(q), tmp_png, "--out", file_path],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode != 0 or not os.path.isfile(file_path):
                    raise OSError(f"Không thể lưu định dạng HEIC: {(proc.stderr or proc.stdout).strip()}")
        else:
            raise OSError("Cần thư viện pillow-heif để lưu định dạng HEIC/HEIF.")
    elif ext == ".avif":
        (img if has_alpha else rgb).save(file_path, format="AVIF", quality=q)
    else:
        (img if has_alpha else rgb).save(file_path, **save_kwargs)

    return file_path


# ---------------------------------------------------------------------------
# Xoay & Lật ảnh (Rotate & Flip)
# ---------------------------------------------------------------------------


def rotate_90_cw(img: Image.Image) -> Image.Image:
    return img.transpose(Image.Transpose.ROTATE_270)


def rotate_90_ccw(img: Image.Image) -> Image.Image:
    return img.transpose(Image.Transpose.ROTATE_90)


def rotate_180(img: Image.Image) -> Image.Image:
    return img.transpose(Image.Transpose.ROTATE_180)


def flip_horizontal(img: Image.Image) -> Image.Image:
    return img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)


def flip_vertical(img: Image.Image) -> Image.Image:
    return img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def _estimate_border_color_rgb(img: Image.Image) -> Tuple[int, int, int]:
    arr = np.array(img.convert("RGB"), dtype=np.uint8)
    h, w, _ = arr.shape
    band = max(2, min(12, min(h, w) // 25))
    samples = np.concatenate(
        [
            arr[:band, :, :].reshape(-1, 3),
            arr[-band:, :, :].reshape(-1, 3),
            arr[:, :band, :].reshape(-1, 3),
            arr[:, -band:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    med = np.median(samples, axis=0)
    return int(med[0]), int(med[1]), int(med[2])


def rotate_angle(
    img: Image.Image,
    angle_deg: float,
    fill_color: Optional[Tuple[int, int, int]] = None,
    expand: bool = True,
) -> Image.Image:
    if abs(angle_deg) < 1e-3:
        return img.copy()
    if fill_color is None:
        fill_color = _estimate_border_color_rgb(img)
    return img.rotate(
        angle_deg,
        resample=Image.Resampling.BICUBIC,
        expand=expand,
        fillcolor=fill_color,
    )


def auto_deskew(img: Image.Image, max_angle: float = 15.0) -> Tuple[Image.Image, float]:
    """Tự động phát hiện góc nghiêng của tài liệu và xoay thẳng lại."""
    bgr = pil_to_bgr(img)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    h, w = gray.shape
    scale = min(1.0, 1200.0 / max(h, w))
    small = (
        cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else gray
    )

    blurred = cv2.GaussianBlur(small, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150, apertureSize=3)

    min_len = max(30, int(min(small.shape) * 0.15))
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 1800,
        threshold=60,
        minLineLength=min_len,
        maxLineGap=15,
    )

    angles = []
    if lines is not None and len(lines) > 0:
        for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
            dx = float(x2 - x1)
            dy = float(y2 - y1)
            if dx == 0 and dy == 0:
                continue
            angle = np.degrees(np.arctan2(dy, dx))
            if angle < -45:
                angle += 90
            elif angle > 45:
                angle -= 90
            if abs(angle) <= max_angle:
                angles.append((angle, np.hypot(dx, dy)))

    if not angles:
        return img.copy(), 0.0

    angles.sort(key=lambda item: item[0])
    total_w = sum(w_i for _, w_i in angles)
    cum = 0.0
    detected_angle = 0.0
    for ang, w_i in angles:
        cum += w_i
        if cum >= total_w * 0.5:
            detected_angle = ang
            break

    if abs(detected_angle) < 0.25:
        return img.copy(), 0.0

    rotated = rotate_angle(img, detected_angle, expand=True)
    return rotated, round(float(detected_angle), 2)


# ---------------------------------------------------------------------------
# Engine Nhận Diện 4 Góc Tài Liệu Chuẩn Google Photos & Cắt Mép Thông Minh
# ---------------------------------------------------------------------------


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    """Sắp xếp 4 đỉnh tứ giác theo thứ tự: top-left, top-right, bottom-right, bottom-left."""
    pts = np.asarray(pts, dtype=np.float32).reshape(4, 2)
    rect = np.zeros((4, 2), dtype=np.float32)
    s = pts.sum(axis=1)
    diff = np.diff(pts, axis=1).reshape(-1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _quad_area(quad: np.ndarray) -> float:
    x = quad[:, 0]
    y = quad[:, 1]
    return 0.5 * float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _is_valid_document_quad(quad: np.ndarray, w: int, h: int) -> bool:
    """Kiểm tra hình học tứ giác tài liệu có hợp lệ (lồi, 4 góc tự nhiên, phối cảnh hợp lý)."""
    q = _order_quad_points(quad)
    img_area = float(w * h)
    area = _quad_area(q)
    if area < img_area * 0.08 or area > img_area * 0.985:
        return False

    # Cho phép đỉnh suy rộng nhẹ ra sát ngoài khung ảnh khi một góc tài liệu bị sát viền camera
    margin_x = w * 0.055
    margin_y = h * 0.055
    if (
        q[:, 0].min() < -margin_x
        or q[:, 0].max() > w + margin_x
        or q[:, 1].min() < -margin_y
        or q[:, 1].max() > h + margin_y
    ):
        return False

    # Kiểm tra tính lồi qua tích có hướng cùng dấu
    cross_signs = []
    for i in range(4):
        p0 = q[i]
        p1 = q[(i + 1) % 4]
        p2 = q[(i + 2) % 4]
        v1 = p1 - p0
        v2 = p2 - p1
        cross = float(v1[0] * v2[1] - v1[1] * v2[0])
        if abs(cross) < 1e-3:
            return False
        cross_signs.append(cross > 0)
    if len(set(cross_signs)) != 1:
        return False

    sides = [float(np.linalg.norm(q[(i + 1) % 4] - q[i])) for i in range(4)]
    if min(sides) < min(w, h) * 0.12:
        return False
    if min(sides[0], sides[2]) / max(1.0, max(sides[0], sides[2])) < 0.40:
        return False
    if min(sides[1], sides[3]) / max(1.0, max(sides[1], sides[3])) < 0.40:
        return False

    # Kiểm tra 4 góc trong nằm trong [42°, 138°] (hỗ trợ chụp nghiêng mạnh bằng điện thoại)
    for i in range(4):
        p_prev = q[(i - 1) % 4]
        p_curr = q[i]
        p_next = q[(i + 1) % 4]
        v1 = p_prev - p_curr
        v2 = p_next - p_curr
        denom = float(np.linalg.norm(v1) * np.linalg.norm(v2))
        if denom < 1e-3:
            return False
        cos_a = np.clip(float(np.dot(v1, v2)) / denom, -1.0, 1.0)
        angle = float(np.degrees(np.arccos(cos_a)))
        if angle < 42.0 or angle > 138.0:
            return False

    # Kiểm tra tính nhất quán hướng giữa 2 cặp cạnh đối (phối cảnh thực tế <= 36°)
    def _angle_diff_deg(v_a: np.ndarray, v_b: np.ndarray) -> float:
        na = float(np.linalg.norm(v_a))
        nb = float(np.linalg.norm(v_b))
        if na < 1e-3 or nb < 1e-3:
            return 90.0
        cos_v = np.clip(abs(float(np.dot(v_a, v_b))) / (na * nb), 0.0, 1.0)
        return float(np.degrees(np.arccos(cos_v)))

    if _angle_diff_deg(q[1] - q[0], q[2] - q[3]) > 36.0:
        return False
    if _angle_diff_deg(q[3] - q[0], q[2] - q[1]) > 36.0:
        return False

    return True


def _hull_to_quads(cnt: np.ndarray, w: int, h: int) -> List[np.ndarray]:
    """Chuyển một contour thành các ứng viên tứ giác 4 góc."""
    hull = cv2.convexHull(cnt)
    area = float(cv2.contourArea(hull))
    if area < w * h * 0.12 or area > w * h * 0.98:
        return []

    quads: List[np.ndarray] = []
    peri = cv2.arcLength(hull, True)
    for eps in (0.015, 0.025, 0.035, 0.05, 0.07):
        approx = cv2.approxPolyDP(hull, eps * peri, True)
        if len(approx) == 4:
            q = _order_quad_points(approx.reshape(4, 2))
            if _is_valid_document_quad(q, w, h):
                quads.append(q)
                break

    pts = hull.reshape(-1, 2).astype(np.float32)
    if len(pts) >= 4:
        s = pts.sum(axis=1)
        d = np.diff(pts, axis=1).reshape(-1)
        extreme = np.array(
            [pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]],
            dtype=np.float32,
        )
        if _is_valid_document_quad(extreme, w, h):
            quads.append(_order_quad_points(extreme))

    rect = cv2.minAreaRect(hull)
    box = cv2.boxPoints(rect).astype(np.float32)
    if _is_valid_document_quad(box, w, h):
        quads.append(_order_quad_points(box))

    return quads


def _line_intersection(
    l1: Tuple[float, float, float, float],
    l2: Tuple[float, float, float, float],
) -> Optional[Tuple[float, float]]:
    """Tính giao điểm 2 đường thẳng định nghĩa bởi (vx, vy, x0, y0)."""
    vx1, vy1, x1, y1 = l1
    vx2, vy2, x2, y2 = l2
    det = vx1 * (-vy2) - vy1 * (-vx2)
    if abs(det) < 1e-6:
        return None
    dx = x2 - x1
    dy = y2 - y1
    t = (dx * (-vy2) - dy * (-vx2)) / det
    return (x1 + t * vx1, y1 + t * vy1)


def _fit_edge_line(segments: List[Tuple[float, float, float, float]]) -> Optional[Tuple[float, float, float, float]]:
    """Khớp đường thẳng bền vững (Huber) qua tập đoạn thẳng đồng tuyến."""
    if not segments:
        return None
    pts = []
    for x1, y1, x2, y2 in segments:
        length = max(1.0, float(np.hypot(x2 - x1, y2 - y1)))
        reps = max(2, int(round(length / 14.0)))
        for t in np.linspace(0.0, 1.0, reps):
            pts.append([x1 + t * (x2 - x1), y1 + t * (y2 - y1)])
    arr = np.array(pts, dtype=np.float32)
    vx, vy, x0, y0 = cv2.fitLine(arr, cv2.DIST_HUBER, 0, 0.01, 0.01).reshape(-1)
    return float(vx), float(vy), float(x0), float(y0)


def _extract_lsd_line_clusters(
    gray_channels: Sequence[np.ndarray],
    w: int,
    h: int,
) -> Tuple[List[dict], List[dict], List[dict], List[dict]]:
    """Dùng LSD (Line Segment Detector) trích xuất và gom cụm các cạnh thẳng đồng tuyến.

    Trả về 4 danh sách cụm cạnh ứng viên: (top_lines, bot_lines, left_lines, right_lines).
    Mỗi cụm đại diện cho 1 đường biên thẳng thật (không bao giờ trộn các đường song song khác vị trí).
    """
    lsd = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
    min_seg_len = max(18.0, min(w, h) * 0.055)
    raw_segs: List[Tuple[float, float, float, float, float, float, float]] = []

    for ch in gray_channels:
        lines, _, _, _ = lsd.detect(ch)
        if lines is None or len(lines) == 0:
            continue
        for x1, y1, x2, y2 in np.asarray(lines, dtype=np.float32).reshape(-1, 4):
            dx = float(x2 - x1)
            dy = float(y2 - y1)
            length = float(np.hypot(dx, dy))
            if length < min_seg_len:
                continue
            # Chuẩn hóa góc về [0, 180) và tính pháp tuyến đơn vị (nx, ny) hướng thống nhất
            ang = float(np.degrees(np.arctan2(dy, dx))) % 180.0
            nx = -dy / length
            ny = dx / length
            if ny < 0 or (abs(ny) < 1e-6 and nx < 0):
                nx, ny = -nx, -ny
            rho = nx * (0.5 * (x1 + x2)) + ny * (0.5 * (y1 + y2))
            raw_segs.append((float(x1), float(y1), float(x2), float(y2), length, ang, rho))

    if not raw_segs:
        return [], [], [], []

    # Sắp xếp từ đoạn dài nhất -> gom cụm các đoạn đồng tuyến (|Δangle| < 6°, |Δrho| < rho_tol)
    raw_segs.sort(key=lambda s: s[4], reverse=True)
    rho_tol = max(7.0, min(w, h) * 0.018)
    clusters: List[dict] = []

    for x1, y1, x2, y2, length, ang, rho in raw_segs[:280]:
        placed = False
        for cl in clusters:
            ang_diff = abs(ang - cl["ang"])
            ang_diff = min(ang_diff, 180.0 - ang_diff)
            if ang_diff <= 6.0 and abs(rho - cl["rho"]) <= rho_tol:
                cl["segs"].append((x1, y1, x2, y2))
                w_old = cl["total_len"]
                w_new = w_old + length
                cl["rho"] = (cl["rho"] * w_old + rho * length) / w_new
                cl["mx"] = (cl["mx"] * w_old + 0.5 * (x1 + x2) * length) / w_new
                cl["my"] = (cl["my"] * w_old + 0.5 * (y1 + y2) * length) / w_new
                cl["total_len"] = w_new
                placed = True
                break
        if not placed and len(clusters) < 80:
            clusters.append(
                {
                    "segs": [(x1, y1, x2, y2)],
                    "ang": ang,
                    "rho": rho,
                    "mx": 0.5 * (x1 + x2),
                    "my": 0.5 * (y1 + y2),
                    "total_len": length,
                }
            )

    # Khớp đường thẳng chuẩn cho các cụm đủ dài và phân loại vào 4 phía
    min_cluster_len = max(32.0, min(w, h) * 0.12)
    top_c, bot_c, left_c, right_c = [], [], [], []
    cx, cy = w * 0.5, h * 0.5

    for cl in clusters:
        if cl["total_len"] < min_cluster_len:
            continue
        fitted = _fit_edge_line(cl["segs"])
        if fitted is None:
            continue
        cl["line"] = fitted
        ang = cl["ang"]

        # Gần ngang (top hoặc bottom)
        if ang <= 36.0 or ang >= 144.0:
            if cl["my"] < cy * 0.96:
                top_c.append(cl)
            if cl["my"] > cy * 1.04:
                bot_c.append(cl)
        # Gần dọc (left hoặc right)
        elif 54.0 <= ang <= 126.0:
            if cl["mx"] < cx * 0.96:
                left_c.append(cl)
            if cl["mx"] > cx * 1.04:
                right_c.append(cl)

    # Chọn đa dạng mỗi phía: kết hợp 3 cụm dài nhất + 3 cụm nằm ngoài cùng đủ dài
    # (đảm bảo tài liệu nhiều bảng/dòng kẻ bên trong KHÔNG bao giờ đẩy mất cạnh ngoài thật của tờ giấy!)
    def _select_diverse(items: List[dict], pos_key: str, outer_min: bool, limit: int = 6) -> List[dict]:
        if len(items) <= limit:
            return sorted(items, key=lambda c: c["total_len"], reverse=True)
        by_len = sorted(items, key=lambda c: c["total_len"], reverse=True)
        chosen: List[dict] = []
        seen_ids = set()
        for c in by_len[:3]:
            chosen.append(c)
            seen_ids.add(id(c))
        # Chỉ lấy các cụm ngoài cùng có chiều dài đáng kể (không dính nhiễu vụn ở rìa ảnh)
        min_outer_len = max(min_cluster_len, min(w, h) * 0.14)
        outer_pool = [c for c in items if c["total_len"] >= min_outer_len]
        outer_pool.sort(key=lambda c: c[pos_key], reverse=not outer_min)
        for c in outer_pool:
            if len(chosen) >= limit:
                break
            if id(c) not in seen_ids:
                chosen.append(c)
                seen_ids.add(id(c))
        for c in by_len:
            if len(chosen) >= limit:
                break
            if id(c) not in seen_ids:
                chosen.append(c)
                seen_ids.add(id(c))
        return chosen

    return (
        _select_diverse(top_c, "my", True, 6),
        _select_diverse(bot_c, "my", False, 6),
        _select_diverse(left_c, "mx", True, 6),
        _select_diverse(right_c, "mx", False, 6),
    )


def _quads_from_lsd_lines(
    gray_channels: Sequence[np.ndarray],
    w: int,
    h: int,
) -> List[np.ndarray]:
    """Tổ hợp các cụm cạnh thẳng LSD thành tập ứng viên 4 góc sắc nét (ưu tiên cả cạnh dài lẫn cạnh ngoài cùng)."""
    top_c, bot_c, left_c, right_c = _extract_lsd_line_clusters(gray_channels, w, h)

    # Giữ tối đa 5 cụm đa dạng mỗi phía + 1 mép khung ảnh dự phòng
    top_sel = top_c[:5]
    bot_sel = bot_c[:5]
    left_sel = left_c[:5]
    right_sel = right_c[:5]
    top_lines = [c["line"] for c in top_sel] + [(1.0, 0.0, 0.0, 1.0)]
    bot_lines = [c["line"] for c in bot_sel] + [(1.0, 0.0, 0.0, float(h - 2))]
    left_lines = [c["line"] for c in left_sel] + [(0.0, 1.0, 1.0, 0.0)]
    right_lines = [c["line"] for c in right_sel] + [(0.0, 1.0, float(w - 2), 0.0)]

    n_top, n_bot, n_left, n_right = len(top_sel), len(bot_sel), len(left_sel), len(right_sel)
    quads: List[np.ndarray] = []

    for ti, lt in enumerate(top_lines):
        for bi, lb in enumerate(bot_lines):
            for li, ll in enumerate(left_lines):
                for ri, lr in enumerate(right_lines):
                    frame_edges = (
                        int(ti == n_top)
                        + int(bi == n_bot)
                        + int(li == n_left)
                        + int(ri == n_right)
                    )
                    if frame_edges >= 3:
                        continue
                    tl = _line_intersection(lt, ll)
                    tr = _line_intersection(lt, lr)
                    br = _line_intersection(lb, lr)
                    bl = _line_intersection(lb, ll)
                    if not (tl and tr and br and bl):
                        continue
                    q = np.array([tl, tr, br, bl], dtype=np.float32)
                    if _is_valid_document_quad(q, w, h):
                        quads.append(_order_quad_points(q))
    return quads


def _deduplicate_quads(
    candidates: List[Tuple[np.ndarray, str]],
    dist_tol: float = 8.0,
) -> List[Tuple[np.ndarray, str]]:
    """Loại bỏ các tứ giác ứng viên gần trùng nhau để tăng tốc và chấm điểm công bằng."""
    unique: List[Tuple[np.ndarray, str]] = []
    for q, tag in candidates:
        is_dup = False
        for uq, _ in unique:
            if float(np.max(np.linalg.norm(q - uq, axis=1))) <= dist_tol:
                is_dup = True
                break
        if not is_dup:
            unique.append((q, tag))
    return unique


def _grabcut_document_segmentation(
    bilateral_bgr: np.ndarray,
    text_erased_bgr: np.ndarray,
) -> Tuple[List[np.ndarray], Optional[np.ndarray]]:
    """Tách tiền cảnh tài liệu bằng GrabCut có gieo hạt tâm-vs-viền (trả về quads và mask)."""
    sh, sw = bilateral_bgr.shape[:2]
    gc_scale = min(1.0, 220.0 / max(sh, sw))
    gc_w = max(48, int(round(sw * gc_scale)))
    gc_h = max(48, int(round(sh * gc_scale)))

    tiny_bi = cv2.resize(bilateral_bgr, (gc_w, gc_h), interpolation=cv2.INTER_AREA)
    tiny_closed = cv2.resize(text_erased_bgr, (gc_w, gc_h), interpolation=cv2.INTER_AREA)

    quads: List[np.ndarray] = []
    best_fg_mask: Optional[np.ndarray] = None
    best_fg_score = 0.0

    # Chiến lược 1: Seeded Mask (viền 3% chắc chắn là nền, lõi giữa 24% chắc chắn là tài liệu)
    seed_mask = np.full((gc_h, gc_w), cv2.GC_PR_FGD, dtype=np.uint8)
    b_x, b_y = max(2, int(gc_w * 0.03)), max(2, int(gc_h * 0.03))
    pb_x, pb_y = max(4, int(gc_w * 0.12)), max(4, int(gc_h * 0.12))
    seed_mask[:pb_y, :] = cv2.GC_PR_BGD
    seed_mask[-pb_y:, :] = cv2.GC_PR_BGD
    seed_mask[:, :pb_x] = cv2.GC_PR_BGD
    seed_mask[:, -pb_x:] = cv2.GC_PR_BGD
    seed_mask[:b_y, :] = cv2.GC_BGD
    seed_mask[-b_y:, :] = cv2.GC_BGD
    seed_mask[:, :b_x] = cv2.GC_BGD
    seed_mask[:, -b_x:] = cv2.GC_BGD
    c_x0, c_x1 = int(gc_w * 0.38), int(gc_w * 0.62)
    c_y0, c_y1 = int(gc_h * 0.38), int(gc_h * 0.62)
    seed_mask[c_y0:c_y1, c_x0:c_x1] = cv2.GC_FGD

    runs = [
        (tiny_bi, seed_mask.copy(), None, cv2.GC_INIT_WITH_MASK),
        (tiny_closed, np.zeros((gc_h, gc_w), dtype=np.uint8), (b_x, b_y, gc_w - 2 * b_x, gc_h - 2 * b_y), cv2.GC_INIT_WITH_RECT),
    ]

    k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    k_open = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))

    for img_in, mask_in, rect_in, mode_flag in runs:
        bgd_model = np.zeros((1, 65), dtype=np.float64)
        fgd_model = np.zeros((1, 65), dtype=np.float64)
        try:
            cv2.grabCut(img_in, mask_in, rect_in, bgd_model, fgd_model, 3, mode_flag)
        except cv2.error:
            continue

        fg = np.where((mask_in == cv2.GC_FGD) | (mask_in == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, k_close, iterations=2)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, k_open, iterations=1)

        contours, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            continue
        largest = max(contours, key=cv2.contourArea)
        area_ratio = float(cv2.contourArea(largest)) / float(gc_w * gc_h)
        if area_ratio < 0.14 or area_ratio > 0.94:
            continue

        x, y, bw, bh = cv2.boundingRect(largest)
        rectangularity = float(cv2.contourArea(largest)) / max(1.0, float(bw * bh))

        # Lưu mặt nạ GrabCut tốt nhất (hình chữ nhật gọn gàng) để chấm điểm IoU
        if rectangularity > best_fg_score and rectangularity >= 0.62:
            best_fg_score = rectangularity
            clean_fg = np.zeros((gc_h, gc_w), dtype=np.uint8)
            cv2.drawContours(clean_fg, [cv2.convexHull(largest)], -1, 255, -1)
            best_fg_mask = cv2.resize(clean_fg, (sw, sh), interpolation=cv2.INTER_NEAREST)

        sx = sw / float(gc_w)
        sy = sh / float(gc_h)
        scaled_cnt = largest.astype(np.float32)
        scaled_cnt[:, 0, 0] *= sx
        scaled_cnt[:, 0, 1] *= sy
        quads.extend(_hull_to_quads(scaled_cnt.astype(np.int32), sw, sh))

    return quads, best_fg_mask


def _build_directional_gradient_stack(
    lab_bi: np.ndarray,
    l_closed: np.ndarray,
    sat_bi: np.ndarray,
    l_clahe: Optional[np.ndarray] = None,
) -> List[Tuple[np.ndarray, np.ndarray, float]]:
    """Tạo ngăn xếp gradient có hướng (gx, gy, scale_ref) trên các kênh L_closed, CLAHE_L, L, A, B, S.

    Dùng ngưỡng bão hòa mềm `tanh(proj / scale_ref)` nên biên giấy trắng trên bàn sáng
    hoặc bàn đá/gỗ đồng màu KHÔNG bị đè bẹp bởi chữ đen bên trong trang.
    """
    specs: List[Tuple[np.ndarray, float]] = [
        (l_closed.astype(np.float32), 34.0),
        (lab_bi[:, :, 0].astype(np.float32), 40.0),
        (lab_bi[:, :, 1].astype(np.float32), 15.0),
        (lab_bi[:, :, 2].astype(np.float32), 15.0),
        (sat_bi.astype(np.float32), 34.0),
    ]
    if l_clahe is not None:
        specs.append((l_clahe.astype(np.float32), 38.0))
    stack = []
    for ch, s_ref in specs:
        gx = cv2.Sobel(ch, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(ch, cv2.CV_32F, 0, 1, ksize=3)
        stack.append((gx, gy, s_ref))
    return stack


def _compute_multizone_border_distance(lab_bi: np.ndarray) -> Tuple[np.ndarray, float]:
    """Tính bản đồ khoảng cách màu LAB tới nền 4 cạnh ngoài ảnh (xử lý bàn có gradient sáng/vật thể lộn xộn).

    Thay vì 1 màu trung vị toàn viền (dễ hỏng khi phía trên có laptop tối còn hai bên là bàn gỗ sáng),
    mô hình hóa độc lập 4 dải viền và lấy khoảng cách nhỏ nhất tới tập mẫu màu nền biên.
    """
    sh, sw = lab_bi.shape[:2]
    ry, rx = max(3, int(sh * 0.035)), max(3, int(sw * 0.035))
    strips = [
        lab_bi[:ry, :, :].reshape(-1, 3),
        lab_bi[-ry:, :, :].reshape(-1, 3),
        lab_bi[:, :rx, :].reshape(-1, 3),
        lab_bi[:, -rx:, :].reshape(-1, 3),
    ]
    protos: List[np.ndarray] = []
    for st in strips:
        med = np.median(st, axis=0)
        if not any(float(np.linalg.norm(med - p)) < 10.0 for p in protos):
            protos.append(med)
    # Tính min distance tới các màu nền viền
    min_dist = np.linalg.norm(lab_bi - protos[0][None, None, :], axis=2)
    for p in protos[1:]:
        d = np.linalg.norm(lab_bi - p[None, None, :], axis=2)
        min_dist = np.minimum(min_dist, d)

    ring_mask = np.zeros((sh, sw), dtype=bool)
    ring_mask[:ry, :] = True
    ring_mask[-ry:, :] = True
    ring_mask[:, :rx] = True
    ring_mask[:, -rx:] = True
    ring_vals = min_dist[ring_mask]
    ring_med = float(np.median(ring_vals))
    ring_mad = float(np.median(np.abs(ring_vals - ring_med)))
    return min_dist.astype(np.float32), float(ring_med + 2.6 * ring_mad)


def _edge_alignment_score(
    p0: np.ndarray,
    p1: np.ndarray,
    normal: np.ndarray,
    grad_stack: List[Tuple[np.ndarray, np.ndarray, float]],
    w: int,
    h: int,
    n_samples: int = 44,
) -> float:
    """Đo độ bám cạnh có hướng và tính nhất quán dấu gradient dọc theo một cạnh tứ giác (vector hóa 5 dải ±2px)."""
    edge_vec = p1 - p0
    ts = np.linspace(0.06, 0.94, n_samples, dtype=np.float32)
    pts = p0[None, :] + ts[:, None] * edge_vec[None, :]
    offsets = np.array([-2.0, -1.0, 0.0, 1.0, 2.0], dtype=np.float32)
    sp = pts[None, :, :] + offsets[:, None, None] * normal[None, None, :]
    xs = np.clip(np.round(sp[:, :, 0]).astype(int), 0, w - 1)
    ys = np.clip(np.round(sp[:, :, 1]).astype(int), 0, h - 1)
    nx, ny = float(normal[0]), float(normal[1])
    sample_idx = np.arange(n_samples)

    best_channel_score = 0.0
    for gx, gy, s_ref in grad_stack:
        proj = (gx[ys, xs] * nx + gy[ys, xs] * ny) / s_ref
        best_row = np.argmax(np.abs(proj), axis=0)
        best_signed = proj[best_row, sample_idx]
        th_signed = np.tanh(best_signed)
        sign_consistency = float(abs(np.mean(th_signed)))
        continuity = float((np.abs(th_signed) >= 0.25).mean())
        ch_score = 0.58 * sign_consistency + 0.42 * continuity
        if ch_score > best_channel_score:
            best_channel_score = ch_score

    return float(best_channel_score)


def _score_document_quad(
    quad: np.ndarray,
    grad_stack: List[Tuple[np.ndarray, np.ndarray, float]],
    lab_bi: np.ndarray,
    grabcut_mask_small: Optional[np.ndarray],
    bg_dist_small: Optional[np.ndarray] = None,
    n_samples: int = 32,
) -> float:
    """Bộ chấm điểm tứ giác chuẩn Google Photos / CamScanner nâng cao:

    1. Độ bám cạnh có hướng & đồng dấu (loại cạnh cắt ngang chữ/vân bàn)
    2. Độ đồng nhất màu mép trong 4 phía (loại tứ giác lẹm sang mặt bàn)
    3. Độ phân tách màu trong-vs-ngoài cả dải gần lẫn dải xa (loại triệt để khung bảng đen/viền in trên nền giấy!)
    4. Khớp mặt nạ GrabCut (IoU) & độ phân tách nền viền đa vùng (bg_sep)
    5. Diện tích tự nhiên & chống cắt giả khi ảnh đã crop sát sẵn
    """
    h, w = lab_bi.shape[:2]
    q = _order_quad_points(quad)
    center = q.mean(axis=0)

    edge_scores: List[float] = []
    io_scores: List[float] = []
    far_io_steps: List[float] = []
    inner_medians: List[np.ndarray] = []
    inner_mads: List[float] = []
    frame_touch_count = 0

    inset_px = max(6.0, min(w, h) * 0.024)
    outset_near = max(7.0, min(w, h) * 0.028)
    outset_far = max(13.0, min(w, h) * 0.052)

    for i in range(4):
        p0 = q[i]
        p1 = q[(i + 1) % 4]
        edge_vec = p1 - p0
        length = float(np.linalg.norm(edge_vec))
        if length < 12.0:
            return 0.0

        # Pháp tuyến đơn vị hướng vào tâm tờ tài liệu
        normal = np.array([-edge_vec[1], edge_vec[0]], dtype=np.float32) / length
        mid = 0.5 * (p0 + p1)
        if float(np.dot(normal, center - mid)) < 0:
            normal = -normal

        # Kiểm tra cạnh có trùng sát mép khung ảnh không
        on_frame = (
            (p0[0] <= 3 and p1[0] <= 3)
            or (p0[0] >= w - 4 and p1[0] >= w - 4)
            or (p0[1] <= 3 and p1[1] <= 3)
            or (p0[1] >= h - 4 and p1[1] >= h - 4)
        )
        if on_frame:
            frame_touch_count += 1

        # 1. Độ bám cạnh có hướng
        if on_frame:
            edge_scores.append(0.32)
        else:
            edge_scores.append(_edge_alignment_score(p0, p1, normal, grad_stack, w, h, n_samples=n_samples))

        # 2 & 3. Lấy mẫu dải màu LAB bên trong và 2 dải bên ngoài cạnh (gần + xa để chặn khung bảng in!)
        ts = np.linspace(0.10, 0.90, max(20, n_samples - 4))
        pts = p0[None, :] + ts[:, None] * edge_vec[None, :]
        in_pts = pts + inset_px * normal[None, :]
        out_pts = pts - outset_near * normal[None, :]
        far_pts = pts - outset_far * normal[None, :]

        ix = np.clip(np.round(in_pts[:, 0]).astype(int), 0, w - 1)
        iy = np.clip(np.round(in_pts[:, 1]).astype(int), 0, h - 1)
        in_colors = lab_bi[iy, ix]
        in_med = np.median(in_colors, axis=0)
        inner_medians.append(in_med)
        in_dev = np.linalg.norm(in_colors - in_med[None, :], axis=1)
        inner_mads.append(float(np.median(in_dev)))

        out_valid = (
            (out_pts[:, 0] >= 0) & (out_pts[:, 0] < w) & (out_pts[:, 1] >= 0) & (out_pts[:, 1] < h)
        )
        if not on_frame and int(out_valid.sum()) >= 6:
            ox = out_pts[out_valid, 0].astype(int)
            oy = out_pts[out_valid, 1].astype(int)
            out_colors = lab_bi[oy, ox]
            out_med = np.median(out_colors, axis=0)
            step_med = float(np.linalg.norm(in_med - out_med))
            step_pt = float(np.median(np.linalg.norm(in_colors[out_valid] - out_colors, axis=1)))
            step_near = 0.65 * step_med + 0.35 * step_pt

            # Kiểm tra thêm dải ngoài xa hơn: nếu là khung bảng in trên tờ giấy trắng, dải xa sẽ quay lại màu giấy trắng!
            far_valid = (
                (far_pts[:, 0] >= 0) & (far_pts[:, 0] < w) & (far_pts[:, 1] >= 0) & (far_pts[:, 1] < h)
            )
            if int(far_valid.sum()) >= 6:
                fx = far_pts[far_valid, 0].astype(int)
                fy = far_pts[far_valid, 1].astype(int)
                far_colors = lab_bi[fy, fx]
                far_med = np.median(far_colors, axis=0)
                step_far = float(np.linalg.norm(in_med - far_med))
                far_io_steps.append(step_far)
                step_val = min(step_near, 0.55 * step_near + 0.45 * step_far)
            else:
                step_val = step_near

            io_scores.append(float(np.tanh(step_val / 26.0)))
        else:
            io_scores.append(0.28)

    # Tránh chọn khung toàn bộ bức ảnh làm "tài liệu"
    if frame_touch_count >= 3:
        return 0.0

    edge_final = 0.58 * float(np.mean(edge_scores)) + 0.42 * float(np.min(edge_scores))
    io_final = 0.55 * float(np.mean(io_scores)) + 0.45 * float(np.min(io_scores))

    # Độ đồng nhất màu mép trong (cho phép 1 cạnh có dải tiêu đề/header màu riêng -> dùng mức thứ 3/4)
    med_stack = np.stack(inner_medians, axis=0)
    global_in_med = np.median(med_stack, axis=0)
    across_dists = np.sort(np.linalg.norm(med_stack - global_in_med[None, :], axis=1))
    across_spread = float(0.75 * across_dists[2] + 0.25 * across_dists[3])
    within_spread = float(np.mean(inner_mads))
    inner_uniformity = float(
        0.65 * np.exp(-across_spread / 30.0) + 0.35 * np.exp(-within_spread / 24.0)
    )

    # Điểm khớp GrabCut (IoU) và độ phân tách so với nền viền đa vùng trên mặt nạ thu gọn ~120px
    gc_bonus = 0.0
    bg_sep_score = 0.0
    mask_ref = grabcut_mask_small if grabcut_mask_small is not None else bg_dist_small
    if mask_ref is not None:
        gh, gw = mask_ref.shape[:2]
        q_small = q.copy()
        q_small[:, 0] *= gw / float(w)
        q_small[:, 1] *= gh / float(h)
        q_mask = np.zeros((gh, gw), dtype=np.uint8)
        cv2.fillConvexPoly(q_mask, np.round(q_small).astype(np.int32), 255)
        q_in = q_mask > 0

        if grabcut_mask_small is not None and grabcut_mask_small.shape == (gh, gw):
            gc_in = grabcut_mask_small > 0
            inter = float(np.count_nonzero(q_in & gc_in))
            union = float(np.count_nonzero(q_in | gc_in))
            if union > 0:
                gc_bonus = inter / union

        if bg_dist_small is not None and bg_dist_small.shape == (gh, gw):
            out_mask = ~q_in
            if int(np.count_nonzero(q_in)) >= 12 and int(np.count_nonzero(out_mask)) >= 12:
                in_bg_d = float(np.median(bg_dist_small[q_in]))
                out_bg_d = float(np.median(bg_dist_small[out_mask]))
                bg_sep_score = float(np.tanh(max(0.0, in_bg_d - out_bg_d) / 22.0))

    area_ratio = _quad_area(q) / float(w * h)
    if area_ratio < 0.18:
        area_score = (area_ratio / 0.18) * 0.65
    elif area_ratio <= 0.92:
        area_score = 0.74 + 0.26 * ((area_ratio - 0.18) / 0.74)
    else:
        area_score = max(0.25, 1.0 - (area_ratio - 0.92) * 7.5)

    if grabcut_mask_small is not None and bg_dist_small is not None:
        total = (
            0.30 * edge_final
            + 0.23 * io_final
            + 0.15 * inner_uniformity
            + 0.16 * gc_bonus
            + 0.09 * bg_sep_score
            + 0.07 * area_score
        )
    elif grabcut_mask_small is not None:
        total = (
            0.32 * edge_final
            + 0.24 * io_final
            + 0.16 * inner_uniformity
            + 0.20 * gc_bonus
            + 0.08 * area_score
        )
    elif bg_dist_small is not None:
        total = (
            0.34 * edge_final
            + 0.25 * io_final
            + 0.18 * inner_uniformity
            + 0.14 * bg_sep_score
            + 0.09 * area_score
        )
    else:
        total = (
            0.38 * edge_final
            + 0.28 * io_final
            + 0.22 * inner_uniformity
            + 0.12 * area_score
        )

    if io_final < 0.26:
        total *= 0.52
    if edge_final < 0.28:
        total *= 0.65
    # Phạt mạnh nếu >= 3 cạnh có vùng ngoài xa trùng màu với bên trong (dấu hiệu đặc trưng của khung bảng in trong trang!)
    if len(far_io_steps) >= 3 and sum(1 for s in far_io_steps if s < 10.0) >= 3:
        total *= 0.50

    return float(total)


def _sharp_edge_profile_score(
    p0: np.ndarray,
    p1: np.ndarray,
    normal: np.ndarray,
    grad_stack: List[Tuple[np.ndarray, np.ndarray, float]],
    w: int,
    h: int,
    n_samples: int = 40,
) -> float:
    """Chấm độ bám cạnh chính xác từng sub-pixel (không làm mờ ±2px) để tinh chỉnh sát mép giấy."""
    edge_vec = p1 - p0
    ts = np.linspace(0.06, 0.94, n_samples)
    pts = p0[None, :] + ts[:, None] * edge_vec[None, :]
    xs_f = np.clip(pts[:, 0], 0.0, float(w - 1))
    ys_f = np.clip(pts[:, 1], 0.0, float(h - 1))
    x0 = np.floor(xs_f).astype(int)
    y0 = np.floor(ys_f).astype(int)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    wx = (xs_f - x0).astype(np.float32)
    wy = (ys_f - y0).astype(np.float32)
    w00 = (1.0 - wx) * (1.0 - wy)
    w10 = wx * (1.0 - wy)
    w01 = (1.0 - wx) * wy
    w11 = wx * wy

    nx, ny = float(normal[0]), float(normal[1])
    best_sc = 0.0
    for gx, gy, s_ref in grad_stack:
        vx = w00 * gx[y0, x0] + w10 * gx[y0, x1] + w01 * gx[y1, x0] + w11 * gx[y1, x1]
        vy = w00 * gy[y0, x0] + w10 * gy[y0, x1] + w01 * gy[y1, x0] + w11 * gy[y1, x1]
        proj = (vx * nx + vy * ny) / s_ref
        th = np.tanh(proj)
        sc = 0.62 * float(abs(np.mean(th))) + 0.38 * float((np.abs(th) >= 0.28).mean())
        if sc > best_sc:
            best_sc = sc
    return float(best_sc)


def _refine_quad_edges(
    quad: np.ndarray,
    grad_stack: List[Tuple[np.ndarray, np.ndarray, float]],
    lab_bi: np.ndarray,
) -> np.ndarray:
    """Tinh chỉnh vị trí (±10px) + góc nghiêng nhỏ (±1.8°) + sub-pixel (±0.5px) từng cạnh để bám khít mép giấy."""
    h, w = lab_bi.shape[:2]
    q = _order_quad_points(quad)
    center = q.mean(axis=0)
    refined_lines: List[Tuple[float, float, float, float]] = []

    for i in range(4):
        p0 = q[i]
        p1 = q[(i + 1) % 4]
        edge_vec = p1 - p0
        length = float(np.linalg.norm(edge_vec))
        if length < 12.0:
            return q
        dir_v = edge_vec / length
        normal = np.array([-dir_v[1], dir_v[0]], dtype=np.float32)
        mid = 0.5 * (p0 + p1)
        if float(np.dot(normal, center - mid)) < 0:
            normal = -normal

        # Không dịch chuyển cạnh đã bám sát biên khung ảnh
        on_frame = (
            (p0[0] <= 2.5 and p1[0] <= 2.5)
            or (p0[0] >= w - 3.5 and p1[0] >= w - 3.5)
            or (p0[1] <= 2.5 and p1[1] <= 2.5)
            or (p0[1] >= h - 3.5 and p1[1] >= h - 3.5)
        )
        if on_frame:
            refined_lines.append((float(dir_v[0]), float(dir_v[1]), float(p0[0]), float(p0[1])))
            continue

        # Bước 1: Quét dịch song song ±10px bằng gradient nội suy song tuyến sắc nét
        best_shift = 0.0
        best_val = _sharp_edge_profile_score(p0, p1, normal, grad_stack, w, h, n_samples=36)
        for shift in range(-10, 11):
            if shift == 0:
                continue
            sp0 = p0 + shift * normal
            sp1 = p1 + shift * normal
            val = _sharp_edge_profile_score(sp0, sp1, normal, grad_stack, w, h, n_samples=36)
            penalized = val - abs(shift) * 0.0032
            if penalized > best_val + 0.008:
                best_val = penalized
                best_shift = float(shift)

        # Bước 2: Tinh chỉnh góc nhỏ ±1.8° quanh trung điểm và dịch sub-pixel ±0.5px
        best_dir = dir_v
        best_mid = mid + best_shift * normal
        best_n = normal
        half_len = 0.5 * length
        cur_base = _sharp_edge_profile_score(
            best_mid - half_len * best_dir, best_mid + half_len * best_dir, best_n, grad_stack, w, h, n_samples=40
        )

        for deg in (-1.8, -0.9, 0.0, 0.9, 1.8):
            rad = np.radians(deg)
            ca, sa = float(np.cos(rad)), float(np.sin(rad))
            cand_dir = np.array([dir_v[0] * ca - dir_v[1] * sa, dir_v[0] * sa + dir_v[1] * ca], dtype=np.float32)
            cand_n = np.array([-cand_dir[1], cand_dir[0]], dtype=np.float32)
            if float(np.dot(cand_n, normal)) < 0:
                cand_n = -cand_n
            for sub in (-0.5, 0.0, 0.5):
                if deg == 0.0 and sub == 0.0:
                    continue
                cm = mid + (best_shift + sub) * normal
                cp0 = cm - half_len * cand_dir
                cp1 = cm + half_len * cand_dir
                val = _sharp_edge_profile_score(cp0, cp1, cand_n, grad_stack, w, h, n_samples=40)
                penalized = val - abs(deg) * 0.004 - abs(sub) * 0.002
                if penalized > cur_base + 0.006:
                    cur_base = penalized
                    best_dir = cand_dir
                    best_mid = cm
                    best_n = cand_n

        refined_lines.append((float(best_dir[0]), float(best_dir[1]), float(best_mid[0]), float(best_mid[1])))

    # Giao lại 4 đường thẳng đã tinh chỉnh để lấy 4 góc mới sắc nét
    new_pts = []
    for i in range(4):
        inter = _line_intersection(refined_lines[(i - 1) % 4], refined_lines[i])
        if inter is None:
            return q
        new_pts.append(inter)

    refined_q = _order_quad_points(np.array(new_pts, dtype=np.float32))
    if _is_valid_document_quad(refined_q, w, h):
        return refined_q
    return q


def _validate_crop_box(
    box: Optional[Tuple[int, int, int, int]],
    w: int,
    h: int,
    min_trim_ratio: float = 0.008,
) -> Optional[Tuple[int, int, int, int]]:
    if box is None:
        return None
    left, top, right, bottom = box
    left = max(0, min(w - 1, int(round(left))))
    top = max(0, min(h - 1, int(round(top))))
    right = max(left + 1, min(w, int(round(right))))
    bottom = max(top + 1, min(h, int(round(bottom))))

    cw = right - left
    ch = bottom - top
    if cw < max(24, int(w * 0.14)) or ch < max(24, int(h * 0.14)):
        return None
    if (cw * ch) < (w * h * 0.10):
        return None

    trimmed_w = (w - cw) / max(1, w)
    trimmed_h = (h - ch) / max(1, h)
    if trimmed_w < min_trim_ratio and trimmed_h < min_trim_ratio:
        return None
    return (left, top, right, bottom)


def _detect_profile_margins(small_bgr: np.ndarray, tol: float) -> Optional[Tuple[int, int, int, int]]:
    """Quét biên dạng màu 1D từng cạnh (xử lý viền đen/trắng, gradient sáng, vạch 2px máy scan)."""
    sh, sw = small_bgr.shape[:2]
    smooth = cv2.GaussianBlur(small_bgr, (5, 5), 0)
    lab = cv2.cvtColor(smooth, cv2.COLOR_BGR2LAB).astype(np.float32)

    rim = max(1, min(4, min(sh, sw) // 120))
    band = max(3, min(10, min(sh, sw) // 40))
    open_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))

    def _scan(axis: int, reverse: bool) -> int:
        if axis == 0:
            strip = lab[max(0, sh - rim - band) : max(1, sh - rim), :, :] if reverse else lab[rim : min(sh, rim + band), :, :]
            col_profile = cv2.GaussianBlur(np.median(strip, axis=0)[None, :, :], (1, 15), 0)[0]
            diff = np.linalg.norm(lab - col_profile[None, :, :], axis=2)
            fg = cv2.morphologyEx((diff > tol).astype(np.uint8) * 255, cv2.MORPH_OPEN, open_kernel)
            ratios = (fg > 0).mean(axis=1)
            limit = int(sh * 0.46)
            indices = range(sh - 1 - rim, sh - 1 - limit, -1) if reverse else range(rim, limit)
            streak, last_bg = 0, (sh - 1 if reverse else 0)
            for idx in indices:
                if ratios[idx] >= 0.018:
                    streak += 1
                    if streak >= 2:
                        return idx + 1 if reverse else idx - 1
                else:
                    streak, last_bg = 0, idx
            return last_bg
        else:
            strip = lab[:, max(0, sw - rim - band) : max(1, sw - rim), :] if reverse else lab[:, rim : min(sw, rim + band), :]
            row_profile = cv2.GaussianBlur(np.median(strip, axis=1)[:, None, :], (15, 1), 0)[:, 0, :]
            diff = np.linalg.norm(lab - row_profile[:, None, :], axis=2)
            fg = cv2.morphologyEx((diff > tol).astype(np.uint8) * 255, cv2.MORPH_OPEN, open_kernel)
            ratios = (fg > 0).mean(axis=0)
            limit = int(sw * 0.46)
            indices = range(sw - 1 - rim, sw - 1 - limit, -1) if reverse else range(rim, limit)
            streak, last_bg = 0, (sw - 1 if reverse else 0)
            for idx in indices:
                if ratios[idx] >= 0.018:
                    streak += 1
                    if streak >= 2:
                        return idx + 1 if reverse else idx - 1
                else:
                    streak, last_bg = 0, idx
            return last_bg

    top = _scan(0, False)
    bottom = _scan(0, True) + 1
    left = _scan(1, False)
    right = _scan(1, True) + 1

    if top <= rim + 1:
        top = 0
    if bottom >= sh - rim - 1:
        bottom = sh
    if left <= rim + 1:
        left = 0
    if right >= sw - rim - 1:
        right = sw

    return _validate_crop_box((left, top, right, bottom), sw, sh)


def detect_document_corners(
    img: Image.Image,
    tolerance: int = 24,
) -> Tuple[Optional[np.ndarray], float, str]:
    """Engine nhận diện 4 góc tài liệu 6 tầng nâng cao (chuẩn Google Photos / CamScanner, 100% offline).

    1. Tiền xử lý đa kênh (Bilateral + Replicate-padded Text-Erasure Close + CLAHE tương phản cục bộ)
    2. Tổ hợp cụm cạnh thẳng LSD đa dạng (ưu tiên cả cạnh dài nhất lẫn cạnh ngoài cùng để thắng bảng/dòng kẻ)
    3. GrabCut GMM gieo hạt Tâm-vs-Viền & Bản đồ khoảng cách nền viền 4 phía (xử lý bàn có gradient / lộn xộn)
    4. Contours đa kênh (Canny LAB/HSV/CLAHE + Otsu + Border-Distance + Adaptive Threshold + Quét viền phẳng)
    5. Chấm điểm 5 tiêu chí: Gradient đồng dấu + Tương phản gần/xa (chặn khung bảng) + Đồng nhất mép trong + GrabCut IoU + Phân tách nền viền
    6. Tinh chỉnh bám khít từng cạnh (±10px + xoay góc nhỏ ±1.8° + sub-pixel ±0.5px)

    Returns:
        (quad_4x2 ở tọa độ ảnh gốc [TL, TR, BR, BL] hoặc None, confidence 0..1, nguồn phát hiện)
    """
    bgr = pil_to_bgr(img)
    orig_h, orig_w = bgr.shape[:2]
    if orig_h < 40 or orig_w < 40:
        return None, 0.0, ""

    max_dim = 560.0
    scale = min(1.0, max_dim / max(orig_h, orig_w))
    small = (
        cv2.resize(bgr, (int(round(orig_w * scale)), int(round(orig_h * scale))), interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else bgr.copy()
    )
    sh, sw = small.shape[:2]

    # Tầng 1: Tiền xử lý hai nhánh + CLAHE tăng tương phản mép giấy mờ trên bàn sáng/gỗ/đá
    bilateral_bgr = cv2.bilateralFilter(small, d=7, sigmaColor=52, sigmaSpace=52)
    pad_m = 12
    padded = cv2.copyMakeBorder(bilateral_bgr, pad_m, pad_m, pad_m, pad_m, cv2.BORDER_REPLICATE)
    k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    text_erased_bgr = cv2.morphologyEx(padded, cv2.MORPH_CLOSE, k_close, iterations=2)[
        pad_m:-pad_m, pad_m:-pad_m
    ]

    lab_bi = cv2.cvtColor(bilateral_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab_closed = cv2.cvtColor(text_erased_bgr, cv2.COLOR_BGR2LAB)
    hsv_bi = cv2.cvtColor(bilateral_bgr, cv2.COLOR_BGR2HSV)

    l_closed = lab_closed[:, :, 0]
    sat_bi = hsv_bi[:, :, 1]
    l_clahe = cv2.createCLAHE(clipLimit=2.6, tileGridSize=(8, 8)).apply(l_closed)

    # Ngăn xếp gradient có hướng đã hiệu chuẩn (chống chữ đen đè bẹp biên giấy & bật rõ biên giấy mờ)
    grad_stack = _build_directional_gradient_stack(lab_bi, l_closed, sat_bi, l_clahe=l_clahe)

    candidates: List[Tuple[np.ndarray, str]] = []

    # Tầng 2: LSD phát hiện cạnh thẳng đồng tuyến và tổ hợp thành 4 góc
    lsd_inputs = [
        l_closed,
        l_clahe,
        lab_bi[:, :, 0].astype(np.uint8),
        lab_bi[:, :, 1].astype(np.uint8),
        lab_bi[:, :, 2].astype(np.uint8),
        sat_bi,
    ]
    for q in _quads_from_lsd_lines(lsd_inputs, sw, sh):
        candidates.append((q, "lsd"))

    # Tầng 3: GrabCut gieo hạt Tâm-vs-Viền + Bản đồ khoảng cách nền 4 viền độc lập
    gc_quads, gc_mask = _grabcut_document_segmentation(bilateral_bgr, text_erased_bgr)
    for q in gc_quads:
        candidates.append((q, "grabcut"))

    bg_dist_map, bg_ring_thr = _compute_multizone_border_distance(lab_bi)

    # Tầng 4: Contours đa kênh (Canny LAB/HSV/CLAHE + Otsu + Multi-zone Border-Distance)
    fused_edges = np.zeros((sh, sw), dtype=np.uint8)
    for ch_u8 in lsd_inputs:
        med = float(np.median(ch_u8))
        lo = int(max(10, 0.48 * med))
        hi = int(min(255, max(lo + 26, 1.42 * med)))
        fused_edges = cv2.bitwise_or(fused_edges, cv2.Canny(ch_u8, lo, hi))
    fused_edges = cv2.dilate(fused_edges, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)), iterations=2)
    fused_edges = cv2.morphologyEx(
        fused_edges, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    )

    _, otsu_l = cv2.threshold(l_closed, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    _, otsu_l_bi = cv2.threshold(lab_bi[:, :, 0].astype(np.uint8), 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    _, otsu_s = cv2.threshold(sat_bi, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Tách tiền cảnh theo bản đồ khoảng cách nền 4 viền (cả ngưỡng theo tolerance lẫn Otsu tự động)
    tol_f = float(np.clip(tolerance, 6, 80))
    thr_ring = max(tol_f * 0.78, bg_ring_thr + 5.5)
    k_c11 = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11))
    k_o7 = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    ring_fg = (bg_dist_map > thr_ring).astype(np.uint8) * 255
    ring_fg = cv2.morphologyEx(ring_fg, cv2.MORPH_CLOSE, k_c11, iterations=2)
    ring_fg = cv2.morphologyEx(ring_fg, cv2.MORPH_OPEN, k_o7, iterations=1)

    bg_dist_u8 = np.clip(bg_dist_map * 2.5, 0, 255).astype(np.uint8)
    _, ring_otsu = cv2.threshold(bg_dist_u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    ring_otsu = cv2.morphologyEx(ring_otsu, cv2.MORPH_CLOSE, k_c11, iterations=2)
    ring_otsu = cv2.morphologyEx(ring_otsu, cv2.MORPH_OPEN, k_o7, iterations=1)

    for binary_map, tag in (
        (fused_edges, "edges"),
        (otsu_l, "otsu_l"),
        (otsu_l_bi, "otsu_dark"),
        (otsu_s, "otsu_sat"),
        (ring_fg, "ring_dist"),
        (ring_otsu, "ring_otsu"),
    ):
        cnts, _ = cv2.findContours(binary_map, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cnts = sorted(cnts, key=cv2.contourArea, reverse=True)[:5]
        for cnt in cnts:
            for q in _hull_to_quads(cnt, sw, sh):
                candidates.append((q, tag))

    # Thêm ứng viên viền phẳng cho ảnh scan / chụp màn hình
    prof_box = _detect_profile_margins(small, tol=tol_f)
    if prof_box is not None:
        l, t, r, b = prof_box
        rect_q = np.array([[l, t], [r, t], [r, b], [l, b]], dtype=np.float32)
        if _is_valid_document_quad(rect_q, sw, sh):
            candidates.append((rect_q, "borders"))

    if not candidates:
        return None, 0.0, ""

    # Khử trùng lặp ứng viên để chấm điểm công bằng & nhanh
    candidates = _deduplicate_quads(candidates, dist_tol=9.0)

    # Thu gọn mặt nạ GrabCut & bản đồ khoảng cách nền về ~120px để chấm điểm siêu nhanh
    gs = min(1.0, 120.0 / max(sh, sw))
    gw_s = max(24, int(round(sw * gs)))
    gh_s = max(24, int(round(sh * gs)))
    gc_mask_small = (
        cv2.resize(gc_mask, (gw_s, gh_s), interpolation=cv2.INTER_NEAREST)
        if gc_mask is not None
        else None
    )
    bg_dist_small = cv2.resize(bg_dist_map, (gw_s, gh_s), interpolation=cv2.INTER_AREA)

    # Tầng 5: Chấm điểm nhanh tất cả ứng viên (n_samples=20), sau đó chấm kỹ Top 8 (n_samples=44)
    scored: List[Tuple[float, np.ndarray, str]] = []
    for q, tag in candidates:
        sc = _score_document_quad(q, grad_stack, lab_bi, gc_mask_small, bg_dist_small=bg_dist_small, n_samples=20)
        scored.append((sc, q, tag))
    scored.sort(key=lambda item: item[0], reverse=True)

    best_quad: Optional[np.ndarray] = None
    best_score = 0.0
    best_tag = ""
    for _, q, tag in scored[:8]:
        sc = _score_document_quad(q, grad_stack, lab_bi, gc_mask_small, bg_dist_small=bg_dist_small, n_samples=44)
        if sc > best_score:
            best_score = sc
            best_quad = q
            best_tag = tag

    # Điều chỉnh nhẹ ngưỡng chấp nhận theo thanh trượt Độ nhạy mép (tolerance)
    # tolerance nhỏ (nhạy hơn) -> hạ nhẹ ngưỡng để bắt mép mờ; tolerance lớn (chặt hơn) -> nâng nhẹ ngưỡng
    min_accept = float(np.clip(0.55 + (tol_f - 24.0) * 0.0018, 0.50, 0.62))
    if best_quad is None or best_score < min_accept:
        return None, float(best_score), ""

    # Tầng 6: Tinh chỉnh bám khít từng cạnh (±10px + góc ±1.8° + sub-pixel)
    if best_tag != "borders":
        refined = _refine_quad_edges(best_quad, grad_stack, lab_bi)
        refined_score = _score_document_quad(
            refined, grad_stack, lab_bi, gc_mask_small, bg_dist_small=bg_dist_small, n_samples=44
        )
        if refined_score >= best_score - 0.02:
            best_quad = refined
            best_score = max(best_score, refined_score)

    sx = orig_w / float(sw)
    sy = orig_h / float(sh)
    orig_quad = best_quad.copy()
    orig_quad[:, 0] = np.clip(orig_quad[:, 0] * sx, 0, orig_w - 1)
    orig_quad[:, 1] = np.clip(orig_quad[:, 1] * sy, 0, orig_h - 1)
    return _order_quad_points(orig_quad), float(min(1.0, best_score)), best_tag


def _estimate_perspective_aspect_ratio(pts: np.ndarray, img_w: int, img_h: int) -> Optional[float]:
    """Khôi phục tỷ lệ khung hình thực tế (W/H) của tờ giấy chụp nghiêng theo công thức Zhang & He (2004).

    Tránh tình trạng trang A4/thẻ bị nén lùn khi chụp nghiêng góc lớn bằng điện thoại.
    """
    tl, tr, br, bl = pts
    u0, v0 = img_w * 0.5, img_h * 0.5
    m1 = np.array([tl[0] - u0, tl[1] - v0, 1.0], dtype=np.float64)
    m2 = np.array([tr[0] - u0, tr[1] - v0, 1.0], dtype=np.float64)
    m3 = np.array([bl[0] - u0, bl[1] - v0, 1.0], dtype=np.float64)
    m4 = np.array([br[0] - u0, br[1] - v0, 1.0], dtype=np.float64)

    c14 = np.cross(m1, m4)
    c24 = np.cross(m2, m4)
    c34 = np.cross(m3, m4)
    d2 = float(np.dot(c24, m3))
    d3 = float(np.dot(c34, m2))
    if abs(d2) < 1e-6 or abs(d3) < 1e-6:
        return None

    k2 = float(np.dot(c14, m3)) / d2
    k3 = float(np.dot(c14, m2)) / d3
    n2 = k2 * m2 - m1
    n3 = k3 * m3 - m1

    denom = float(n2[2] * n3[2])
    if abs(denom) < 1e-7:
        return None

    f2 = -float(n2[0] * n3[0] + n2[1] * n3[1]) / denom
    max_dim = float(max(img_w, img_h))
    if not (0.35 * max_dim) ** 2 <= f2 <= (6.5 * max_dim) ** 2:
        return None

    num_r = float(n2[0] ** 2 + n2[1] ** 2 + f2 * (n2[2] ** 2))
    den_r = float(n3[0] ** 2 + n3[1] ** 2 + f2 * (n3[2] ** 2))
    if num_r <= 1e-6 or den_r <= 1e-6:
        return None

    ratio = float(np.sqrt(num_r / den_r))
    if not (0.25 <= ratio <= 4.0):
        return None
    return ratio


def warp_quad(img: Image.Image, quad: Sequence[Sequence[float]]) -> Image.Image:
    """Nắn phẳng ảnh theo đúng 4 góc [TL, TR, BR, BL] với khôi phục tỷ lệ phối cảnh tự nhiên."""
    bgr = pil_to_bgr(img)
    h, w = bgr.shape[:2]
    pts = _order_quad_points(np.array(quad, dtype=np.float32))
    pts[:, 0] = np.clip(pts[:, 0], 0, w - 1)
    pts[:, 1] = np.clip(pts[:, 1], 0, h - 1)
    tl, tr, br, bl = pts

    # Nếu 4 góc gần như hình chữ nhật thẳng trục (< 0.8° lệch), cắt trực tiếp không warp để giữ nét 100%
    top_ang = abs(np.degrees(np.arctan2(tr[1] - tl[1], max(1.0, tr[0] - tl[0]))))
    bot_ang = abs(np.degrees(np.arctan2(br[1] - bl[1], max(1.0, br[0] - bl[0]))))
    left_ang = abs(np.degrees(np.arctan2(bl[0] - tl[0], max(1.0, bl[1] - tl[1]))))
    right_ang = abs(np.degrees(np.arctan2(br[0] - tr[0], max(1.0, br[1] - tr[1]))))
    if max(top_ang, bot_ang, left_ang, right_ang) < 0.8:
        left = int(round(min(tl[0], bl[0])))
        top = int(round(min(tl[1], tr[1])))
        right = int(round(max(tr[0], br[0])))
        bottom = int(round(max(bl[1], br[1])))
        return crop_rect(img, (left, top, right, bottom))

    width_top = float(np.linalg.norm(tr - tl))
    width_bot = float(np.linalg.norm(br - bl))
    max_w = max(20.0, max(width_top, width_bot))

    height_right = float(np.linalg.norm(tr - br))
    height_left = float(np.linalg.norm(tl - bl))
    max_h = max(20.0, max(height_right, height_left))

    # Nếu có phối cảnh nghiêng mạnh (2 cạnh đối chênh > 15%), khôi phục tỷ lệ thực tránh bị nén lùn
    w_taper = min(width_top, width_bot) / max(1.0, max(width_top, width_bot))
    h_taper = min(height_left, height_right) / max(1.0, max(height_left, height_right))
    min_taper = min(w_taper, h_taper)
    if min_taper < 0.85:
        est_ratio = _estimate_perspective_aspect_ratio(pts, w, h)
        if est_ratio is not None:
            raw_ratio = max_w / max_h
            # Pha trộn mượt theo mức độ nghiêng và giới hạn an toàn trong [0.85, 1.25]× tỷ lệ trực tiếp
            blend = float(np.clip((0.85 - min_taper) / 0.25, 0.2, 1.0))
            clamped_est = float(np.clip(est_ratio, raw_ratio * 0.85, raw_ratio * 1.25))
            adj_ratio = raw_ratio * (1.0 - blend) + clamped_est * blend
            if adj_ratio < raw_ratio:
                max_h = max_w / adj_ratio
            else:
                max_w = max_h * adj_ratio

    out_w = max(20, int(round(max_w)))
    out_h = max(20, int(round(max_h)))

    dst = np.array(
        [
            [0, 0],
            [out_w - 1, 0],
            [out_w - 1, out_h - 1],
            [0, out_h - 1],
        ],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(pts, dst)
    warped = cv2.warpPerspective(
        bgr,
        matrix,
        (out_w, out_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return bgr_to_pil(warped)


def auto_crop_borders(
    img: Image.Image,
    tolerance: int = 24,
    padding: int = 4,
) -> Tuple[Image.Image, Tuple[int, int, int, int]]:
    """Tự động cắt sạch viền thừa (viền đen/trắng, mép máy scan, hoặc vùng thừa quanh tài liệu)."""
    bgr = pil_to_bgr(img)
    orig_h, orig_w = bgr.shape[:2]
    if orig_h < 24 or orig_w < 24:
        return img.copy(), (0, 0, orig_w, orig_h)

    tol = float(np.clip(tolerance, 6, 80))
    max_dim = 800.0
    scale = min(1.0, max_dim / max(orig_h, orig_w))
    small = (
        cv2.resize(bgr, (int(round(orig_w * scale)), int(round(orig_h * scale))), interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else bgr.copy()
    )
    sh, sw = small.shape[:2]

    box_small = _detect_profile_margins(small, tol=tol)
    if box_small is not None:
        pad = max(0, int(padding))
        sx = orig_w / float(sw)
        sy = orig_h / float(sh)
        left = max(0, int(round(box_small[0] * sx)) - pad)
        top = max(0, int(round(box_small[1] * sy)) - pad)
        right = min(orig_w, int(round(box_small[2] * sx)) + pad)
        bottom = min(orig_h, int(round(box_small[3] * sy)) + pad)
        final_box = _validate_crop_box((left, top, right, bottom), orig_w, orig_h, min_trim_ratio=0.005)
        if final_box is not None:
            return img.crop(final_box), final_box

    # Nếu không phải viền phẳng, dùng bộ nhận diện tài liệu 4 góc để lấy khung gọn
    quad, conf, _ = detect_document_corners(img, tolerance=tolerance)
    if quad is not None and conf >= 0.36:
        left = max(0, int(round(quad[:, 0].min())) - padding)
        top = max(0, int(round(quad[:, 1].min())) - padding)
        right = min(orig_w, int(round(quad[:, 0].max())) + padding)
        bottom = min(orig_h, int(round(quad[:, 1].max())) + padding)
        final_box = _validate_crop_box((left, top, right, bottom), orig_w, orig_h, min_trim_ratio=0.015)
        if final_box is not None:
            return img.crop(final_box), final_box

    return img.copy(), (0, 0, orig_w, orig_h)


def auto_crop_document(
    img: Image.Image,
    fallback_tolerance: int = 24,
) -> Tuple[Image.Image, bool]:
    """Tự động phát hiện 4 góc tài liệu và nắn phẳng phối cảnh (chuẩn Google Photos)."""
    quad, conf, _ = detect_document_corners(img, tolerance=fallback_tolerance)
    if quad is not None and conf >= 0.34:
        return warp_quad(img, quad), True

    cropped, _ = auto_crop_borders(img, tolerance=fallback_tolerance)
    return cropped, False


def _upright_alignment_score(mask: np.ndarray) -> Tuple[float, float, float]:
    """Đánh giá mức độ thuận chiều (trên→dưới, canh lề trái→phải) của mặt nạ nét chữ nằm ngang.

    Trả về (score, std_left, std_right) — score càng lớn càng có khả năng đang đúng chiều.
    """
    h, w = mask.shape[:2]
    if h < 40 or w < 40:
        return 0.0, 0.0, 0.0

    # Gộp nhẹ theo hàng ngang để mỗi dòng chữ tạo thành 1 dải liên tục
    k_w = max(9, int(w * 0.03) | 1)
    dil = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_RECT, (k_w, 3)))
    row_proj = (dil > 0).mean(axis=1)

    # Tách các dải dòng chữ theo chiều dọc
    in_line = False
    start_y = 0
    left_edges: List[float] = []
    right_edges: List[float] = []
    line_centroids_x: List[float] = []
    line_centers_y: List[float] = []

    for y in range(h):
        active = row_proj[y] > 0.04
        if active and not in_line:
            in_line = True
            start_y = y
        elif not active and in_line:
            in_line = False
            if y - start_y >= 4:
                band = mask[start_y:y, :]
                xs = np.where((band > 0).any(axis=0))[0]
                if xs.size >= 4:
                    left_edges.append(float(xs[0]) / w)
                    right_edges.append(float(xs[-1]) / w)
                    line_centroids_x.append(float(xs.mean()) / w)
                    line_centers_y.append(0.5 * (start_y + y) / h)
    if in_line and h - start_y >= 4:
        band = mask[start_y:h, :]
        xs = np.where((band > 0).any(axis=0))[0]
        if xs.size >= 4:
            left_edges.append(float(xs[0]) / w)
            right_edges.append(float(xs[-1]) / w)
            line_centroids_x.append(float(xs.mean()) / w)
            line_centers_y.append(0.5 * (start_y + h) / h)

    if len(left_edges) < 3:
        return 0.0, 0.0, 0.0

    std_l = float(np.std(left_edges))
    std_r = float(np.std(right_edges))
    # Tài liệu canh trái: mép trái thẳng (std_l nhỏ), mép phải răng cưa (std_r lớn)
    margin_score = (std_r - std_l) * 4.0

    # Mực chữ canh trái thường có trọng tâm hơi lệch trái (< 0.5)
    mean_cx = float(np.mean(line_centroids_x))
    left_bias = (0.5 - mean_cx) * 2.5

    # Tài liệu thường bắt đầu từ phần trên và để trống khoảng dư ở phần dưới
    top_ink = float((mask[: int(h * 0.35), :] > 0).mean())
    bot_ink = float((mask[int(h * 0.65) :, :] > 0).mean())
    top_bias = (top_ink - bot_ink) * 3.0

    return margin_score + left_bias + top_bias, std_l, std_r


def auto_orient_document(
    img: Image.Image,
    deskew: bool = True,
) -> Tuple[Image.Image, int, float]:
    """Tự động phát hiện và xoay ảnh tài liệu về đúng chiều đọc (0°, 90°, 180°, 270° + cân nghiêng nhẹ).

    Trả về (ảnh_đã_xoay, góc_xoay_theo_chiều_kim_đồng_hồ, góc_cân_thẳng).
    Thuật toán hoàn toàn offline, bảo thủ để không xoay nhầm ảnh chụp phong cảnh hoặc trang đã đúng chiều.
    """
    bgr = pil_to_bgr(img)
    oh, ow = bgr.shape[:2]
    if min(oh, ow) < 80:
        return img.copy(), 0, 0.0

    scale = min(1.0, 720.0 / max(oh, ow))
    small = (
        cv2.resize(bgr, (int(round(ow * scale)), int(round(oh * scale))), interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else bgr.copy()
    )
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    sh, sw = gray.shape[:2]

    # Bỏ viền ngoài 4% tránh bóng/mép giấy ảnh hưởng tới thống kê dòng chữ
    my = max(4, int(sh * 0.04))
    mx = max(4, int(sw * 0.04))
    roi = gray[my : sh - my, mx : sw - mx]
    rh, rw = roi.shape[:2]
    if rh < 48 or rw < 48:
        return img.copy(), 0, 0.0

    # Phân ngưỡng thích nghi để tách nét chữ đậm trên nền sáng (tài liệu, hóa đơn, trang sách)
    block = max(15, (min(rh, rw) // 22) | 1)
    block = min(block, 51)
    ink = cv2.adaptiveThreshold(
        roi,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        block,
        14,
    )
    # Khử nhiễu chấm nhỏ 1-2px
    ink = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2)))

    ink_density = float((ink > 0).mean())
    if ink_density < 0.008 or ink_density > 0.45:
        # Không đủ tín hiệu chữ tài liệu -> giữ nguyên chiều gốc
        return img.copy(), 0, 0.0

    # 1. Kiểm tra hướng dòng chữ: ngang (0°/180°) so với dọc (90°/270°)
    row_var = float(np.var((ink > 0).mean(axis=1)))
    col_var = float(np.var((ink > 0).mean(axis=0)))

    kh = max(13, int(rw * 0.045) | 1)
    kv = max(13, int(rh * 0.045) | 1)
    dil_h = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_RECT, (kh, 3)))
    dil_v = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_RECT, (3, kv)))
    row_var_d = float(np.var((dil_h > 0).mean(axis=1)))
    col_var_d = float(np.var((dil_v > 0).mean(axis=0)))

    eps = 1e-7
    v_over_h_raw = col_var / (row_var + eps)
    v_over_h_dil = col_var_d / (row_var_d + eps)

    rot_cw_deg = 0
    work = img

    if v_over_h_raw > 1.65 and v_over_h_dil > 1.45:
        # Dòng chữ đang chạy dọc -> cần xoay 90° CW hoặc 270° CW (90° CCW)
        mask_cw = cv2.rotate(ink, cv2.ROTATE_90_CLOCKWISE)
        mask_ccw = cv2.rotate(ink, cv2.ROTATE_90_COUNTERCLOCKWISE)
        score_cw, _, _ = _upright_alignment_score(mask_cw)
        score_ccw, _, _ = _upright_alignment_score(mask_ccw)
        if score_ccw > score_cw + 0.06:
            work = rotate_90_ccw(img)
            rot_cw_deg = 270
        else:
            work = rotate_90_cw(img)
            rot_cw_deg = 90
    elif (row_var / (col_var + eps)) > 1.35:
        # Dòng chữ đang chạy ngang -> kiểm tra có bị lộn ngược 180° không (chỉ xoay khi bằng chứng rất rõ)
        score_0, std_l0, std_r0 = _upright_alignment_score(ink)
        mask_180 = cv2.rotate(ink, cv2.ROTATE_180)
        score_180, std_l180, std_r180 = _upright_alignment_score(mask_180)
        if score_180 > score_0 + 0.28 and std_l180 + 0.025 < std_r180 and std_r0 + 0.025 < std_l0:
            work = rotate_180(img)
            rot_cw_deg = 180

    # 2. Cân nghiêng góc nhỏ (nếu lệch nhẹ 0.6°..10° sau khi cắt viền)
    skew_deg = 0.0
    if deskew:
        deskewed, est_ang = auto_deskew(work, max_angle=10.0)
        if 0.6 <= abs(est_ang) <= 10.0:
            work = deskewed
            skew_deg = est_ang

    if rot_cw_deg == 0 and abs(skew_deg) < 0.01:
        return img.copy(), 0, 0.0
    return work, rot_cw_deg, skew_deg


def auto_crop_smart(
    img: Image.Image,
    tolerance: int = 24,
    padding: int = 4,
    auto_orient: bool = True,
) -> Tuple[Image.Image, str, Optional[np.ndarray]]:
    """Tự động crop thông minh & xoay đúng chiều (trả về ảnh, chế độ và 4 góc đã nhận diện)."""
    quad, conf, tag = detect_document_corners(img, tolerance=tolerance)
    cropped_out: Optional[Image.Image] = None
    used_tag = ""

    if quad is not None and conf >= 0.36:
        if tag == "borders":
            c, _ = auto_crop_borders(img, tolerance=tolerance, padding=padding)
            if c.size != img.size:
                cropped_out = c
                used_tag = "borders"
        if cropped_out is None:
            warped = warp_quad(img, quad)
            if warped.size != img.size:
                cropped_out = warped
                used_tag = "perspective"

    if cropped_out is None:
        c, _ = auto_crop_borders(img, tolerance=tolerance, padding=padding)
        if c.size != img.size:
            cropped_out = c
            used_tag = "borders"

    work = cropped_out if cropped_out is not None else img.copy()
    if auto_orient:
        oriented, rot_deg, _ = auto_orient_document(work, deskew=(used_tag != "perspective"))
        if rot_deg != 0:
            work = oriented
            used_tag = f"{used_tag}+orient{rot_deg}" if used_tag else f"orient{rot_deg}"

    return work, used_tag, quad


def crop_rect(img: Image.Image, box: Tuple[int, int, int, int]) -> Image.Image:
    w, h = img.size
    left, top, right, bottom = box
    left = max(0, min(w - 1, int(round(left))))
    top = max(0, min(h - 1, int(round(top))))
    right = max(left + 1, min(w, int(round(right))))
    bottom = max(top + 1, min(h, int(round(bottom))))
    return img.crop((left, top, right, bottom))


# ---------------------------------------------------------------------------
# Auto Tune & Chế độ tài liệu
# ---------------------------------------------------------------------------


def auto_tune(img: Image.Image, strength: float = 1.0) -> Image.Image:
    strength = float(np.clip(strength, 0.0, 1.0))
    if strength <= 0.0:
        return img.copy()

    bgr = pil_to_bgr(img).astype(np.float32)

    b_mean, g_mean, r_mean = bgr[:, :, 0].mean(), bgr[:, :, 1].mean(), bgr[:, :, 2].mean()
    avg_gray = (b_mean + g_mean + r_mean) / 3.0
    if b_mean > 5 and g_mean > 5 and r_mean > 5:
        gain_b = np.clip(avg_gray / b_mean, 0.80, 1.25)
        gain_g = np.clip(avg_gray / g_mean, 0.80, 1.25)
        gain_r = np.clip(avg_gray / r_mean, 0.80, 1.25)
        wb = bgr.copy()
        wb[:, :, 0] *= gain_b
        wb[:, :, 1] *= gain_g
        wb[:, :, 2] *= gain_r
        bgr = cv2.addWeighted(bgr, 0.55, np.clip(wb, 0, 255), 0.45, 0)

    bgr_u8 = np.clip(bgr, 0, 255).astype(np.uint8)
    lab = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)

    p_low, p_high = np.percentile(l_ch, (1.0, 99.0))
    if p_high - p_low > 15:
        l_stretch = np.clip((l_ch.astype(np.float32) - p_low) * (255.0 / (p_high - p_low)), 0, 255).astype(
            np.uint8
        )
        l_ch = cv2.addWeighted(l_ch, 0.35, l_stretch, 0.65, 0)

    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    l_clahe = clahe.apply(l_ch)
    l_final = cv2.addWeighted(l_ch, 0.45, l_clahe, 0.55, 0)

    enhanced_bgr = cv2.cvtColor(cv2.merge([l_final, a_ch, b_ch]), cv2.COLOR_LAB2BGR)

    hsv = cv2.cvtColor(enhanced_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.08, 0, 255)
    enhanced_bgr = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    gaussian = cv2.GaussianBlur(enhanced_bgr, (0, 0), sigmaX=1.4)
    sharpened = cv2.addWeighted(enhanced_bgr, 1.32, gaussian, -0.32, 0)

    if strength < 0.999:
        orig_bgr = pil_to_bgr(img)
        sharpened = cv2.addWeighted(orig_bgr, 1.0 - strength, sharpened, strength, 0)

    return _preserve_alpha(img, bgr_to_pil(sharpened))


def adjust_image(
    img: Image.Image,
    brightness: float = 1.0,
    contrast: float = 1.0,
    sharpness: float = 1.0,
    saturation: float = 1.0,
) -> Image.Image:
    out = _flatten_rgba_to_rgb(img)
    if abs(brightness - 1.0) > 1e-3:
        out = ImageEnhance.Brightness(out).enhance(brightness)
    if abs(contrast - 1.0) > 1e-3:
        out = ImageEnhance.Contrast(out).enhance(contrast)
    if abs(saturation - 1.0) > 1e-3:
        out = ImageEnhance.Color(out).enhance(saturation)
    if abs(sharpness - 1.0) > 1e-3:
        out = ImageEnhance.Sharpness(out).enhance(sharpness)
    return _preserve_alpha(img, out)


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    denom = edge1 - edge0
    if abs(denom) < 1e-5:
        return (x >= edge1).astype(np.float32)
    t = np.clip((x - edge0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _estimate_paper_illumination_bgr(bgr: np.ndarray) -> np.ndarray:
    """Ước lượng bề mặt chiếu sáng & màu nền giấy đa tầng (kiểu CamScanner / Apple Notes).

    - Khử sạch bóng đổ tay/điện thoại, bóng gáy sách, ánh sáng đèn vàng không đều.
    - Bảo vệ vùng màu bão hòa (con dấu đỏ, chữ ký xanh, ảnh chân dung, bảng màu) để không sinh quầng halo.
    - Xử lý ở độ phân giải thu gọn (~560px) nên nhanh hơn 10-20x mà vẫn bao phủ trọn vùng bóng đổ rộng.
    """
    h, w = bgr.shape[:2]
    max_side = max(h, w)
    work_max = 560
    if max_side > work_max:
        scale = work_max / float(max_side)
        sw = max(32, int(round(w * scale)))
        sh = max(32, int(round(h * scale)))
        small = cv2.resize(bgr, (sw, sh), interpolation=cv2.INTER_AREA)
    else:
        small = bgr.copy()
        sh, sw = h, w

    min_s = min(sh, sw)
    # Tầng mịn: loại nét chữ & đường kẻ mảnh, bám sát bóng đổ cục bộ / nếp gấp giấy
    k_fine = max(7, int(round(min_s * 0.032)) | 1)
    k_fine = min(k_fine, 25)
    ker_fine = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_fine, k_fine))
    dil_fine = cv2.dilate(small, ker_fine)
    med_k = max(5, min(15, (k_fine // 2) | 1))
    bg_fine = cv2.medianBlur(dil_fine, med_k).astype(np.float32)

    # Tầng thô: bề mặt chiếu sáng toàn trang vượt qua con dấu, logo, ảnh minh họa lớn
    k_coarse = max(21, int(round(min_s * 0.115)) | 1)
    k_coarse = min(k_coarse, 65)
    ker_coarse = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_coarse, k_coarse))
    dil_coarse = cv2.dilate(small, ker_coarse)
    sig_coarse = max(8.0, min_s * 0.042)
    bg_coarse = cv2.GaussianBlur(dil_coarse.astype(np.float32), (0, 0), sigmaX=sig_coarse)

    # Nhận diện vùng không phải nền giấy (con dấu/chữ ký màu đậm, ảnh, khối nền tối) để ưu tiên bề mặt tầng thô
    small_f = small.astype(np.float32)
    chroma = np.max(small_f, axis=2) - np.min(small_f, axis=2)
    dark_block = np.maximum(0.0, np.mean(bg_coarse, axis=2) - np.mean(bg_fine, axis=2))
    non_paper = np.maximum(
        _smoothstep(22.0, 56.0, chroma),
        _smoothstep(18.0, 48.0, dark_block),
    )
    non_paper = cv2.GaussianBlur(non_paper, (0, 0), sigmaX=max(3.0, min_s * 0.015))
    alpha = np.clip(0.35 + 0.65 * non_paper, 0.35, 1.0)[:, :, None]

    bg_small = bg_fine * (1.0 - alpha) + bg_coarse * alpha
    bg_small = np.maximum(bg_small, bg_coarse * 0.86)
    bg_small = cv2.GaussianBlur(bg_small, (0, 0), sigmaX=max(2.5, min_s * 0.012))

    if (sw, sh) != (w, h):
        bg_full = cv2.resize(bg_small, (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        bg_full = bg_small

    return np.maximum(bg_full, 24.0)


def _normalize_document_lighting(bgr: np.ndarray, max_gain: float = 3.2) -> np.ndarray:
    """Chuẩn hóa ánh sáng & cân bằng trắng nền giấy trên toàn trang (khử bóng đổ + ám màu đèn)."""
    bg = _estimate_paper_illumination_bgr(bgr)
    gain = np.minimum(255.0 / bg, max_gain)
    norm = np.clip(bgr.astype(np.float32) * gain, 0.0, 255.0)
    return norm.astype(np.uint8)


def _doc_ink_gray(norm_bgr: np.ndarray) -> np.ndarray:
    """Chuyển xám thông minh cho tài liệu: giữ rõ nét con dấu đỏ, chữ ký bút bi xanh và mực màu."""
    bgr_f = norm_bgr.astype(np.float32)
    gray = 0.114 * bgr_f[:, :, 0] + 0.587 * bgr_f[:, :, 1] + 0.299 * bgr_f[:, :, 2]
    c_min = np.min(bgr_f, axis=2)
    c_max = np.max(bgr_f, axis=2)
    w = _smoothstep(18.0, 75.0, c_max - c_min) * 0.58
    return np.clip(gray * (1.0 - w) + c_min * w, 0.0, 255.0).astype(np.uint8)


def _sharpen_document_halo_safe(arr: np.ndarray, amount: float = 0.45, sigma: float = 0.95) -> np.ndarray:
    """Làm sắc nét chữ chuẩn bản quét, kìm quầng trắng (halo) quanh nét chữ đậm."""
    arr_f = arr.astype(np.float32)
    blur = cv2.GaussianBlur(arr_f, (0, 0), sigmaX=sigma)
    detail = arr_f - blur
    detail_clamped = np.where(detail > 0.0, np.minimum(detail * 0.65, 22.0), np.maximum(detail, -48.0))
    return np.clip(arr_f + amount * detail_clamped, 0.0, 255.0).astype(np.uint8)


def _magic_color_document(norm_bgr: np.ndarray) -> np.ndarray:
    """Màu nét chuẩn CamScanner Magic Color / Apple Notes Color Scan."""
    clean_bgr = cv2.bilateralFilter(norm_bgr, d=5, sigmaColor=16, sigmaSpace=16)
    lab = cv2.cvtColor(clean_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l_ch = lab[:, :, 0]
    a_ch = lab[:, :, 1] - 128.0
    b_ch = lab[:, :, 2] - 128.0
    chroma = np.hypot(a_ch, b_ch)

    # Tự động đo ngưỡng nền giấy & độ sâu mực trên lưới mẫu bước 4 (chính xác tương đương nhưng nhanh hơn 16x)
    l_sub = l_ch[::4, ::4]
    c_sub = chroma[::4, ::4]
    paper_candidates = l_sub[(l_sub > 180.0) & (c_sub < 16.0)]
    if paper_candidates.size > 32:
        paper_white = float(np.clip(np.percentile(paper_candidates, 22) - 4.0, 208.0, 240.0))
    else:
        paper_white = 228.0

    ink_black = float(np.clip(np.percentile(l_sub, 1.2), 10.0, 56.0))
    if paper_white - ink_black < 60.0:
        ink_black = max(0.0, paper_white - 60.0)

    # Mặt nạ nền giấy mềm: làm trắng tinh vùng giấy (khử hạt & hằn mặt sau), giữ nguyên màu con dấu/ảnh
    w_luma = _smoothstep(paper_white - 18.0, paper_white + 5.0, l_ch)
    w_chroma = 1.0 - _smoothstep(9.0, 24.0, chroma)
    paper_mask = w_luma * w_chroma

    l_norm = np.clip((l_ch - ink_black) / (paper_white - ink_black), 0.0, 1.0)
    l_curved = np.power(l_norm, 1.12) * 255.0
    l_final = l_curved * (1.0 - paper_mask) + 255.0 * paper_mask

    sat_gain = (1.0 - paper_mask) * 1.22
    a_final = np.clip(128.0 + a_ch * sat_gain, 0.0, 255.0)
    b_final = np.clip(128.0 + b_ch * sat_gain, 0.0, 255.0)

    merged_lab = np.stack([np.clip(l_final, 0.0, 255.0), a_final, b_final], axis=2).astype(np.uint8)
    res_bgr = cv2.cvtColor(merged_lab, cv2.COLOR_LAB2BGR)
    return _sharpen_document_halo_safe(res_bgr, amount=0.45, sigma=0.95)


def _grayscale_document(norm_bgr: np.ndarray) -> np.ndarray:
    """Xám sạch chuẩn Apple Notes Grayscale / CamScanner Gray Mode."""
    gray_u8 = _doc_ink_gray(norm_bgr)
    clean_u8 = cv2.bilateralFilter(gray_u8, d=5, sigmaColor=18, sigmaSpace=18)
    g = clean_u8.astype(np.float32)

    g_sub = g[::4, ::4]
    paper_candidates = g_sub[g_sub > 180.0]
    if paper_candidates.size > 32:
        paper_white = float(np.clip(np.percentile(paper_candidates, 22) - 4.0, 206.0, 238.0))
    else:
        paper_white = 226.0

    ink_black = float(np.clip(np.percentile(g_sub, 1.2), 12.0, 58.0))
    if paper_white - ink_black < 60.0:
        ink_black = max(0.0, paper_white - 60.0)

    paper_mask = _smoothstep(paper_white - 16.0, paper_white + 5.0, g)
    g_norm = np.clip((g - ink_black) / (paper_white - ink_black), 0.0, 1.0)
    g_curved = np.power(g_norm, 1.18) * 255.0
    g_final = np.clip(g_curved * (1.0 - paper_mask) + 255.0 * paper_mask, 0.0, 255.0).astype(np.uint8)
    return _sharpen_document_halo_safe(g_final, amount=0.45, sigma=0.9)


def _sauvola_bw_document(norm_bgr: np.ndarray) -> np.ndarray:
    """Đen trắng chất lượng cao kiểu CamScanner B&W / Apple Notes Black & White.

    Dùng ngưỡng thích nghi Sauvola (triệt hoàn toàn chấm đen trên giấy trắng), bảo vệ khối mực đặc
    (logo, mã QR, con dấu) và khử răng cưa viền chữ mượt mà để dấu tiếng Việt cực kỳ sắc nét.
    """
    gray_u8 = _doc_ink_gray(norm_bgr)
    smooth_u8 = cv2.bilateralFilter(gray_u8, d=5, sigmaColor=18, sigmaSpace=18)
    g = smooth_u8.astype(np.float32)

    h, w = g.shape[:2]
    win = max(21, int(round(min(h, w) * 0.036)) | 1)
    win = min(win, 75)

    mean = cv2.boxFilter(g, cv2.CV_32F, (win, win), borderType=cv2.BORDER_REFLECT)
    sq_mean = cv2.boxFilter(g * g, cv2.CV_32F, (win, win), borderType=cv2.BORDER_REFLECT)
    std = np.sqrt(np.maximum(sq_mean - mean * mean, 0.0))

    thresh = mean * (1.0 + 0.22 * (std / 128.0 - 1.0))

    # Bảo vệ vùng mực/logo/QR đặc không bị rỗng ruột
    otsu_val, _ = cv2.threshold(smooth_u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    solid_floor = float(np.clip(otsu_val * 0.85, 110.0, 165.0))
    solid_mask = _smoothstep(solid_floor + 20.0, solid_floor - 15.0, mean)
    thresh = np.maximum(thresh, solid_floor * solid_mask)

    # Giới hạn trần ngưỡng theo nền giấy thực tế để không biến nhiễu giấy thành chấm đen
    g_sub = g[::4, ::4]
    paper_pixels = g_sub[g_sub > 185.0]
    if paper_pixels.size > 32:
        max_thresh = float(np.clip(np.percentile(paper_pixels, 18) - 14.0, 155.0, 222.0))
    else:
        max_thresh = 205.0
    thresh = np.minimum(thresh, max_thresh)

    # Viền chữ anti-aliased mượt 1px (trông như bản in laser 600 DPI thay vì răng cưa 1-bit)
    out_f = _smoothstep(-9.0, 9.0, g - thresh) * 255.0
    out_u8 = np.clip(np.round(out_f), 0, 255).astype(np.uint8)

    # Dọn hạt bụi cô lập 1-3px trên nền trắng (giữ nguyên dấu chấm nặng tiếng Việt ạ, ị, ọ, ụ)
    if min(h, w) >= 700:
        inv = (out_u8 < 180).astype(np.uint8)
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=8)
        if num_labels > 1:
            areas = stats[:, cv2.CC_STAT_AREA]
            tiny_limit = 2 if min(h, w) < 1600 else 3
            tiny_mask = areas <= tiny_limit
            tiny_mask[0] = False
            if np.any(tiny_mask):
                out_u8[tiny_mask[labels]] = 255

    return out_u8


def apply_document_mode(img: Image.Image, mode: str = "magic_color") -> Image.Image:
    bgr = pil_to_bgr(img)
    norm_bgr = _normalize_document_lighting(bgr)

    if mode == "magic_color":
        res = _magic_color_document(norm_bgr)
        return _preserve_alpha(img, bgr_to_pil(res))

    if mode == "grayscale":
        res = _grayscale_document(norm_bgr)
        return _preserve_alpha(img, bgr_to_pil(res))

    if mode == "bw":
        res = _sauvola_bw_document(norm_bgr)
        return _preserve_alpha(img, bgr_to_pil(res))

    if mode == "high_contrast":
        lab = cv2.cvtColor(norm_bgr, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8))
        l_enh = clahe.apply(l_ch)
        l_f = np.clip((l_enh.astype(np.float32) - 20.0) * (255.0 / (230.0 - 20.0)), 0, 255).astype(np.uint8)
        res = cv2.cvtColor(cv2.merge([l_f, a_ch, b_ch]), cv2.COLOR_LAB2BGR)
        res = _sharpen_document_halo_safe(res, amount=0.5, sigma=0.95)
        return _preserve_alpha(img, bgr_to_pil(res))

    raise ValueError(f"Chế độ tài liệu không hợp lệ: {mode}")
