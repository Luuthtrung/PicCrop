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
    if area < img_area * 0.12 or area > img_area * 0.975:
        return False

    # Không cho đỉnh lệch quá xa ngoài khung ảnh
    margin_x = w * 0.035
    margin_y = h * 0.035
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
    if min(sides) < min(w, h) * 0.14:
        return False
    if min(sides[0], sides[2]) / max(1.0, max(sides[0], sides[2])) < 0.45:
        return False
    if min(sides[1], sides[3]) / max(1.0, max(sides[1], sides[3])) < 0.45:
        return False

    # Kiểm tra 4 góc trong nằm trong [50°, 130°]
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
        if angle < 50.0 or angle > 130.0:
            return False

    # Kiểm tra tính nhất quán hướng giữa 2 cặp cạnh đối (phối cảnh thực tế <= 28°)
    def _angle_diff_deg(v_a: np.ndarray, v_b: np.ndarray) -> float:
        na = float(np.linalg.norm(v_a))
        nb = float(np.linalg.norm(v_b))
        if na < 1e-3 or nb < 1e-3:
            return 90.0
        cos_v = np.clip(abs(float(np.dot(v_a, v_b))) / (na * nb), 0.0, 1.0)
        return float(np.degrees(np.arccos(cos_v)))

    if _angle_diff_deg(q[1] - q[0], q[2] - q[3]) > 28.0:
        return False
    if _angle_diff_deg(q[3] - q[0], q[2] - q[1]) > 28.0:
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

    top_c.sort(key=lambda c: c["total_len"], reverse=True)
    bot_c.sort(key=lambda c: c["total_len"], reverse=True)
    left_c.sort(key=lambda c: c["total_len"], reverse=True)
    right_c.sort(key=lambda c: c["total_len"], reverse=True)

    return top_c[:6], bot_c[:6], left_c[:6], right_c[:6]


