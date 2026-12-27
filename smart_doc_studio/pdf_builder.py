"""Trình tạo file PDF nhiều trang hoàn toàn offline theo bố cục 1, 2, 4, 6 ảnh/trang.

Không phụ thuộc thư viện ngoài ngoài Pillow:
- Hỗ trợ bố cục chính xác: 1, 2, 4, 6 ảnh trên mỗi trang
- Khổ giấy chuẩn: A4, Letter, A5, Legal
- Hướng giấy: Dọc (Portrait) / Ngang (Landscape)
- DPI tùy chọn: 150 / 200 / 300 DPI
- Chế độ khớp ảnh: Vừa khung giữ tỷ lệ (fit) hoặc Lấp đầy ô (fill)
- Tùy chọn tự xoay ảnh để tận dụng tối đa diện tích ô
- Tùy chọn viền mảnh quanh ảnh và đánh số trang
- Có thể render bản xem trước từng trang ngay trong giao diện desktop
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageOps


# Kích thước khổ giấy theo mm (width_mm, height_mm) ở hướng Dọc (Portrait)
PAGE_SIZES_MM: Dict[str, Tuple[float, float]] = {
    "A4": (210.0, 297.0),
    "Letter": (215.9, 279.4),
    "A5": (148.0, 210.0),
    "Legal": (215.9, 355.6),
}

VALID_LAYOUTS = (1, 2, 4, 6)


@dataclass
class PdfExportConfig:
    """Cấu hình xuất PDF nhiều ảnh."""

    images_per_page: int = 1  # 1, 2, 4, hoặc 6
    page_size: str = "A4"  # A4, Letter, A5, Legal
    orientation: str = "portrait"  # "portrait" hoặc "landscape"
    dpi: int = 200  # 150, 200, 300
    margin_mm: float = 10.0  # Lề trang (mm)
    spacing_mm: float = 5.0  # Khoảng cách giữa các ảnh (mm)
    fit_mode: str = "contain"  # "contain" (vừa khung) hoặc "cover" (lấp đầy ô)
    auto_rotate_cell: bool = False  # Tự xoay ảnh 90° nếu khớp hướng ô tốt hơn
    draw_border: bool = False  # Vẽ viền mảnh quanh mỗi ảnh
    show_page_numbers: bool = False  # Đánh số trang cuối trang
    background_color: Tuple[int, int, int] = (255, 255, 255)


def get_grid_dimensions(images_per_page: int, orientation: str) -> Tuple[int, int]:
    """Trả về (số_cột, số_hàng) tương ứng với bố cục 1, 2, 4, 6 ảnh/trang."""
    if images_per_page not in VALID_LAYOUTS:
        raise ValueError(f"Bố cục không hợp lệ: {images_per_page}. Chỉ hỗ trợ {VALID_LAYOUTS}.")

    is_landscape = orientation.lower() == "landscape"
    if images_per_page == 1:
        return (1, 1)
    if images_per_page == 2:
        return (2, 1) if is_landscape else (1, 2)
    if images_per_page == 4:
        return (2, 2)
    # images_per_page == 6
    return (3, 2) if is_landscape else (2, 3)


def get_page_size_px(page_size: str, orientation: str, dpi: int) -> Tuple[int, int]:
    """Tính kích thước trang tính bằng pixel theo khổ giấy, hướng và DPI."""
    if page_size not in PAGE_SIZES_MM:
        raise ValueError(f"Khổ giấy không hợp lệ: {page_size}")

    w_mm, h_mm = PAGE_SIZES_MM[page_size]
    if orientation.lower() == "landscape":
        w_mm, h_mm = h_mm, w_mm

    w_px = int(round(w_mm / 25.4 * dpi))
    h_px = int(round(h_mm / 25.4 * dpi))
    return max(100, w_px), max(100, h_px)


def get_total_pages(image_count: int, images_per_page: int) -> int:
    """Tính tổng số trang PDF sẽ tạo ra."""
    if image_count <= 0:
        return 0
    return int(math.ceil(image_count / max(1, images_per_page)))


def _load_page_number_font(size_px: int) -> ImageFont.ImageFont:
    """Tìm font hệ thống sẵn có trên macOS / Windows / Linux, fallback về font mặc định."""
    candidates = [
        # macOS
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        # Windows
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size_px)
            except OSError:
                continue
    return ImageFont.load_default()


def render_pdf_page(
    page_images: Sequence[Image.Image],
    config: PdfExportConfig,
    page_index: int = 0,
    total_pages: int = 1,
    override_dpi: int | None = None,
) -> Image.Image:
    """Render một trang PDF duy nhất thành ảnh PIL RGB.

    Dùng được cho cả xuất PDF chất lượng cao lẫn xem trước (với override_dpi nhỏ hơn).
    """
    dpi = override_dpi if override_dpi is not None else config.dpi
    page_w, page_h = get_page_size_px(config.page_size, config.orientation, dpi)
    cols, rows = get_grid_dimensions(config.images_per_page, config.orientation)

    margin_px = max(0, int(round(config.margin_mm / 25.4 * dpi)))
    spacing_px = max(0, int(round(config.spacing_mm / 25.4 * dpi)))
    footer_px = int(round(7.0 / 25.4 * dpi)) if config.show_page_numbers else 0

    usable_w = max(20, page_w - 2 * margin_px - (cols - 1) * spacing_px)
    usable_h = max(20, page_h - 2 * margin_px - footer_px - (rows - 1) * spacing_px)

    cell_w = max(10, usable_w // cols)
    cell_h = max(10, usable_h // rows)

    # Căn giữa lưới trên trang để bù phần dư chia nguyên
    grid_w = cols * cell_w + (cols - 1) * spacing_px
    grid_h = rows * cell_h + (rows - 1) * spacing_px
    origin_x = (page_w - grid_w) // 2
    origin_y = margin_px + max(0, (page_h - 2 * margin_px - footer_px - grid_h) // 2)

    canvas = Image.new("RGB", (page_w, page_h), config.background_color)
    draw = ImageDraw.Draw(canvas)
    resample = Image.Resampling.BILINEAR if (override_dpi is not None and override_dpi <= 120) else Image.Resampling.LANCZOS

    max_slots = cols * rows
    for slot_idx, raw_img in enumerate(page_images[:max_slots]):
        row = slot_idx // cols
        col = slot_idx % cols

        cell_x = origin_x + col * (cell_w + spacing_px)
        cell_y = origin_y + row * (cell_h + spacing_px)

        if raw_img.mode == "RGBA":
            bg = Image.new("RGB", raw_img.size, config.background_color)
            bg.paste(raw_img, mask=raw_img.split()[3])
            img = bg
        elif raw_img.mode == "RGB":
            img = raw_img
        else:
            img = raw_img.convert("RGB")
        iw, ih = img.size

        # Tự xoay ảnh 90° nếu hướng ảnh ngược với hướng ô và người dùng bật tùy chọn này
        if config.auto_rotate_cell and iw != ih and cell_w != cell_h:
            img_is_landscape = iw > ih
            cell_is_landscape = cell_w > cell_h
            if img_is_landscape != cell_is_landscape:
                img = img.transpose(Image.Transpose.ROTATE_270)
                iw, ih = img.size

        if config.fit_mode == "cover":
            fitted = ImageOps.fit(
                img,
                (cell_w, cell_h),
                method=resample,
                centering=(0.5, 0.5),
            )
            paste_x, paste_y = cell_x, cell_y
            paste_w, paste_h = cell_w, cell_h
        else:
            # Contain: giữ nguyên toàn bộ nội dung và căn giữa trong ô
            scale = min(cell_w / max(1, iw), cell_h / max(1, ih))
            paste_w = max(1, int(round(iw * scale)))
            paste_h = max(1, int(round(ih * scale)))
            fitted = img.resize((paste_w, paste_h), resample)
            paste_x = cell_x + (cell_w - paste_w) // 2
            paste_y = cell_y + (cell_h - paste_h) // 2

        canvas.paste(fitted, (paste_x, paste_y))

        if config.draw_border:
            border_w = max(1, int(round(dpi / 150.0)))
            draw.rectangle(
                [paste_x, paste_y, paste_x + paste_w - 1, paste_y + paste_h - 1],
                outline=(180, 185, 195),
                width=border_w,
            )

    if config.show_page_numbers:
        label = f"{page_index + 1} / {max(1, total_pages)}"
        font_size = max(10, int(round(3.4 / 25.4 * dpi)))
        font = _load_page_number_font(font_size)
        bbox = draw.textbbox((0, 0), label, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        tx = (page_w - text_w) // 2
        ty = page_h - margin_px - text_h - max(2, int(round(1.0 / 25.4 * dpi)))
        draw.text((tx, ty), label, fill=(100, 105, 115), font=font)

    return canvas


def build_pdf_pages(
    images: Sequence[Image.Image],
    config: PdfExportConfig,
    override_dpi: int | None = None,
) -> List[Image.Image]:
    """Tạo danh sách tất cả các trang ảnh cho file PDF."""
    if not images:
        return []

    per_page = config.images_per_page
    total_pages = get_total_pages(len(images), per_page)
    pages: List[Image.Image] = []

    for page_idx in range(total_pages):
        start = page_idx * per_page
        chunk = images[start : start + per_page]
        pages.append(
            render_pdf_page(
                chunk,
                config=config,
                page_index=page_idx,
                total_pages=total_pages,
                override_dpi=override_dpi,
            )
        )
    return pages


def export_images_to_pdf(
    images: Sequence[Image.Image],
    output_path: str,
    config: PdfExportConfig,
) -> str:
    """Ghép danh sách ảnh và xuất thành file PDF hoàn toàn offline.

    Args:
        images: Danh sách ảnh PIL theo thứ tự muốn xuất.
        output_path: Đường dẫn file PDF đầu ra.
        config: Cấu hình bố cục (1, 2, 4, 6 ảnh/trang, khổ giấy, DPI, ...).

    Returns:
        Đường dẫn file PDF đã lưu.
    """
    if not images:
        raise ValueError("Danh sách ảnh trống, không thể xuất PDF.")

    if not output_path.lower().endswith(".pdf"):
        output_path = f"{output_path}.pdf"

    out_dir = os.path.dirname(os.path.abspath(output_path))
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    pages = build_pdf_pages(images, config=config)
    first_page, rest_pages = pages[0], pages[1:]

    first_page.save(
        output_path,
        format="PDF",
        resolution=float(config.dpi),
        save_all=True,
        append_images=rest_pages,
    )
    return output_path