def _quads_from_lsd_lines(
    gray_channels: Sequence[np.ndarray],
    w: int,
    h: int,
) -> List[np.ndarray]:
    """Tổ hợp các cụm cạnh thẳng LSD thành tập ứng viên 4 góc sắc nét (không cắt sớm thiên vị)."""
    top_c, bot_c, left_c, right_c = _extract_lsd_line_clusters(gray_channels, w, h)

    # Giữ tối đa 5 cụm mạnh nhất mỗi phía + 1 mép khung ảnh dự phòng (5x5x5x5 = tối đa 625 phép thử hình học)
    top_lines = [c["line"] for c in top_c[:5]] + [(1.0, 0.0, 0.0, 1.0)]
    bot_lines = [c["line"] for c in bot_c[:5]] + [(1.0, 0.0, 0.0, float(h - 2))]
    left_lines = [c["line"] for c in left_c[:5]] + [(0.0, 1.0, 1.0, 0.0)]
    right_lines = [c["line"] for c in right_c[:5]] + [(0.0, 1.0, float(w - 2), 0.0)]

    n_top, n_bot, n_left, n_right = len(top_c[:5]), len(bot_c[:5]), len(left_c[:5]), len(right_c[:5])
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
) -> List[Tuple[np.ndarray, np.ndarray, float]]:
    """Tạo ngăn xếp gradient có hướng (gx, gy, scale_ref) trên các kênh L_closed, L, A, B, S.

    Dùng ngưỡng bão hòa mềm `tanh(proj / scale_ref)` nên biên giấy trắng trên bàn sáng
    KHÔNG bị đè bẹp bởi chữ đen bên trong trang.
    """
    specs = [
        (l_closed.astype(np.float32), 34.0),
        (lab_bi[:, :, 0].astype(np.float32), 40.0),
        (lab_bi[:, :, 1].astype(np.float32), 16.0),
        (lab_bi[:, :, 2].astype(np.float32), 16.0),
        (sat_bi.astype(np.float32), 36.0),
    ]
    stack = []
    for ch, s_ref in specs:
        gx = cv2.Sobel(ch, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(ch, cv2.CV_32F, 0, 1, ksize=3)
        stack.append((gx, gy, s_ref))
    return stack


def _edge_alignment_score(
    p0: np.ndarray,
    p1: np.ndarray,
    normal: np.ndarray,
    grad_stack: List[Tuple[np.ndarray, np.ndarray, float]],
    w: int,
    h: int,
    n_samples: int = 44,
) -> float:
    """Đo độ bám cạnh có hướng và tính nhất quán dấu gradient dọc theo một cạnh tứ giác."""
    edge_vec = p1 - p0
    ts = np.linspace(0.06, 0.94, n_samples)
    pts = p0[None, :] + ts[:, None] * edge_vec[None, :]
    nx, ny = float(normal[0]), float(normal[1])

    best_channel_score = 0.0
    for gx, gy, s_ref in grad_stack:
        # Lấy giá trị chiếu dọc theo pháp tuyến tại dải ±2px (giữ dấu của độ lớn cực đại)
        best_signed = np.zeros(n_samples, dtype=np.float32)
        best_abs = np.zeros(n_samples, dtype=np.float32)
        for off in (-2.0, -1.0, 0.0, 1.0, 2.0):
            sp = pts + off * normal[None, :]
            xs = np.clip(np.round(sp[:, 0]).astype(int), 0, w - 1)
            ys = np.clip(np.round(sp[:, 1]).astype(int), 0, h - 1)
            proj = (gx[ys, xs] * nx + gy[ys, xs] * ny) / s_ref
            ap = np.abs(proj)
            better = ap > best_abs
            best_abs[better] = ap[better]
            best_signed[better] = proj[better]

        th_signed = np.tanh(best_signed)
        th_abs = np.abs(th_signed)
        # Cạnh tài liệu thật vừa có độ mạnh liên tục vừa có DẤU NHẤT QUÁN dọc cả cạnh
        sign_consistency = float(abs(np.mean(th_signed)))
        continuity = float((th_abs >= 0.25).mean())
        ch_score = 0.58 * sign_consistency + 0.42 * continuity
        if ch_score > best_channel_score:
            best_channel_score = ch_score

    return float(best_channel_score)


def _score_document_quad(
    quad: np.ndarray,
    grad_stack: List[Tuple[np.ndarray, np.ndarray, float]],
    lab_bi: np.ndarray,
    grabcut_mask_small: Optional[np.ndarray],
    n_samples: int = 32,
) -> float:
    """Bộ chấm điểm tứ giác chuẩn Google Photos:

    1. Độ bám cạnh có hướng & đồng dấu (loại cạnh cắt ngang chữ/vân bàn)
    2. Độ đồng nhất màu mép trong 4 phía (loại tứ giác lẹm sang mặt bàn)
    3. Độ phân tách màu trong-vs-ngoài (loại khung bảng đen in trên nền giấy trắng!)
    4. Khớp mặt nạ GrabCut (IoU) & độ vuông góc/diện tích tự nhiên
    """
    h, w = lab_bi.shape[:2]
    q = _order_quad_points(quad)
    center = q.mean(axis=0)

    edge_scores: List[float] = []
    io_scores: List[float] = []
    inner_medians: List[np.ndarray] = []
    inner_mads: List[float] = []
    frame_touch_count = 0

    inset_px = max(6.0, min(w, h) * 0.024)
    outset_px = max(7.0, min(w, h) * 0.028)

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

        # 2 & 3. Lấy mẫu dải màu LAB bên trong và bên ngoài cạnh
        ts = np.linspace(0.10, 0.90, max(20, n_samples - 4))
        pts = p0[None, :] + ts[:, None] * edge_vec[None, :]
        in_pts = pts + inset_px * normal[None, :]
        out_pts = pts - outset_px * normal[None, :]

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
            step_val = 0.65 * step_med + 0.35 * step_pt
            io_scores.append(float(np.tanh(step_val / 28.0)))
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

    # Điểm khớp GrabCut (IoU tính trên mặt nạ thu gọn ~120px nên cực nhanh)
    gc_bonus = 0.0
    if grabcut_mask_small is not None:
        gh, gw = grabcut_mask_small.shape[:2]
        q_small = q.copy()
        q_small[:, 0] *= gw / float(w)
        q_small[:, 1] *= gh / float(h)
        q_mask = np.zeros((gh, gw), dtype=np.uint8)
        cv2.fillConvexPoly(q_mask, np.round(q_small).astype(np.int32), 255)
        inter = float(np.count_nonzero((q_mask > 0) & (grabcut_mask_small > 0)))
        union = float(np.count_nonzero((q_mask > 0) | (grabcut_mask_small > 0)))
        if union > 0:
            gc_bonus = inter / union

    area_ratio = _quad_area(q) / float(w * h)
    if area_ratio < 0.22:
        area_score = (area_ratio / 0.22) * 0.6
    elif area_ratio <= 0.90:
        area_score = 0.72 + 0.28 * ((area_ratio - 0.22) / 0.68)
    else:
        area_score = max(0.25, 1.0 - (area_ratio - 0.90) * 7.0)

    if grabcut_mask_small is not None:
        total = (
            0.32 * edge_final
            + 0.24 * io_final
            + 0.16 * inner_uniformity
            + 0.20 * gc_bonus
            + 0.08 * area_score
        )
    else:
        total = (
            0.38 * edge_final
            + 0.28 * io_final
            + 0.22 * inner_uniformity
            + 0.12 * area_score
        )

    if io_final < 0.28:
        total *= 0.55
    if edge_final < 0.30:
        total *= 0.65

    return float(total)


def _refine_quad_edges(
    quad: np.ndarray,
    grad_stack: List[Tuple[np.ndarray, np.ndarray, float]],
    lab_bi: np.ndarray,
) -> np.ndarray:
    """Tinh chỉnh vị trí từng cạnh (±6px dọc pháp tuyến) để bám khít chính xác từng pixel mép giấy."""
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
        if float(np.dot(normal, center - 0.5 * (p0 + p1))) < 0:
            normal = -normal

        best_shift = 0.0
        best_val = -1.0
        for shift in range(-6, 7):
            sp0 = p0 + shift * normal
            sp1 = p1 + shift * normal
            val = _edge_alignment_score(sp0, sp1, normal, grad_stack, w, h, n_samples=32)
            # Ưu tiên nhẹ vị trí gốc khi điểm ngang nhau để tránh trôi cạnh
            val -= abs(shift) * 0.004
            if val > best_val:
                best_val = val
                best_shift = float(shift)

        np0 = p0 + best_shift * normal
        refined_lines.append((float(dir_v[0]), float(dir_v[1]), float(np0[0]), float(np0[1])))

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
    """Engine nhận diện 4 góc tài liệu 6 tầng (chuẩn Google Photos, 100% offline).

    1. Tiền xử lý bảo toàn biên (Bilateral + Replicate-padded Text-Erasure Close)
    2. Tổ hợp cụm cạnh thẳng LSD (Line Segment Detector) giao nhau thành 4 góc
    3. GrabCut GMM gieo hạt Tâm-vs-Viền (tách tài liệu trên bàn lộn xộn / sáng màu)
    4. Biên đa kênh LAB/HSV + Phân tách màu so với viền ngoài + Quét viền phẳng
    5. Chấm điểm 4 tiêu chí: Gradient đồng dấu + Đồng nhất mép trong + Tương phản trong/ngoài + GrabCut IoU
    6. Bám khít cạnh sub-pixel (±6px) loại sạch dải nền thừa ở mép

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

    # Tầng 1: Tiền xử lý hai nhánh (bảo toàn cả giấy sáng trên nền tối & tài liệu tối trên nền sáng)
    bilateral_bgr = cv2.bilateralFilter(small, d=9, sigmaColor=55, sigmaSpace=55)
    # Pad trước khi morphological closing để không dính mép giấy vào viền khung ảnh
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

    # Ngăn xếp gradient có hướng đã hiệu chuẩn (chống chữ đen đè bẹp biên giấy)
    grad_stack = _build_directional_gradient_stack(lab_bi, l_closed, sat_bi)

    candidates: List[Tuple[np.ndarray, str]] = []

    # Tầng 2: LSD phát hiện cạnh thẳng đồng tuyến và tổ hợp thành 4 góc
    lsd_inputs = [
        l_closed,
        lab_bi[:, :, 0].astype(np.uint8),
        lab_bi[:, :, 1].astype(np.uint8),
        lab_bi[:, :, 2].astype(np.uint8),
        sat_bi,
    ]
    for q in _quads_from_lsd_lines(lsd_inputs, sw, sh):
        candidates.append((q, "lsd"))

    # Tầng 3: GrabCut gieo hạt Tâm-vs-Viền
    gc_quads, gc_mask = _grabcut_document_segmentation(bilateral_bgr, text_erased_bgr)
    for q in gc_quads:
        candidates.append((q, "grabcut"))

    # Tầng 4: Contours đa kênh (Canny LAB/HSV + Otsu + Border-Color-Distance)
    fused_edges = np.zeros((sh, sw), dtype=np.uint8)
    for ch_u8 in lsd_inputs:
        med = float(np.median(ch_u8))
        lo = int(max(10, 0.50 * med))
        hi = int(min(255, max(lo + 28, 1.45 * med)))
        fused_edges = cv2.bitwise_or(fused_edges, cv2.Canny(ch_u8, lo, hi))
    fused_edges = cv2.dilate(fused_edges, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)), iterations=2)
    fused_edges = cv2.morphologyEx(
        fused_edges, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    )

    _, otsu_l = cv2.threshold(l_closed, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    _, otsu_l_bi = cv2.threshold(lab_bi[:, :, 0].astype(np.uint8), 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    _, otsu_s = cv2.threshold(sat_bi, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Phân tách theo khoảng cách màu so với viền ngoài 3%
    ring = np.zeros((sh, sw), dtype=bool)
    ry, rx = max(2, int(sh * 0.03)), max(2, int(sw * 0.03))
    ring[:ry, :] = True
    ring[-ry:, :] = True
    ring[:, :rx] = True
    ring[:, -rx:] = True
    ring_med = np.median(lab_bi[ring], axis=0)
    dist_ring = np.linalg.norm(lab_bi - ring_med[None, None, :], axis=2)
    ring_d = dist_ring[ring]
    thr_ring = max(float(tolerance) * 0.85, float(np.median(ring_d)) + 2.5 * float(np.median(np.abs(ring_d - np.median(ring_d)))) + 6.0)
    ring_fg = (dist_ring > thr_ring).astype(np.uint8) * 255
    ring_fg = cv2.morphologyEx(ring_fg, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11)), iterations=2)
    ring_fg = cv2.morphologyEx(ring_fg, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7)), iterations=1)

    for binary_map, tag in (
        (fused_edges, "edges"),
        (otsu_l, "otsu_l"),
        (otsu_l_bi, "otsu_dark"),
        (otsu_s, "otsu_sat"),
        (ring_fg, "ring_dist"),
    ):
        cnts, _ = cv2.findContours(binary_map, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cnts = sorted(cnts, key=cv2.contourArea, reverse=True)[:5]
        for cnt in cnts:
            for q in _hull_to_quads(cnt, sw, sh):
                candidates.append((q, tag))

    # Thêm ứng viên viền phẳng cho ảnh scan / chụp màn hình
    prof_box = _detect_profile_margins(small, tol=float(tolerance))
    if prof_box is not None:
        l, t, r, b = prof_box
        rect_q = np.array([[l, t], [r, t], [r, b], [l, b]], dtype=np.float32)
        if _is_valid_document_quad(rect_q, sw, sh):
            candidates.append((rect_q, "borders"))

    if not candidates:
        return None, 0.0, ""

    # Khử trùng lặp ứng viên để chấm điểm công bằng & nhanh
    candidates = _deduplicate_quads(candidates, dist_tol=9.0)

    # Thu gọn mặt nạ GrabCut về ~120px để tính IoU nhanh gấp 20 lần
    gc_mask_small = None
    if gc_mask is not None:
        gs = min(1.0, 120.0 / max(sh, sw))
        gc_mask_small = cv2.resize(
            gc_mask,
            (max(24, int(round(sw * gs))), max(24, int(round(sh * gs)))),
            interpolation=cv2.INTER_NEAREST,
        )

    # Tầng 5: Chấm điểm nhanh tất cả ứng viên (n_samples=24), sau đó chấm kỹ Top 6 (n_samples=44)
    scored: List[Tuple[float, np.ndarray, str]] = []
    for q, tag in candidates:
        sc = _score_document_quad(q, grad_stack, lab_bi, gc_mask_small, n_samples=24)
        scored.append((sc, q, tag))
    scored.sort(key=lambda item: item[0], reverse=True)

    best_quad: Optional[np.ndarray] = None
    best_score = 0.0
    best_tag = ""
    for _, q, tag in scored[:6]:
        sc = _score_document_quad(q, grad_stack, lab_bi, gc_mask_small, n_samples=44)
        if sc > best_score:
            best_score = sc
            best_quad = q
            best_tag = tag

    if best_quad is None or best_score < 0.56:
        return None, float(best_score), ""

    # Tầng 6: Tinh chỉnh bám khít từng pixel mép giấy (trừ khi đã là viền phẳng chuẩn)
    if best_tag != "borders":
        refined = _refine_quad_edges(best_quad, grad_stack, lab_bi)
        refined_score = _score_document_quad(refined, grad_stack, lab_bi, gc_mask_small, n_samples=44)
        if refined_score >= best_score - 0.015:
            best_quad = refined
            best_score = max(best_score, refined_score)

    sx = orig_w / float(sw)
    sy = orig_h / float(sh)
    orig_quad = best_quad.copy()
    orig_quad[:, 0] = np.clip(orig_quad[:, 0] * sx, 0, orig_w - 1)
    orig_quad[:, 1] = np.clip(orig_quad[:, 1] * sy, 0, orig_h - 1)
    return _order_quad_points(orig_quad), float(min(1.0, best_score)), best_tag


def warp_quad(img: Image.Image, quad: Sequence[Sequence[float]]) -> Image.Image:
    """Nắn phẳng ảnh theo đúng 4 góc [TL, TR, BR, BL] do tự động phát hiện hoặc người dùng kéo chọn."""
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
    max_w = max(20, int(round(max(width_top, width_bot))))

    height_right = float(np.linalg.norm(tr - br))
    height_left = float(np.linalg.norm(tl - bl))
    max_h = max(20, int(round(max(height_right, height_left))))

    dst = np.array(
        [
            [0, 0],
            [max_w - 1, 0],
            [max_w - 1, max_h - 1],
            [0, max_h - 1],
        ],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(pts, dst)
    warped = cv2.warpPerspective(
        bgr,
        matrix,
        (max_w, max_h),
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


def _remove_illumination_shadows(channel: np.ndarray) -> np.ndarray:
    h, w = channel.shape[:2]
    k = max(15, int(min(h, w) * 0.045) | 1)
    k = min(k, 71)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    dilated = cv2.dilate(channel, kernel)
    bg = cv2.medianBlur(dilated, min(31, (k // 2) | 1))
    bg = np.maximum(bg, 1)
    return cv2.divide(channel, bg, scale=255)


def apply_document_mode(img: Image.Image, mode: str = "magic_color") -> Image.Image:
    bgr = pil_to_bgr(img)

    if mode == "magic_color":
        planes = cv2.split(bgr)
        merged = cv2.merge([_remove_illumination_shadows(p) for p in planes])
        lab = cv2.cvtColor(merged, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        l_f = np.clip((l_ch.astype(np.float32) - 28.0) * (255.0 / (225.0 - 28.0)), 0, 255).astype(np.uint8)
        res = cv2.cvtColor(cv2.merge([l_f, a_ch, b_ch]), cv2.COLOR_LAB2BGR)
        hsv = cv2.cvtColor(res, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.25, 0, 255)
        res = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
        blur = cv2.GaussianBlur(res, (0, 0), sigmaX=1.0)
        res = cv2.addWeighted(res, 1.35, blur, -0.35, 0)
        return _preserve_alpha(img, bgr_to_pil(res))

    if mode == "grayscale":
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        norm = _remove_illumination_shadows(gray)
        clean = np.clip((norm.astype(np.float32) - 35.0) * (255.0 / (222.0 - 35.0)), 0, 255).astype(np.uint8)
        clean = cv2.bilateralFilter(clean, d=5, sigmaColor=25, sigmaSpace=25)
        blur = cv2.GaussianBlur(clean, (0, 0), sigmaX=0.9)
        sharp = cv2.addWeighted(clean, 1.35, blur, -0.35, 0)
        return _preserve_alpha(img, bgr_to_pil(sharp))

    if mode == "bw":
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        norm = _remove_illumination_shadows(gray)
        denoised = cv2.GaussianBlur(norm, (3, 3), 0)
        h, w = denoised.shape
        block_size = max(15, int(min(h, w) * 0.025) | 1)
        block_size = min(block_size, 41)
        bw = cv2.adaptiveThreshold(
            denoised,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            block_size,
            12,
        )
        if min(h, w) >= 600:
            bw = cv2.medianBlur(bw, 3)
        return _preserve_alpha(img, bgr_to_pil(bw))

    if mode == "high_contrast":
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        l_norm = _remove_illumination_shadows(l_ch)
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
        l_enh = clahe.apply(l_norm)
        l_f = np.clip((l_enh.astype(np.float32) - 22.0) * (255.0 / (230.0 - 22.0)), 0, 255).astype(np.uint8)
        res = cv2.cvtColor(cv2.merge([l_f, a_ch, b_ch]), cv2.COLOR_LAB2BGR)
        blur = cv2.GaussianBlur(res, (0, 0), sigmaX=1.0)
        res = cv2.addWeighted(res, 1.4, blur, -0.4, 0)
        return _preserve_alpha(img, bgr_to_pil(res))

    raise ValueError(f"Chế độ tài liệu không hợp lệ: {mode}")


# ---------------------------------------------------------------------------
# Xóa nền tự động 100% Offline (Multi-cluster CIE-LAB + GrabCut + Alpha Matting)
# ---------------------------------------------------------------------------


def remove_background(img: Image.Image) -> Image.Image:
    """Tách chủ thể khỏi nền hoàn toàn offline, trả về ảnh RGBA trong suốt mượt mép."""
    base_rgb = _flatten_rgba_to_rgb(img)
    orig_w, orig_h = base_rgb.size
    orig_arr = np.array(base_rgb, dtype=np.uint8)

    # 1. Thu gọn tạm về cạnh tối đa 640px để GrabCut chạy siêu nhanh (~150-300ms) và ít RAM
    max_side = 640
    scale = min(1.0, max_side / float(max(orig_w, orig_h)))
    work_w = max(32, int(round(orig_w * scale)))
    work_h = max(32, int(round(orig_h * scale)))
    work_rgb = cv2.resize(orig_arr, (work_w, work_h), interpolation=cv2.INTER_AREA) if scale < 1.0 else orig_arr.copy()
    work_bgr = cv2.cvtColor(work_rgb, cv2.COLOR_RGB2BGR)

    # 2. Mô hình hóa màu nền từ dải viền ngoài 4 cạnh trong không gian màu CIE-LAB
    lab = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    bw = max(4, int(round(min(work_w, work_h) * 0.04)))
    border_pixels = np.concatenate(
        [
            lab[:bw, :, :].reshape(-1, 3),
            lab[-bw:, :, :].reshape(-1, 3),
            lab[bw:-bw, :bw, :].reshape(-1, 3),
            lab[bw:-bw, -bw:, :].reshape(-1, 3),
        ],
        axis=0,
    )

    k_clusters = min(3, max(1, len(border_pixels) // 40))
    if len(border_pixels) > 3000:
        idx = np.linspace(0, len(border_pixels) - 1, 3000, dtype=np.int32)
        sample_px = border_pixels[idx]
    else:
        sample_px = border_pixels

    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 1.0)
    _, _, centers = cv2.kmeans(
        sample_px.astype(np.float32),
        k_clusters,
        None,
        criteria,
        2,
        cv2.KMEANS_PP_CENTERS,
    )

    # Khoảng cách màu LAB nhỏ nhất từ từng pixel tới các cụm màu nền ở viền
    diff = lab[:, :, None, :] - centers[None, None, :, :]
    # Tăng nhẹ trọng số sắc độ (a, b) giúp phân biệt nền sáng / vật thể sáng tốt hơn
    weights = np.array([1.0, 1.35, 1.35], dtype=np.float32)
    dist_map = np.sqrt(np.min(np.sum((diff * weights) ** 2, axis=3), axis=2))

    # Chuẩn hóa phân bố khoảng cách nền ở vùng viền
    border_dists = np.concatenate(
        [
            dist_map[:bw, :].ravel(),
            dist_map[-bw:, :].ravel(),
            dist_map[bw:-bw, :bw].ravel(),
            dist_map[bw:-bw, -bw:].ravel(),
        ]
    )
    bg_p75 = float(np.percentile(border_dists, 75))
    bg_p92 = float(np.percentile(border_dists, 92))
    bg_thresh = max(12.0, min(42.0, bg_p92 * 1.35 + 6.0))

    # 3. Lan truyền từ 4 cạnh để tìm vùng nền nối liền biên (tránh xóa nhầm vùng màu giống nền ở giữa chủ thể)
    near_bg = (dist_map <= bg_thresh).astype(np.uint8)
    ff_mask = np.zeros((work_h + 2, work_w + 2), dtype=np.uint8)
    flooded = near_bg.copy()
    # Thả hạt giống flood-fill dọc theo chu vi ảnh
    step = max(2, min(work_w, work_h) // 40)
    for x in range(0, work_w, step):
        if flooded[0, x] == 1:
            cv2.floodFill(flooded, ff_mask, (x, 0), 2)
        if flooded[work_h - 1, x] == 1:
            cv2.floodFill(flooded, ff_mask, (x, work_h - 1), 2)
    for y in range(0, work_h, step):
        if flooded[y, 0] == 1:
            cv2.floodFill(flooded, ff_mask, (0, y), 2)
        if flooded[y, work_w - 1] == 1:
            cv2.floodFill(flooded, ff_mask, (work_w - 1, y), 2)
    connected_bg = flooded == 2

    # 4. Tạo mặt nạ GrabCut đa tín hiệu (chắc chắn nền / có thể nền / có thể chủ thể / chắc chắn chủ thể)
    gc_mask = np.full((work_h, work_w), cv2.GC_PR_BGD, dtype=np.uint8)

    # Chủ thể sơ bộ: những vùng khác biệt rõ với màu nền hoặc nằm bên trong không nối với biên
    fg_thresh = max(bg_thresh * 1.45, float(np.percentile(dist_map, 72)))
    strong_fg = (~connected_bg) & (dist_map >= fg_thresh)
    prob_fg = ~connected_bg

    # Nếu ảnh chụp nền trơn rất đồng nhất (tỷ lệ connected_bg rõ ràng)
    bg_ratio = float(np.count_nonzero(connected_bg)) / float(work_w * work_h)
    if 0.08 <= bg_ratio <= 0.94:
        gc_mask[prob_fg] = cv2.GC_PR_FGD
        # Co nhỏ vùng nền chắc chắn 3px để bảo vệ viền chủ thể mềm
        k_erode = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        sure_bg = cv2.erode(connected_bg.astype(np.uint8) * 255, k_erode, iterations=1) > 0
        gc_mask[sure_bg & (dist_map <= max(10.0, bg_p75 * 1.2 + 4.0))] = cv2.GC_BGD
        # Co nhỏ vùng chủ thể chắc chắn để làm hạt giống GrabCut
        sure_fg = cv2.erode(strong_fg.astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)), iterations=1) > 0
        if np.count_nonzero(sure_fg) > work_w * work_h * 0.01:
            gc_mask[sure_fg] = cv2.GC_FGD
        use_mask_init = True
    else:
        use_mask_init = False

    # 5. Tinh chỉnh biên sắc nét bằng OpenCV GrabCut
    bgd_model = np.zeros((1, 65), dtype=np.float64)
    fgd_model = np.zeros((1, 65), dtype=np.float64)
    try:
        if use_mask_init and np.any((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD)) and np.any((gc_mask == cv2.GC_BGD) | (gc_mask == cv2.GC_PR_BGD)):
            cv2.grabCut(work_bgr, gc_mask, None, bgd_model, fgd_model, 5, cv2.GC_INIT_WITH_MASK)
        else:
            mx = max(4, int(round(work_w * 0.06)))
            my = max(4, int(round(work_h * 0.06)))
            rect = (mx, my, max(10, work_w - 2 * mx), max(10, work_h - 2 * my))
            cv2.grabCut(work_bgr, gc_mask, rect, bgd_model, fgd_model, 5, cv2.GC_INIT_WITH_RECT)
        fg_bin = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    except Exception:
        fg_bin = np.where(~connected_bg, 255, 0).astype(np.uint8)

    # Kiểm tra suy biến: nếu GrabCut xóa hết (<2%) hoặc giữ gần hết (>98%), fallback sang connected_bg
    fg_ratio = float(np.count_nonzero(fg_bin)) / float(work_w * work_h)
    if fg_ratio < 0.02 or fg_ratio > 0.985:
        alt = np.where(~connected_bg, 255, 0).astype(np.uint8)
        alt_ratio = float(np.count_nonzero(alt)) / float(work_w * work_h)
        if 0.02 <= alt_ratio <= 0.98:
            fg_bin = alt

    # 6. Lọc nhiễu thành phần rời rạc nhỏ (< 0.3% diện tích ảnh) và làm mịn lỗ hổng siêu nhỏ
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg_bin, connectivity=8)
    if num_labels > 1:
        areas = stats[1:, cv2.CC_STAT_AREA]
        max_area = int(areas.max()) if len(areas) else 0
        min_keep = max(int(work_w * work_h * 0.003), int(max_area * 0.04))
        clean_fg = np.zeros_like(fg_bin)
        for lbl in range(1, num_labels):
            if stats[lbl, cv2.CC_STAT_AREA] >= min_keep:
                clean_fg[labels == lbl] = 255
        if np.count_nonzero(clean_fg) > 0:
            fg_bin = clean_fg

    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    fg_bin = cv2.morphologyEx(fg_bin, cv2.MORPH_CLOSE, k_close, iterations=1)

    # 7. Phóng mặt nạ về độ phân giải gốc & khử răng cưa mượt mép (Anti-aliased Alpha Matting)
    if scale < 1.0:
        alpha_full = cv2.resize(fg_bin, (orig_w, orig_h), interpolation=cv2.INTER_LINEAR)
    else:
        alpha_full = fg_bin.copy()

    # Làm mịn nhẹ biên 1.2px để cắt mượt tự nhiên, không bị gai răng cưa
    feather_k = 3 if max(orig_w, orig_h) < 1200 else 5
    alpha_soft = cv2.GaussianBlur(alpha_full, (feather_k, feather_k), 0.9)
    # Tăng độ dốc nhẹ ở giữa để giữ lõi chủ thể đặc 100% và nền sạch 0%
    alpha_f = np.clip((alpha_soft.astype(np.float32) - 24.0) * (255.0 / (232.0 - 24.0)), 0, 255).astype(np.uint8)

    rgba = np.dstack([orig_arr, alpha_f])
    return Image.fromarray(rgba, mode="RGBA")
