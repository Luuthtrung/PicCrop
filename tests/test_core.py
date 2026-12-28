"""Bộ kiểm thử tự động cho SmartDoc Studio (Google Photos 4-corner crop, Image Engine, PDF 1/2/4/6, Offline Web API)."""

from __future__ import annotations

import base64
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import unittest.mock
import urllib.request

import cv2
import numpy as np
from PIL import Image, ImageDraw

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from smart_doc_studio.ai_crop import (
    AICropConfig,
    parse_ai_corner_response,
    refine_ai_quad_with_cv,
)
from smart_doc_studio.models import ImageDocument
from smart_doc_studio.pdf_builder import (
    PdfExportConfig,
    build_pdf_pages,
    export_images_to_pdf,
    get_grid_dimensions,
    get_total_pages,
)
from smart_doc_studio.processor import (
    adjust_image,
    apply_document_mode,
    auto_crop_borders,
    auto_crop_document,
    auto_crop_smart,
    auto_deskew,
    auto_orient_document,
    auto_tune,
    crop_rect,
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
from smart_doc_studio.server import create_server


def _make_sample_document_image(width: int = 400, height: int = 560) -> Image.Image:
    """Tạo ảnh tài liệu mẫu có nền hơi ngả bóng, dòng chữ và con dấu đỏ."""
    y_grad = np.linspace(215, 245, height, dtype=np.float32)[:, None]
    x_grad = np.linspace(0.92, 1.0, width, dtype=np.float32)[None, :]
    bg = np.clip(y_grad * x_grad, 0, 255).astype(np.uint8)
    rgb = np.stack([bg, np.clip(bg - 4, 0, 255), np.clip(bg - 10, 0, 255)], axis=2)
    img = Image.fromarray(rgb, mode="RGB")
    draw = ImageDraw.Draw(img)
    for row_y in range(50, height - 50, 34):
        draw.rectangle([40, row_y, width - 40, row_y + 8], fill=(30, 30, 35))
    draw.ellipse([width - 130, height - 130, width - 50, height - 50], outline=(200, 30, 30), width=5)
    return img


class TestGooglePhotosDocumentCrop(unittest.TestCase):
    def test_detect_tilted_paper_on_dark_desk(self) -> None:
        bgr = np.full((700, 600, 3), (38, 42, 48), dtype=np.uint8)
        quad = np.array([[105, 85], [495, 115], [515, 615], [80, 585]], dtype=np.int32)
        cv2.fillConvexPoly(bgr, quad, (245, 244, 240))
        for y in range(170, 540, 38):
            cv2.line(bgr, (145, y), (455, y + 10), (35, 35, 38), 6)

        pil_img = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        detected, conf, _ = detect_document_corners(pil_img)
        self.assertIsNotNone(detected)
        self.assertGreater(conf, 0.45)

        warped = warp_quad(pil_img, detected)
        self.assertGreater(warped.width, 330)
        self.assertLess(warped.width, 460)
        self.assertGreater(warped.height, 430)
        self.assertLess(warped.height, 560)

    def test_detect_white_paper_on_light_beige_wooden_desk(self) -> None:
        """Tình huống khó thực tế: giấy trắng đặt trên bàn gỗ sáng màu có vân (độ sáng gần giống nhau)."""
        w, h = 560, 720
        rng = np.random.default_rng(11)
        y_idx = np.arange(h)[:, None]
        grain = (8.0 * np.sin(y_idx * 0.22)).astype(np.float32)
        # Nền bàn gỗ vàng sáng (RGB ~ 215, 185, 140 — sáng gần bằng giấy nhưng khác sắc độ!)
        desk = np.zeros((h, w, 3), dtype=np.float32)
        desk[:, :, 0] = 212 + grain + rng.normal(0, 4, (h, w))
        desk[:, :, 1] = 182 + grain * 0.8 + rng.normal(0, 4, (h, w))
        desk[:, :, 2] = 136 + grain * 0.6 + rng.normal(0, 4, (h, w))
        bgr = cv2.cvtColor(np.clip(desk, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR)

        quad = np.array([[90, 95], [470, 110], [485, 620], [75, 605]], dtype=np.int32)
        cv2.fillConvexPoly(bgr, quad, (244, 245, 246))
        # Vẽ bảng & chữ bên trong tờ giấy
        cv2.rectangle(bgr, (140, 200), (420, 480), (40, 40, 40), 3)
        for y in range(230, 460, 35):
            cv2.line(bgr, (155, y), (405, y), (50, 50, 50), 4)

        pil_img = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        detected, conf, _ = detect_document_corners(pil_img)
        self.assertIsNotNone(detected)
        self.assertGreater(conf, 0.36)

        warped, mode, _ = auto_crop_smart(pil_img)
        self.assertIn(mode, ("perspective", "borders"))
        self.assertLess(warped.width, 460)
        self.assertGreater(warped.width, 320)
        self.assertLess(warped.height, 580)
        self.assertGreater(warped.height, 440)

    def test_detect_cluttered_shadow_dark_card_and_anti_false_crop(self) -> None:
        """Kiểm tra 4 tình huống thực tế khó: bàn lộn xộn, bóng đổ chéo, thẻ tối trên bàn trắng, và ảnh đã crop sẵn."""
        W, H = 640, 820
        rng = np.random.default_rng(99)
        y_i = np.arange(H)[:, None]
        grain = (7.0 * np.sin(y_i * 0.2)).astype(np.float32)
        base_wood = np.zeros((H, W, 3), dtype=np.float32)
        base_wood[:, :, 2] = 210 + grain + rng.normal(0, 4, (H, W))
        base_wood[:, :, 1] = 185 + grain * 0.8 + rng.normal(0, 4, (H, W))
        base_wood[:, :, 0] = 148 + grain * 0.6 + rng.normal(0, 4, (H, W))
        wood_u8 = np.clip(base_wood, 0, 255).astype(np.uint8)

        def paste_doc(bg_bgr: np.ndarray, quad: np.ndarray, dark: bool = False) -> Image.Image:
            pw, ph = 420, 580
            if dark:
                page = np.full((ph, pw, 3), (95, 65, 35), dtype=np.uint8)
                cv2.rectangle(page, (25, 25), (pw - 25, 95), (140, 100, 50), -1)
            else:
                page = np.full((ph, pw, 3), (244, 246, 248), dtype=np.uint8)
                cv2.rectangle(page, (30, 35), (pw - 30, 105), (45, 52, 68), -1)
                cv2.rectangle(page, (35, 140), (pw - 35, 430), (25, 25, 28), 4)
                for yy in range(180, 420, 45):
                    cv2.line(page, (35, yy), (pw - 35, yy), (35, 35, 38), 3)
            src = np.array([[0, 0], [pw - 1, 0], [pw - 1, ph - 1], [0, ph - 1]], dtype=np.float32)
            M = cv2.getPerspectiveTransform(src, quad.astype(np.float32))
            warped = cv2.warpPerspective(page, M, (W, H))
            mask = np.zeros((H, W), dtype=np.uint8)
            cv2.fillConvexPoly(mask, np.round(quad).astype(np.int32), 255)
            out = bg_bgr.copy()
            out[mask > 0] = warped[mask > 0]
            return Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))

        def quad_iou(q1: np.ndarray, q2: np.ndarray) -> float:
            m1 = np.zeros((H, W), dtype=np.uint8)
            m2 = np.zeros((H, W), dtype=np.uint8)
            cv2.fillConvexPoly(m1, np.round(q1).astype(np.int32), 255)
            cv2.fillConvexPoly(m2, np.round(q2).astype(np.int32), 255)
            return float(np.count_nonzero((m1 > 0) & (m2 > 0))) / max(1, int(np.count_nonzero((m1 > 0) | (m2 > 0))))

        # 1. Bàn lộn xộn (cạnh laptop + bút đỏ + cốc)
        cluttered = wood_u8.copy()
        cv2.rectangle(cluttered, (0, 0), (W, 55), (38, 40, 44), -1)
        cv2.rectangle(cluttered, (595, 150), (620, 650), (30, 50, 160), -1)
        cv2.circle(cluttered, (35, 760), 50, (70, 75, 80), -1)
        q_clutter = np.array([[100, 120], [535, 128], [548, 700], [92, 688]], dtype=np.float32)
        pred_c, _, _ = detect_document_corners(paste_doc(cluttered, q_clutter))
        self.assertIsNotNone(pred_c)
        self.assertGreater(quad_iou(pred_c, q_clutter), 0.94)

        # 2. Bóng đổ chéo đậm cắt ngang nửa tờ giấy
        q_sh = np.array([[90, 95], [540, 110], [555, 715], [85, 700]], dtype=np.float32)
        sh_img = paste_doc(wood_u8, q_sh)
        sh_arr = np.array(sh_img)
        yy, xx = np.mgrid[0:H, 0:W]
        sh_arr[(xx + yy * 0.65) > (W * 0.72)] = (sh_arr[(xx + yy * 0.65) > (W * 0.72)] * 0.62).astype(np.uint8)
        pred_sh, _, _ = detect_document_corners(Image.fromarray(sh_arr))
        self.assertIsNotNone(pred_sh)
        self.assertGreater(quad_iou(pred_sh, q_sh), 0.94)

        # 3. Thẻ/bìa tối màu đặt trên bàn trắng
        white_desk = np.full((H, W, 3), (236, 238, 240), dtype=np.uint8)
        q_dark = np.array([[110, 200], [535, 185], [550, 540], [100, 555]], dtype=np.float32)
        pred_d, _, _ = detect_document_corners(paste_doc(white_desk, q_dark, dark=True))
        self.assertIsNotNone(pred_d)
        self.assertGreater(quad_iou(pred_d, q_dark), 0.94)

        # 4. Ảnh đã crop sát sẵn có bảng đen bên trong -> KHÔNG được cắt nhầm vào bảng đen
        cropped_page = np.full((H, W, 3), (244, 246, 248), dtype=np.uint8)
        cv2.rectangle(cropped_page, (50, 55), (W - 50, 145), (45, 52, 68), -1)
        cv2.rectangle(cropped_page, (55, 185), (W - 55, 620), (25, 25, 28), 5)
        for yy in range(240, 610, 55):
            cv2.line(cropped_page, (55, yy), (W - 55, yy), (35, 35, 38), 3)
        pred_none, _, _ = detect_document_corners(Image.fromarray(cv2.cvtColor(cropped_page, cv2.COLOR_BGR2RGB)))
        self.assertIsNone(pred_none)

        # 5. Biểu mẫu có bảng dày đặc nhiều dòng kẻ bên trong đặt trên bàn 2 tông màu (laptop đen + gỗ sáng)
        two_tone = wood_u8.copy()
        two_tone[:240, :] = (42, 46, 54)  # Nửa trên tối như bàn phím/màn hình
        dense_form = np.full((580, 420, 3), (245, 246, 248), dtype=np.uint8)
        cv2.rectangle(dense_form, (28, 60), (392, 520), (20, 20, 22), 4)
        for yy in range(90, 515, 26):
            cv2.line(dense_form, (28, yy), (392, yy), (30, 30, 34), 2)
        for xx in range(110, 360, 80):
            cv2.line(dense_form, (xx, 60), (xx, 520), (30, 30, 34), 2)
        q_form = np.array([[96, 108], [542, 120], [556, 712], [86, 698]], dtype=np.float32)
        src_f = np.array([[0, 0], [419, 0], [419, 579], [0, 579]], dtype=np.float32)
        Mf = cv2.getPerspectiveTransform(src_f, q_form)
        wf = cv2.warpPerspective(dense_form, Mf, (W, H))
        mf = np.zeros((H, W), dtype=np.uint8)
        cv2.fillConvexPoly(mf, np.round(q_form).astype(np.int32), 255)
        form_scene = two_tone.copy()
        form_scene[mf > 0] = wf[mf > 0]
        pred_f, _, _ = detect_document_corners(Image.fromarray(cv2.cvtColor(form_scene, cv2.COLOR_BGR2RGB)))
        self.assertIsNotNone(pred_f)
        self.assertGreater(quad_iou(pred_f, q_form), 0.94)

        # 6. Chụp nghiêng phối cảnh mạnh bằng điện thoại (cạnh trên hẹp hơn nhiều so với cạnh dưới)
        q_steep = np.array([[155, 130], [485, 138], [580, 710], [60, 700]], dtype=np.float32)
        steep_img = paste_doc(wood_u8, q_steep)
        pred_s, _, _ = detect_document_corners(steep_img)
        self.assertIsNotNone(pred_s)
        self.assertGreater(quad_iou(pred_s, q_steep), 0.93)
        warped_s = warp_quad(steep_img, pred_s)
        self.assertGreater(warped_s.height, warped_s.width * 1.15)

        # 7. Giấy trắng đặt trên bàn xám sáng độ tương phản thấp
        light_gray_desk = np.full((H, W, 3), (218, 220, 224), dtype=np.uint8)
        q_lowc = np.array([[95, 100], [540, 112], [550, 715], [88, 702]], dtype=np.float32)
        pred_lc, _, _ = detect_document_corners(paste_doc(light_gray_desk, q_lowc))
        self.assertIsNotNone(pred_lc)
        self.assertGreater(quad_iou(pred_lc, q_lowc), 0.93)

    def test_auto_crop_black_borders_and_scanner_rim(self) -> None:
        inner = _make_sample_document_image(260, 340)
        canvas = Image.new("RGB", (380, 460), (14, 14, 14))
        canvas.paste(inner, (60, 60))

        cropped, box = auto_crop_borders(canvas, tolerance=24, padding=4)
        self.assertLess(cropped.width, 300)
        self.assertLess(cropped.height, 380)
        self.assertGreater(box[0], 40)

        # Kiểm tra nền gradient + vạch đen 2px sát mép máy scan
        w, h = 440, 560
        rng = np.random.default_rng(42)
        grad_x = np.linspace(215, 250, w, dtype=np.float32)[None, :]
        bg = np.clip(np.repeat(grad_x, h, axis=0) + rng.normal(0, 2.5, (h, w)), 0, 255).astype(np.uint8)
        arr = np.stack([bg, bg, bg], axis=2)
        arr[:2, :, :] = 15
        arr[-2:, :, :] = 15
        arr[:, :2, :] = 15
        arr[:, -2:, :] = 15
        scan_img = Image.fromarray(arr, mode="RGB")
        draw = ImageDraw.Draw(scan_img)
        for y in range(80, h - 80, 28):
            draw.rectangle([75, y, w - 75, y + 8], fill=(25, 25, 30))

        scan_crop, sbox = auto_crop_borders(scan_img, tolerance=24, padding=4)
        self.assertLess(scan_crop.width, 340)
        self.assertLess(scan_crop.height, 440)
        self.assertGreater(sbox[0], 50)


class TestImageProcessor(unittest.TestCase):
    def test_rotate_flip_deskew_and_crop_rect(self) -> None:
        img = Image.new("RGB", (120, 80), (255, 255, 255))
        img.putpixel((5, 5), (255, 0, 0))

        cw = rotate_90_cw(img)
        self.assertEqual(cw.size, (80, 120))
        self.assertEqual(cw.getpixel((74, 5)), (255, 0, 0))
        self.assertEqual(rotate_90_ccw(cw).getpixel((5, 5)), (255, 0, 0))
        self.assertEqual(rotate_180(img).getpixel((114, 74)), (255, 0, 0))
        self.assertEqual(flip_horizontal(img).getpixel((114, 5)), (255, 0, 0))
        self.assertEqual(flip_vertical(img).getpixel((5, 74)), (255, 0, 0))
        self.assertEqual(crop_rect(img, (10, 10, 90, 60)).size, (80, 50))

        doc = _make_sample_document_image(420, 520)
        tilted = rotate_angle(doc, -6.5, fill_color=(240, 240, 240), expand=True)
        deskewed, angle = auto_deskew(tilted)
        self.assertIsInstance(deskewed, Image.Image)
        self.assertGreater(abs(angle), 2.0)

    def test_auto_orient_document_90_180_270(self) -> None:
        """Kiểm tra tự động nhận diện & xoay đúng chiều cho tài liệu bị xoay 90°, 180°, 270°."""
        w, h = 420, 580
        doc = Image.new("RGB", (w, h), (250, 250, 250))
        draw = ImageDraw.Draw(doc)
        # Vẽ văn bản canh lề trái rõ ràng (mép trái thẳng, mép phải so le, phần dưới trống)
        lengths = [290, 250, 310, 175, 285, 220, 300, 140, 260, 195]
        y = 55
        for ln in lengths:
            draw.rectangle([50, y, 50 + ln, y + 11], fill=(22, 22, 26))
            y += 32

        # 0° (đã đúng chiều) -> không xoay
        _, deg0, _ = auto_orient_document(doc, deskew=False)
        self.assertEqual(deg0, 0)

        # Ảnh bị xoay ngược chiều kim đồng hồ 90° -> cần xoay +90° CW về đúng chiều
        rot_ccw = rotate_90_ccw(doc)
        fixed_cw, deg_cw, _ = auto_orient_document(rot_ccw, deskew=False)
        self.assertEqual(deg_cw, 90)
        self.assertEqual(fixed_cw.size, doc.size)

        # Ảnh bị xoay thuận chiều kim đồng hồ 90° -> cần xoay 270° CW (90° CCW) về đúng chiều
        rot_cw = rotate_90_cw(doc)
        fixed_ccw, deg_ccw, _ = auto_orient_document(rot_cw, deskew=False)
        self.assertEqual(deg_ccw, 270)
        self.assertEqual(fixed_ccw.size, doc.size)

        # Ảnh bị lộn ngược 180° -> cần xoay 180° về đúng chiều
        rot_180 = rotate_180(doc)
        fixed_180, deg_180, _ = auto_orient_document(rot_180, deskew=False)
        self.assertEqual(deg_180, 180)
        self.assertEqual(fixed_180.size, doc.size)

    def test_auto_tune_document_modes_and_save_formats(self) -> None:
        arr = np.full((200, 200, 3), (125, 118, 95), dtype=np.uint8)
        arr[40:160, 40:160] = (165, 158, 130)
        arr[70:130, 70:130] = (85, 80, 68)
        dim_img = Image.fromarray(arr, mode="RGB")

        tuned = auto_tune(dim_img, strength=1.0)
        self.assertGreater(np.array(tuned).std(), np.array(dim_img).std() * 1.3)
        self.assertEqual(adjust_image(dim_img, 1.2, 1.2, 1.2, 1.1).size, dim_img.size)

        doc = _make_sample_document_image(340, 440)
        for mode in ("magic_color", "grayscale", "bw", "high_contrast"):
            out = apply_document_mode(doc, mode=mode)
            self.assertEqual(out.size, doc.size)
        bw = apply_document_mode(doc, mode="bw")
        bw_arr = np.array(bw)
        # B&W chất lượng cao (Sauvola + khử răng cưa viền chữ): nền trắng tinh (255), mực đen sâu (0)
        self.assertEqual(int(bw_arr.min()), 0)
        self.assertEqual(int(bw_arr.max()), 255)
        pure_ratio = float(((bw_arr == 0) | (bw_arr == 255)).mean())
        self.assertGreater(pure_ratio, 0.85)

        # Kiểm thử thực chiến CamScanner/Notes: bóng đổ chéo nặng + đèn vàng + con dấu đỏ + chữ ký xanh + khối đen đặc
        h_s, w_s = 600, 460
        yy, xx = np.mgrid[0:h_s, 0:w_s].astype(np.float32)
        shadow = 1.0 - 0.55 * (0.6 * (xx / w_s) + 0.4 * (yy / h_s))  # giảm sáng mạnh xuống ~45% ở góc dưới phải
        paper = np.zeros((h_s, w_s, 3), dtype=np.float32)
        paper[:, :, 0] = 242.0 * shadow  # R ấm đèn vàng
        paper[:, :, 1] = 228.0 * shadow  # G
        paper[:, :, 2] = 196.0 * shadow  # B thấp hơn (ám vàng mạnh)
        # Thêm nhiễu hạt cảm biến nhẹ
        rng = np.random.default_rng(42)
        paper = np.clip(paper + rng.normal(0, 3.0, paper.shape), 0, 255)
        # Chữ đen trong cả vùng sáng và vùng bóng tối
        paper[80:92, 60:380] *= 0.18
        paper[470:482, 60:380] *= 0.18
        # Con dấu đỏ ở góc dưới phải (trong vùng bóng tối!)
        cy, cx = 360, 320
        ring = ((yy - cy) ** 2 + (xx - cx) ** 2)
        stamp_mask = (ring <= 42 ** 2) & (ring >= 26 ** 2)
        paper[stamp_mask, 0] = 205.0 * shadow[stamp_mask]
        paper[stamp_mask, 1] = 35.0 * shadow[stamp_mask]
        paper[stamp_mask, 2] = 35.0 * shadow[stamp_mask]
        # Khối logo đen đặc
        paper[180:250, 60:130] *= 0.12
        stress_img = Image.fromarray(paper.astype(np.uint8), mode="RGB")

        mc = np.array(apply_document_mode(stress_img, mode="magic_color"))
        # Nền giấy cả góc sáng (trên trái) lẫn góc bóng nặng (dưới phải) đều phải trắng đều >= 245 và hết ám vàng
        tl_bg = mc[15:45, 15:45].mean(axis=(0, 1))
        br_bg = mc[540:575, 400:440].mean(axis=(0, 1))
        self.assertGreater(float(tl_bg.min()), 245.0)
        self.assertGreater(float(br_bg.min()), 242.0)
        self.assertLess(abs(float(br_bg[0]) - float(br_bg[2])), 8.0)
        # Con dấu đỏ phải giữ được sắc đỏ rõ rệt (R vượt trội so với G/B)
        stamp_rgb = mc[stamp_mask].mean(axis=0)
        self.assertGreater(float(stamp_rgb[0]) - float(stamp_rgb[1]), 80.0)
        # Chữ trong vùng bóng tối phải đen sắc nét (< 80)
        self.assertLess(float(mc[473:479, 80:360].mean()), 80.0)

        gs = np.array(apply_document_mode(stress_img, mode="grayscale"))
        self.assertGreater(float(gs[540:575, 400:440].mean()), 242.0)
        self.assertLess(float(gs[stamp_mask].mean()), 145.0)  # Con dấu đỏ vẫn rõ nét ở chế độ Xám sạch

        bw_s = np.array(apply_document_mode(stress_img, mode="bw"))
        self.assertGreater(float(bw_s[540:575, 400:440].mean()), 252.0)  # Vùng giấy trống sạch bóng không đốm đen
        self.assertLess(float(bw_s[473:479, 80:360].mean()), 45.0)  # Chữ trong bóng tối đen đậm
        self.assertLess(float(bw_s[195:235, 75:115].mean()), 40.0)  # Khối logo đen đặc không bị rỗng ruột
        self.assertLess(float(bw_s[stamp_mask].mean()), 120.0)  # Con dấu đỏ vẫn hiện rõ ở chế độ Đen trắng

        with tempfile.TemporaryDirectory() as tmpdir:
            for ext in (".png", ".jpg", ".jfif", ".webp", ".bmp", ".tiff", ".gif", ".jp2", ".tga", ".ppm"):
                path = os.path.join(tmpdir, f"sample{ext}")
                saved = save_image(doc, path, quality=90)
                self.assertEqual(load_image(saved).size, doc.size)


class TestPdfBuilder(unittest.TestCase):
    def test_export_layouts_1_2_4_6(self) -> None:
        self.assertEqual(get_grid_dimensions(1, "portrait"), (1, 1))
        self.assertEqual(get_grid_dimensions(2, "landscape"), (2, 1))
        self.assertEqual(get_grid_dimensions(4, "portrait"), (2, 2))
        self.assertEqual(get_grid_dimensions(6, "landscape"), (3, 2))

        colors = [
            (220, 70, 70), (70, 180, 90), (70, 120, 220),
            (220, 180, 60), (170, 80, 200), (60, 190, 190), (230, 130, 60),
        ]
        images = [Image.new("RGB", (300, 420), c) for c in colors]
        expected_pages = {1: 7, 2: 4, 4: 2, 6: 2}

        with tempfile.TemporaryDirectory() as tmpdir:
            for layout, exp_pages in expected_pages.items():
                self.assertEqual(get_total_pages(len(images), layout), exp_pages)
                cfg = PdfExportConfig(
                    images_per_page=layout,
                    page_size="A4",
                    orientation="portrait" if layout in (1, 4) else "landscape",
                    dpi=150,
                    draw_border=True,
                    show_page_numbers=True,
                )
                self.assertEqual(len(build_pdf_pages(images, cfg, override_dpi=96)), exp_pages)
                out_pdf = os.path.join(tmpdir, f"out_{layout}.pdf")
                saved = export_images_to_pdf(images, out_pdf, cfg)
                with open(saved, "rb") as f:
                    raw = f.read()
                self.assertTrue(raw.startswith(b"%PDF-"))
                self.assertEqual(len(re.findall(rb"/Type\s*/Page\b(?!s)", raw)), exp_pages)


class TestOfflineDesktopServerAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.server, self.state = create_server(port=0)
        # Cô lập test khỏi file cấu hình AI cá nhân của người dùng để không gọi mạng thật khi test
        self.state.ai_config.enabled = False
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _get(self, path: str) -> bytes:
        with self.opener.open(f"{self.base}{path}") as resp:
            self.assertEqual(resp.status, 200)
            return resp.read()

    def _post_json(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(
            f"{self.base}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.opener.open(req) as resp:
            self.assertEqual(resp.status, 200)
            return json.loads(resp.read().decode("utf-8"))

    def test_static_assets_and_full_workflow(self) -> None:
        # Kiểm tra HTML/CSS/JS PicCrop phục vụ cục bộ
        self.assertIn(b"PicCrop", self._get("/"))
        self.assertIn(b"backdrop-filter", self._get("/styles.css"))
        self.assertIn(b"drawQuadCanvas", self._get("/app.js"))

        # Upload ảnh có viền đen -> mặc định KHÔNG tự động cắt khi mở; bấm "Crop tự động các hình đã chọn" mới cắt
        inner = _make_sample_document_image(240, 320)
        bordered = Image.new("RGB", (360, 440), (15, 15, 15))
        bordered.paste(inner, (60, 60))
        buf = io.BytesIO()
        bordered.save(buf, format="PNG")
        data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

        st = self._post_json("/api/upload", {"files": [{"name": "scan1.png", "dataUrl": data_url}], "replace": True})
        self.assertEqual(len(st["documents"]), 1)
        doc = st["documents"][0]
        self.assertFalse(doc["autoCropped"])
        self.assertEqual(doc["width"], 360)
        self.assertFalse(doc["dirty"])

        # Gọi chức năng "Crop tự động các hình đã chọn"
        cropped_st = self._post_json(
            "/api/edit",
            {"op": "auto_crop_smart", "fromOriginal": True, "targetIds": [doc["id"]]},
        )
        doc = cropped_st["documents"][0]
        self.assertTrue(doc["autoCropped"])
        self.assertLess(doc["width"], 300)
        self.assertTrue(doc["canUndo"])

        # Kiểm tra Google Photos 4-corner detect & apply warp
        det = self._post_json("/api/detect-corners", {"source": "original"})
        self.assertEqual(len(det["quad"]), 4)
        warped_st = self._post_json("/api/apply-quad-crop", {"source": "original", "quad": det["quad"]})
        self.assertEqual(len(warped_st["documents"]), 1)

        # Kiểm tra các thao tác xoay, lật, bật/tắt tối ưu ảnh tự động, bật/chuyển/hủy chế độ tài liệu, undo/redo
        for op_payload in (
            {"op": "rotate_cw"},
            {"op": "flip_h"},
        ):
            res = self._post_json("/api/edit", op_payload)
            self.assertEqual(len(res["documents"]), 1)

        # Kiểm tra nút Tối ưu ảnh tự động (bấm 1 lần bật, bấm thêm lần nữa hủy)
        res_tune_on = self._post_json("/api/edit", {"op": "auto_tune"})
        self.assertTrue(res_tune_on["documents"][0]["autoTuned"])
        res_tune_off = self._post_json("/api/edit", {"op": "auto_tune"})
        self.assertFalse(res_tune_off["documents"][0]["autoTuned"])
        res_tune_undo = self._post_json("/api/edit", {"op": "undo"})
        self.assertTrue(res_tune_undo["documents"][0]["autoTuned"])
        # Bật cả chế độ tài liệu song song với tối ưu tự động rồi hủy tối ưu vẫn giữ chế độ tài liệu
        res_both = self._post_json("/api/edit", {"op": "doc_mode", "mode": "magic_color"})
        self.assertTrue(res_both["documents"][0]["autoTuned"])
        self.assertEqual(res_both["documents"][0]["activeDocMode"], "magic_color")
        res_off_tune_only = self._post_json("/api/edit", {"op": "auto_tune"})
        self.assertFalse(res_off_tune_only["documents"][0]["autoTuned"])
        self.assertEqual(res_off_tune_only["documents"][0]["activeDocMode"], "magic_color")
        # Hủy chế độ tài liệu để trở về trạng thái sạch cho kiểm thử tiếp theo
        res_off_doc = self._post_json("/api/edit", {"op": "doc_mode", "mode": "magic_color"})
        self.assertIsNone(res_off_doc["documents"][0]["activeDocMode"])

        # Khôi phục ảnh gốc -> bỏ đánh dấu đã chỉnh sửa (dirty = False); Undo lại -> dirty = True; Redo -> dirty = False
        res_reset = self._post_json("/api/edit", {"op": "reset"})
        self.assertFalse(res_reset["documents"][0]["dirty"])
        res_undo_reset = self._post_json("/api/edit", {"op": "undo"})
        self.assertTrue(res_undo_reset["documents"][0]["dirty"])
        res_redo_reset = self._post_json("/api/edit", {"op": "redo"})
        self.assertFalse(res_redo_reset["documents"][0]["dirty"])

        # Kiểm tra bật rồi tắt Tối ưu ảnh tự động trên ảnh gốc -> tự nhận diện về lại đúng ảnh gốc (dirty = False)
        res_t1 = self._post_json("/api/edit", {"op": "auto_tune"})
        self.assertTrue(res_t1["documents"][0]["dirty"])
        res_t2 = self._post_json("/api/edit", {"op": "auto_tune"})
        self.assertFalse(res_t2["documents"][0]["dirty"])
        # Lật ngang 2 lần -> quay lại đúng ảnh gốc (dirty = False)
        self.assertTrue(self._post_json("/api/edit", {"op": "flip_h"})["documents"][0]["dirty"])
        self.assertFalse(self._post_json("/api/edit", {"op": "flip_h"})["documents"][0]["dirty"])
        # Undo lại lần lật 2 -> dirty = True; Redo -> dirty = False
        self.assertTrue(self._post_json("/api/edit", {"op": "undo"})["documents"][0]["dirty"])
        self.assertFalse(self._post_json("/api/edit", {"op": "redo"})["documents"][0]["dirty"])
        # Khôi phục lại bước trước khi reset để chuỗi kiểm thử tiếp theo giữ nguyên trạng thái
        self._post_json("/api/edit", {"op": "rotate_cw"})

        # Kiểm tra bật/chuyển/tắt chế độ tài liệu (bấm 1 lần chọn, bấm lại lần nữa hủy về ảnh trước đó)
        pre_doc_bytes = self._get(f"/api/image/{doc['id']}/current?max=400")
        res_on = self._post_json("/api/edit", {"op": "doc_mode", "mode": "magic_color"})
        self.assertEqual(res_on["documents"][0]["activeDocMode"], "magic_color")
        magic_bytes = self._get(f"/api/image/{doc['id']}/current?max=400")
        self.assertNotEqual(magic_bytes, pre_doc_bytes)

        # Chuyển sang chế độ Xám sạch
        res_gray = self._post_json("/api/edit", {"op": "doc_mode", "mode": "grayscale"})
        self.assertEqual(res_gray["documents"][0]["activeDocMode"], "grayscale")

        # Xoay 90° khi đang bật chế độ tài liệu -> vẫn giữ trạng thái activeDocMode
        res_rot_doc = self._post_json("/api/edit", {"op": "rotate_cw"})
        self.assertEqual(res_rot_doc["documents"][0]["activeDocMode"], "grayscale")

        # Bấm lại Xám sạch lần nữa -> hủy chế độ tài liệu, giữ nguyên chiều vừa xoay
        res_off = self._post_json("/api/edit", {"op": "doc_mode", "mode": "grayscale"})
        self.assertIsNone(res_off["documents"][0]["activeDocMode"])
        self.assertEqual(res_off["documents"][0]["width"], res_rot_doc["documents"][0]["width"])
        self.assertEqual(res_off["documents"][0]["height"], res_rot_doc["documents"][0]["height"])

        # Undo -> khôi phục lại activeDocMode = "grayscale"; Redo -> lại hủy về None
        res_undo = self._post_json("/api/edit", {"op": "undo"})
        self.assertEqual(res_undo["documents"][0]["activeDocMode"], "grayscale")
        res_redo = self._post_json("/api/edit", {"op": "redo"})
        self.assertIsNone(res_redo["documents"][0]["activeDocMode"])

        # Kiểm tra xem trước & chuẩn bị in (Print to ...) 4 ảnh/trang
        prev = self._post_json("/api/pdf/preview", {"imagesPerPage": 4, "pageSize": "A4", "orientation": "portrait"})
        self.assertEqual(prev["totalPages"], 1)
        self.assertTrue(prev["imageDataUrl"].startswith("data:image/jpeg;base64,"))

        prep = self._post_json("/api/pdf/prepare-print", {"imagesPerPage": 4, "pageSize": "A4", "orientation": "portrait", "dpi": 120})
        self.assertEqual(prep["pageCount"], 1)
        self.assertTrue(os.path.isfile(prep["pdfPath"]))
        self.assertIn(b"print-page", self._get(prep["printViewUrl"]))
        page_jpg = self._get(f"/api/pdf/print-page/{prep['printToken']}/0")
        self.assertTrue(page_jpg.startswith(b"\xff\xd8"))

        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = os.path.join(tmpdir, "api_export.pdf")
            exp = self._post_json("/api/pdf/export", {"imagesPerPage": 4, "dpi": 150, "outputPath": pdf_path})
            self.assertEqual(exp["exportedPath"], pdf_path)
            self.assertTrue(os.path.exists(pdf_path))

            # Kiểm tra /api/open-paths (mở cả thư mục / nhiều file), sửa nhiều ảnh (targetIds) & xóa nhiều ảnh (/api/remove-many)
            folder = os.path.join(tmpdir, "batch_dir")
            os.makedirs(folder, exist_ok=True)
            _make_sample_document_image(200, 260).save(os.path.join(folder, "a.png"))
            _make_sample_document_image(200, 260).save(os.path.join(folder, "b.jpg"))
            _make_sample_document_image(200, 260).save(os.path.join(folder, "c.png"))

            st_dir = self._post_json("/api/open-paths", {"paths": [folder], "replace": True})
            self.assertEqual(len(st_dir["documents"]), 3)
            ids = [d["id"] for d in st_dir["documents"]]
            prev_sizes = [(d["width"], d["height"]) for d in st_dir["documents"]]

            # Xoay 90° chỉ 2 ảnh đã tick chọn -> kích thước (w, h) đảo thành (h, w), ảnh thứ 3 giữ nguyên
            st_rot = self._post_json("/api/edit", {"op": "rotate_cw", "targetIds": ids[:2]})
            self.assertEqual((st_rot["documents"][0]["width"], st_rot["documents"][0]["height"]), (prev_sizes[0][1], prev_sizes[0][0]))
            self.assertEqual((st_rot["documents"][1]["width"], st_rot["documents"][1]["height"]), (prev_sizes[1][1], prev_sizes[1][0]))
            self.assertEqual((st_rot["documents"][2]["width"], st_rot["documents"][2]["height"]), prev_sizes[2])

            # Kiểm tra đổi tên tệp thực trên ổ đĩa (/api/rename)
            st_ren = self._post_json("/api/rename", {"id": ids[0], "newName": "hoa_don_01"})
            self.assertEqual(st_ren["documents"][0]["name"], "hoa_don_01.png")
            self.assertTrue(os.path.isfile(os.path.join(folder, "hoa_don_01.png")))
            self.assertFalse(os.path.exists(os.path.join(folder, "a.png")))

            # Kiểm tra lưu hàng loạt qua nút Save và Save As (targetIds) với chất lượng mặc định 100%
            st_batch_save = self._post_json("/api/save", {"targetIds": ids[:2]})
            self.assertEqual(st_batch_save["savedCount"], 2)
            self.assertFalse(st_batch_save["documents"][0]["dirty"])
            self.assertFalse(st_batch_save["documents"][1]["dirty"])

            save_as_dir = os.path.join(tmpdir, "batch_save_as")
            os.makedirs(save_as_dir, exist_ok=True)
            st_batch_save_as = self._post_json(
                "/api/save-as",
                {"targetIds": ids[:2], "outputDir": save_as_dir},
            )
            self.assertEqual(st_batch_save_as["savedCount"], 2)
            self.assertEqual(len(os.listdir(save_as_dir)), 2)

            # Kiểm tra lưu toàn bộ các thay đổi chưa lưu trước khi thoát (/api/save-dirty)
            self._post_json("/api/edit", {"op": "flip_v", "targetIds": ids[:2]})
            st_rot = json.loads(self._get("/api/state").decode("utf-8"))
            expected_dirty = sum(1 for d in st_rot["documents"] if d["dirty"])
            self.assertGreaterEqual(expected_dirty, 2)
            st_saved_dirty = self._post_json("/api/save-dirty", {"fallbackDir": tmpdir})
            self.assertFalse(st_saved_dirty["cancelled"])
            self.assertEqual(st_saved_dirty["savedCount"], expected_dirty)
            self.assertTrue(all(not d["dirty"] for d in st_saved_dirty["documents"]))
            # Gọi lại khi không còn thay đổi -> savedCount = 0
            st_clean = self._post_json("/api/save-dirty", {"fallbackDir": tmpdir})
            self.assertEqual(st_clean["savedCount"], 0)
            # Sửa thêm đúng 1 ảnh -> chỉ lưu đúng 1 ảnh đó
            self._post_json("/api/edit", {"op": "flip_h", "targetIds": [ids[0]]})
            st_one = self._post_json("/api/save-dirty", {"fallbackDir": tmpdir})
            self.assertEqual(st_one["savedCount"], 1)
            self.assertFalse(st_one["documents"][0]["dirty"])

            # Kiểm tra xuất PDF chỉ chọn 2 ảnh cụ thể (docIds) và xuất toàn bộ khi docIds rỗng
            pdf_sel = os.path.join(tmpdir, "selected_2.pdf")
            exp_sel = self._post_json(
                "/api/pdf/export",
                {"docIds": ids[:2], "imagesPerPage": 1, "dpi": 120, "outputPath": pdf_sel},
            )
            self.assertEqual(exp_sel["pageCount"], 2)
            self.assertEqual(exp_sel["imageCount"], 2)

            pdf_all = os.path.join(tmpdir, "all_3.pdf")
            exp_all = self._post_json(
                "/api/pdf/export",
                {"docIds": [], "imagesPerPage": 1, "dpi": 120, "outputPath": pdf_all},
            )
            self.assertEqual(exp_all["pageCount"], 3)

            # Gỡ 2 ảnh khỏi danh sách (tệp gốc trên ổ đĩa vẫn giữ nguyên)
            st_del = self._post_json("/api/remove-many", {"ids": ids[:2]})
            self.assertEqual(len(st_del["documents"]), 1)
            self.assertEqual(st_del["documents"][0]["id"], ids[2])
            self.assertTrue(os.path.isfile(os.path.join(folder, "c.png")))

            # Kiểm tra chuyển file gốc vào Thùng rác (/api/delete-files -> gọi move_to_trash thay vì xóa vĩnh viễn)
            import shutil as _shutil
            from unittest import mock as _mock
            import smart_doc_studio.server as _srv_mod

            mock_trash_dir = os.path.join(tmpdir, "mock_trash")
            os.makedirs(mock_trash_dir, exist_ok=True)
            trashed_paths = []

            def _fake_trash(p: str) -> str:
                trashed_paths.append(p)
                dst_t = os.path.join(mock_trash_dir, os.path.basename(p))
                _shutil.move(p, dst_t)
                return dst_t

            with _mock.patch.object(_srv_mod, "move_to_trash", side_effect=_fake_trash):
                st_disk_del = self._post_json("/api/delete-files", {"ids": [ids[2]]})
                self.assertEqual(st_disk_del["deletedFromDisk"], 1)
                self.assertEqual(len(st_disk_del["documents"]), 0)
                self.assertFalse(os.path.exists(os.path.join(folder, "c.png")))
                self.assertEqual(len(trashed_paths), 1)
                self.assertTrue(os.path.isfile(os.path.join(mock_trash_dir, "c.png")))
                self.assertTrue(st_disk_del["fsHistory"]["canUndo"])

                # Kiểm tra Undo xóa file -> khôi phục từ Thùng rác về đúng vị trí cũ & hiện lại trong danh sách
                st_undo_del = self._post_json("/api/fs/undo", {})
                self.assertTrue(st_undo_del["ok"])
                self.assertTrue(os.path.isfile(os.path.join(folder, "c.png")))
                self.assertFalse(os.path.exists(os.path.join(mock_trash_dir, "c.png")))
                self.assertEqual(len(st_undo_del["documents"]), 1)
                self.assertTrue(st_undo_del["fsHistory"]["canRedo"])

                # Kiểm tra Redo xóa file -> chuyển lại vào Thùng rác
                st_redo_del = self._post_json("/api/fs/redo", {})
                self.assertTrue(st_redo_del["ok"])
                self.assertFalse(os.path.exists(os.path.join(folder, "c.png")))
                self.assertTrue(os.path.isfile(os.path.join(mock_trash_dir, "c.png")))
                self.assertEqual(len(st_redo_del["documents"]), 0)

                # Kiểm tra duyệt thư mục Thùng rác (trash://), khôi phục về vị trí cũ & xóa vĩnh viễn
                mock_trash_idx = os.path.join(tmpdir, "trash_index.json")
                with (
                    _mock.patch.object(_srv_mod.sys, "platform", "darwin"),
                    _mock.patch.object(_srv_mod, "_macos_trash_dir", return_value=mock_trash_dir),
                    _mock.patch.object(_srv_mod, "_trash_index_path", return_value=mock_trash_idx),
                    _mock.patch.object(_srv_mod, "_mac_restore_from_trash", side_effect=lambda s, d: (_shutil.move(s, d), True)[1]),
                    _mock.patch.object(_srv_mod, "_mac_remove_from_trash", side_effect=lambda s: (os.remove(s), True)[1]),
                ):
                    _srv_mod._record_trash_origin(os.path.join(mock_trash_dir, "c.png"), os.path.join(folder, "c.png"))
                    tr_view = self._post_json("/api/fs/browse", {"path": "trash://"})
                    self.assertEqual(tr_view["currentFolder"], "trash://")
                    self.assertEqual(len(tr_view["documents"]), 1)
                    self.assertEqual(tr_view["documents"][0]["source"], "trash")
                    self.assertEqual(tr_view["documents"][0]["externalId"], os.path.abspath(os.path.join(folder, "c.png")))

                    # Khôi phục trực tiếp từ Thùng rác về đúng thư mục gốc
                    tr_rest = self._post_json("/api/fs/trash/restore", {"ids": [tr_view["documents"][0]["id"]]})
                    self.assertEqual(tr_rest["restoredCount"], 1)
                    self.assertTrue(os.path.isfile(os.path.join(folder, "c.png")))
                    self.assertFalse(os.path.exists(os.path.join(mock_trash_dir, "c.png")))
                    self.assertEqual(len(tr_rest["documents"]), 0)

                    # Đưa 1 file vào Thùng rác rồi kiểm tra Xóa vĩnh viễn (/api/fs/trash/purge)
                    purge_f = os.path.join(mock_trash_dir, "purge_me.png")
                    _make_sample_document_image(80, 80).save(purge_f)
                    tr_view2 = self._post_json("/api/fs/browse", {"path": "trash://"})
                    self.assertEqual(len(tr_view2["documents"]), 1)
                    tr_purged = self._post_json("/api/fs/trash/purge", {"ids": [tr_view2["documents"][0]["id"]]})
                    self.assertEqual(tr_purged["purgedCount"], 1)
                    self.assertFalse(os.path.exists(purge_f))
                    self.assertEqual(len(tr_purged["documents"]), 0)

            # Kiểm tra API cây thư mục duyệt ảnh trực tiếp kiểu Finder (/api/fs/roots, /api/fs/children, /api/fs/browse)
            browse_root = os.path.join(tmpdir, "finder_root")
            browse_sub = os.path.join(browse_root, "sub_album")
            os.makedirs(browse_sub, exist_ok=True)
            _make_sample_document_image(140, 180).save(os.path.join(browse_sub, "f1.png"))
            _make_sample_document_image(140, 180).save(os.path.join(browse_sub, "f2.jpg"))

            roots_res = json.loads(self._get("/api/fs/roots").decode("utf-8"))
            self.assertIn("favorites", roots_res)
            self.assertIn("cloudDrives", roots_res)
            self.assertIn("networkDrives", roots_res)
            self.assertIn("trash", roots_res)
            perms_res = json.loads(self._get("/api/fs/permissions").decode("utf-8"))
            self.assertIn("items", perms_res)
            self.assertIn("deniedCount", perms_res)
            ch_res = json.loads(
                self._get(f"/api/fs/children?path={urllib.request.quote(browse_root)}").decode("utf-8")
            )
            self.assertEqual(len(ch_res["folders"]), 1)
            self.assertEqual(ch_res["folders"][0]["name"], "sub_album")

            br_res = self._post_json("/api/fs/browse", {"path": browse_sub})
            self.assertEqual(br_res["folderImageCount"], 2)
            self.assertEqual(br_res["currentFolder"], os.path.abspath(browse_sub))
            self.assertEqual(len(br_res["documents"]), 2)
            self.assertGreater(br_res["documents"][0]["fileSize"], 0)

            # Kiểm tra lưu & đọc lại thư mục mặc định + trạng thái thanh công cụ bên phải khi mở ứng dụng
            mock_cfg_path = os.path.join(tmpdir, "settings.json")
            with unittest.mock.patch("smart_doc_studio.server._app_settings_path", return_value=mock_cfg_path):
                st_def = self._post_json(
                    "/api/settings",
                    {
                        "defaultFolder": browse_sub,
                        "defaultFolderLabel": "sub_album",
                        "inspectorVisibleOnOpen": False,
                        "folderSidebarWidth": 310,
                    },
                )
                self.assertEqual(st_def["settings"]["defaultFolder"], os.path.abspath(browse_sub))
                self.assertFalse(st_def["settings"]["inspectorVisibleOnOpen"])
                self.assertEqual(st_def["settings"]["folderSidebarWidth"], 310)
                # Đặt thư mục mặc định phải tự động đánh dấu Yêu thích & trả về trong danh sách favorites
                self.assertTrue(any(f["path"] == os.path.abspath(browse_sub) for f in st_def.get("favorites", [])))
                # Thêm & gỡ thư mục vào mục Yêu thích (lưu bền vững trong settings.json)
                fav_add = self._post_json("/api/fs/favorites/add", {"path": browse_sub, "name": "Album Riêng"})
                self.assertTrue(fav_add["ok"])
                self.assertTrue(any(f["path"] == os.path.abspath(browse_sub) for f in fav_add["favorites"]))
                roots_after = json.loads(self._get("/api/fs/roots").decode("utf-8"))
                self.assertEqual(roots_after["savedDefaultFolder"], os.path.abspath(browse_sub))
                self.assertEqual(roots_after["savedDefaultFolderLabel"], "sub_album")
                self.assertTrue(any(f["path"] == os.path.abspath(browse_sub) for f in roots_after["favorites"]))
                # Xác nhận đã ghi ra đĩa để giữ sau khi tắt mở lại app
                with open(mock_cfg_path, "r", encoding="utf-8") as cf:
                    saved_json = json.load(cf)
                self.assertEqual(saved_json["defaultFolder"], os.path.abspath(browse_sub))
                self.assertFalse(saved_json["inspectorVisibleOnOpen"])
                self.assertEqual(saved_json["folderSidebarWidth"], 310)
                fav_rem = self._post_json("/api/fs/favorites/remove", {"path": browse_sub})
                self.assertFalse(any(f["path"] == os.path.abspath(browse_sub) for f in fav_rem["favorites"]))

                # Kiểm tra tô màu thư mục & lưu bền vững trong settings.json
                from smart_doc_studio.server import _norm_folder_key
                sub_key = _norm_folder_key(browse_sub)
                col_set = self._post_json("/api/fs/folder-color", {"path": browse_sub, "color": "orange"})
                self.assertTrue(col_set["ok"])
                roots_col = json.loads(self._get("/api/fs/roots").decode("utf-8"))
                self.assertEqual(roots_col["folderColors"].get(sub_key), "orange")

                # Kiểm tra kéo thả sắp xếp thứ tự mục Yêu thích (/api/fs/favorites/reorder)
                cur_favs = roots_col["favorites"]
                if len(cur_favs) >= 2:
                    rev_paths = [f["path"] for f in reversed(cur_favs)]
                    reord = self._post_json("/api/fs/favorites/reorder", {"paths": rev_paths})
                    self.assertTrue(reord["ok"])
                    self.assertEqual(reord["favorites"][0]["path"], rev_paths[0])

                col_clr = self._post_json("/api/fs/folder-color", {"path": browse_sub, "color": ""})
                self.assertTrue(col_clr["ok"])
                self.assertNotIn(sub_key, col_clr["folderColors"])

                # Khôi phục lại mặc định
                st_clr = self._post_json(
                    "/api/settings",
                    {
                        "defaultFolder": "",
                        "defaultFolderLabel": "",
                        "inspectorVisibleOnOpen": True,
                        "folderSidebarWidth": 232,
                    },
                )
                self.assertIsNone(st_clr["settings"]["defaultFolder"])
                self.assertTrue(st_clr["settings"]["inspectorVisibleOnOpen"])
                self.assertEqual(st_clr["settings"]["folderSidebarWidth"], 232)

            # Xác nhận các API tạo / đổi tên / xóa thư mục đã bị loại bỏ (thư mục chỉ được duyệt)
            for removed_ep in ("/api/fs/mkdir", "/api/fs/rename-folder", "/api/fs/delete-folder"):
                try:
                    self._post_json(removed_ep, {"path": browse_sub, "parentPath": browse_root, "name": "Test", "newName": "Test2"})
                    self.fail(f"Expected HTTP 404 for removed endpoint {removed_ep}")
                except urllib.error.HTTPError as he:
                    self.assertEqual(he.code, 404)
            new_sub = os.path.abspath(os.path.join(browse_root, "Ảnh Hóa Đơn"))
            os.makedirs(new_sub, exist_ok=True)

            # Tìm kiếm tiếng Việt: không dấu, có dấu NFC, có dấu NFD (macOS), kiểu đặt dấu mới/cũ, viết liền & đa từ
            import unicodedata as _ud
            for q_text in (
                "hoa don",
                "Ảnh Hóa Đơn",
                _ud.normalize("NFD", "Ảnh Hóa Đơn"),
                "hoá đơn",
                "hoadon",
                "anh don",
            ):
                sr_folder = json.loads(
                    self._get(
                        f"/api/fs/search?q={urllib.request.quote(q_text)}&root={urllib.request.quote(browse_root)}"
                    ).decode("utf-8")
                )
                self.assertTrue(
                    any(f["path"] == new_sub for f in sr_folder["folders"]),
                    f"Search query {q_text!r} did not find {new_sub}",
                )

            # Kiểm tra tìm tên file tiếng Việt có dấu / không dấu
            vn_file = os.path.join(new_sub, _ud.normalize("NFD", "Giấy_Biên_Nhận_2026.png"))
            Image.new("RGB", (64, 64), (200, 120, 80)).save(vn_file)
            for fq_text in ("bien nhan", "Biên Nhận", "giay 2026", "biennhan"):
                sr_vn = json.loads(
                    self._get(
                        f"/api/fs/search?q={urllib.request.quote(fq_text)}&root={urllib.request.quote(browse_root)}"
                    ).decode("utf-8")
                )
                self.assertTrue(
                    any("2026.png" in f["name"] for f in sr_vn["files"]),
                    f"File search query {fq_text!r} did not find Vietnamese file",
                )

            sr_file = json.loads(
                self._get(
                    f"/api/fs/search?q=f2&root={urllib.request.quote(browse_root)}"
                ).decode("utf-8")
            )
            self.assertTrue(any(f["name"] == "f2.jpg" for f in sr_file["files"]))

            # Copy f1.png từ sub_album sang "Ảnh Hóa Đơn"
            src_f1 = os.path.join(browse_sub, "f1.png")
            cp_res = self._post_json(
                "/api/fs/paste",
                {"mode": "copy", "sourcePaths": [src_f1], "destDir": new_sub},
            )
            self.assertEqual(cp_res["pastedCount"], 1)
            self.assertTrue(os.path.isfile(src_f1))
            self.assertTrue(os.path.isfile(os.path.join(new_sub, "f1.png")))

            # Copy trùng tên lần 2 -> tự tạo f1_copy.png không ghi đè
            cp_res2 = self._post_json(
                "/api/fs/paste",
                {"mode": "copy", "sourcePaths": [src_f1], "destDir": new_sub},
            )
            self.assertEqual(cp_res2["pastedCount"], 1)
            self.assertTrue(os.path.isfile(os.path.join(new_sub, "f1_copy.png")))

            # Cut f2.jpg từ sub_album sang "Ảnh Hóa Đơn" -> mất ở nguồn, có ở đích
            src_f2 = os.path.join(browse_sub, "f2.jpg")
            cut_res = self._post_json(
                "/api/fs/paste",
                {"mode": "cut", "sourcePaths": [src_f2], "destDir": new_sub},
            )
            self.assertEqual(cut_res["pastedCount"], 1)
            self.assertFalse(os.path.exists(src_f2))
            self.assertTrue(os.path.isfile(os.path.join(new_sub, "f2.jpg")))

            renamed_sub = os.path.abspath(os.path.join(browse_root, "Hóa Đơn Đã Lưu"))
            os.rename(new_sub, renamed_sub)
            self.assertTrue(os.path.isdir(renamed_sub))

            # Copy thư mục "Hóa Đơn Đã Lưu" vào bên trong browse_sub
            cp_dir_res = self._post_json(
                "/api/fs/paste",
                {"mode": "copy", "sourcePaths": [renamed_sub], "destDir": browse_sub},
            )
            self.assertEqual(cp_dir_res["pastedFolders"], 1)
            copied_dir = cp_dir_res["pastedPaths"][0]
            self.assertTrue(os.path.isdir(copied_dir))
            self.assertTrue(os.path.isfile(os.path.join(copied_dir, "f2.jpg")))

            # Chặn dán thư mục vào chính nó / thư mục con của nó
            bad_self = self._post_json(
                "/api/fs/paste",
                {"mode": "copy", "sourcePaths": [browse_sub], "destDir": copied_dir},
            )
            self.assertEqual(bad_self["pastedCount"], 0)
            self.assertGreater(len(bad_self["errors"]), 0)

            # Di chuyển (cut) thư mục copied_dir ra lại browse_root (trùng tên -> tự tạo hậu tố _copy)
            mv_dir_res = self._post_json(
                "/api/fs/paste",
                {"mode": "cut", "sourcePaths": [copied_dir], "destDir": browse_root},
            )
            self.assertEqual(mv_dir_res["pastedFolders"], 1)
            self.assertFalse(os.path.exists(copied_dir))
            self.assertTrue(os.path.isdir(mv_dir_res["pastedPaths"][0]))

            # Kiểm tra cơ chế hỏi trùng lặp (conflictPolicy='ask'), ghi đè ('overwrite') và trộn 2 thư mục ('merge')
            ask_file = self._post_json(
                "/api/fs/paste",
                {"mode": "copy", "sourcePaths": [src_f1], "destDir": renamed_sub, "conflictPolicy": "ask"},
            )
            self.assertTrue(ask_file.get("needsConflictResolution"))
            self.assertTrue(ask_file.get("hasFileConflict"))
            self.assertEqual(ask_file["conflicts"][0]["name"], "f1.png")

            ow_file = self._post_json(
                "/api/fs/paste",
                {"mode": "copy", "sourcePaths": [src_f1], "destDir": renamed_sub, "conflictPolicy": "overwrite"},
            )
            self.assertEqual(ow_file["pastedFiles"], 1)
            self.assertEqual(ow_file["pastedPaths"][0], os.path.abspath(os.path.join(renamed_sub, "f1.png")))

            # Tạo 2 thư mục trùng tên 'AlbumMerge' ở 2 nơi khác nhau chứa file khác nhau -> kiểm tra ask + merge
            m_src_parent = os.path.join(browse_root, "src_holder")
            m_dst_parent = os.path.join(browse_root, "dst_holder")
            m_src = os.path.join(m_src_parent, "AlbumMerge")
            m_dst = os.path.join(m_dst_parent, "AlbumMerge")
            os.makedirs(m_src, exist_ok=True)
            os.makedirs(m_dst, exist_ok=True)
            Image.new("RGB", (32, 32), (255, 0, 0)).save(os.path.join(m_src, "only_src.png"))
            Image.new("RGB", (32, 32), (0, 255, 0)).save(os.path.join(m_src, "shared.png"))
            Image.new("RGB", (32, 32), (0, 0, 255)).save(os.path.join(m_dst, "only_dst.png"))
            Image.new("RGB", (32, 32), (100, 100, 100)).save(os.path.join(m_dst, "shared.png"))

            ask_dir = self._post_json(
                "/api/fs/paste",
                {"mode": "cut", "sourcePaths": [m_src], "destDir": m_dst_parent, "conflictPolicy": "ask"},
            )
            self.assertTrue(ask_dir.get("needsConflictResolution"))
            self.assertTrue(ask_dir.get("hasFolderConflict"))

            merged = self._post_json(
                "/api/fs/paste",
                {"mode": "cut", "sourcePaths": [m_src], "destDir": m_dst_parent, "conflictPolicy": "merge"},
            )
            self.assertEqual(merged["mergedFolders"], 1)
            self.assertFalse(os.path.exists(m_src))
            self.assertTrue(os.path.isfile(os.path.join(m_dst, "only_src.png")))
            self.assertTrue(os.path.isfile(os.path.join(m_dst, "only_dst.png")))
            self.assertTrue(os.path.isfile(os.path.join(m_dst, "shared.png")))
            self.assertTrue(os.path.isfile(os.path.join(m_dst, "shared_copy.png")))
            self.assertTrue(merged["fsHistory"]["canUndo"])

            # Kiểm tra Undo / Redo cho trộn thư mục (Cut + Merge)
            u_merge = self._post_json("/api/fs/undo", {})
            self.assertTrue(u_merge["ok"])
            self.assertTrue(os.path.isdir(m_src))
            self.assertTrue(os.path.isfile(os.path.join(m_src, "only_src.png")))
            self.assertTrue(os.path.isfile(os.path.join(m_src, "shared.png")))
            self.assertFalse(os.path.exists(os.path.join(m_dst, "only_src.png")))
            self.assertFalse(os.path.exists(os.path.join(m_dst, "shared_copy.png")))
            self.assertTrue(u_merge["fsHistory"]["canRedo"])

            r_merge = self._post_json("/api/fs/redo", {})
            self.assertTrue(r_merge["ok"])
            self.assertFalse(os.path.exists(m_src))
            self.assertTrue(os.path.isfile(os.path.join(m_dst, "only_src.png")))
            self.assertTrue(os.path.isfile(os.path.join(m_dst, "shared_copy.png")))

            # Kiểm tra Undo / Redo cho Copy, Cut và Ghi đè (khôi phục nguyên bản file bị ghi đè!)
            ur_a = os.path.join(browse_root, "ur_dir_a")
            ur_b = os.path.join(browse_root, "ur_dir_b")
            os.makedirs(ur_a, exist_ok=True)
            os.makedirs(ur_b, exist_ok=True)
            src_img_a = os.path.join(ur_a, "pic.png")
            dst_img_b = os.path.join(ur_b, "pic.png")
            Image.new("RGB", (24, 24), (220, 10, 10)).save(src_img_a)
            Image.new("RGB", (24, 24), (10, 10, 220)).save(dst_img_b)
            with open(dst_img_b, "rb") as _f:
                orig_b_bytes = _f.read()

            # 1) Overwrite Copy -> Undo khôi phục đúng file màu xanh ban đầu -> Redo ghi đè lại file đỏ
            ow_cp = self._post_json(
                "/api/fs/paste",
                {"mode": "copy", "sourcePaths": [src_img_a], "destDir": ur_b, "conflictPolicy": "overwrite"},
            )
            self.assertEqual(ow_cp["pastedFiles"], 1)
            with open(dst_img_b, "rb") as _f:
                self.assertNotEqual(_f.read(), orig_b_bytes)
            self._post_json("/api/fs/undo", {})
            with open(dst_img_b, "rb") as _f:
                self.assertEqual(_f.read(), orig_b_bytes)
            self._post_json("/api/fs/redo", {})
            with open(dst_img_b, "rb") as _f:
                self.assertNotEqual(_f.read(), orig_b_bytes)

            # 2) Cut / Move file -> Undo đưa file về thư mục gốc -> Redo chuyển lại sang đích
            mv_src = os.path.join(ur_a, "move_me.png")
            Image.new("RGB", (20, 20), (40, 200, 40)).save(mv_src)
            mv_res = self._post_json(
                "/api/fs/paste",
                {"mode": "cut", "sourcePaths": [mv_src], "destDir": ur_b, "conflictPolicy": "keep_both"},
            )
            self.assertEqual(mv_res["pastedFiles"], 1)
            self.assertFalse(os.path.exists(mv_src))
            self.assertTrue(os.path.isfile(os.path.join(ur_b, "move_me.png")))
            self._post_json("/api/fs/undo", {})
            self.assertTrue(os.path.isfile(mv_src))
            self.assertFalse(os.path.exists(os.path.join(ur_b, "move_me.png")))
            self._post_json("/api/fs/redo", {})
            self.assertFalse(os.path.exists(mv_src))
            self.assertTrue(os.path.isfile(os.path.join(ur_b, "move_me.png")))

            # Cập nhật biến new_sub trỏ sang thư mục đã đổi tên để các bước test tiếp theo dùng
            new_sub = renamed_sub

            # Kiểm tra chuẩn bị file Chia sẻ (/api/prepare-share-files) + trường modifiedAt + Windows CF_HDROP blob + Dropover
            br_share = self._post_json("/api/fs/browse", {"path": new_sub})
            self.assertGreater(len(br_share["documents"]), 0)
            self.assertIsNotNone(br_share["documents"][0]["modifiedAt"])

            # Kiểm tra Dropover (/api/fs/inspect-paths & /api/fs/thumb)
            insp = self._post_json(
                "/api/fs/inspect-paths",
                {"paths": [new_sub, os.path.join(new_sub, "f2.jpg")]},
            )
            self.assertEqual(len(insp["items"]), 2)
            thumb_raw = self._get(f"/api/fs/thumb?path={urllib.request.quote(os.path.join(new_sub, 'f2.jpg'))}")
            self.assertGreater(len(thumb_raw), 100)

            share_res = self._post_json(
                "/api/prepare-share-files",
                {"targetIds": [br_share["documents"][0]["id"]]},
            )
            self.assertEqual(share_res["count"], 1)
            self.assertTrue(os.path.isfile(share_res["paths"][0]))

            from smart_doc_studio.server import _build_win32_dropfiles_blob, _validate_entry_name
            import struct as _struct
            self.assertIsNotNone(_validate_entry_name("bad:name", "file"))
            self.assertIsNotNone(_validate_entry_name("bad*name", "thư mục"))
            self.assertIsNone(_validate_entry_name("Ảnh hợp lệ 2026.jpg", "file"))
            blob = _build_win32_dropfiles_blob(share_res["paths"])
            p_files, px, py, f_nc, f_wide = _struct.unpack("<IiiII", blob[:20])
            self.assertEqual(p_files, 20)
            self.assertEqual(f_wide, 1)
            decoded_list = blob[20:].decode("utf-16le")
            self.assertTrue(decoded_list.endswith("\0\0"))
            self.assertIn("Hóa Đơn Đã Lưu", decoded_list)


class TestVisionAICrop(unittest.TestCase):
    def test_parse_ai_corner_response_formats(self) -> None:
        # 1. JSON 0..1000 bọc trong markdown code fence
        raw_md = '```json\n{"found": true, "confidence": 0.96, "corners": [[150, 120], [850, 140], [870, 880], [130, 860]]}\n```'
        quad, conf, found = parse_ai_corner_response(raw_md, orig_w=1000, orig_h=1000)
        self.assertTrue(found)
        self.assertIsNotNone(quad)
        self.assertAlmostEqual(conf, 0.96, places=2)
        self.assertAlmostEqual(quad[0][0], 150.0, delta=2.0)

        # 2. Hệ tọa độ chuẩn hóa 0..1 dạng dict
        raw_dict = json.dumps({
            "found": True,
            "confidence": 0.92,
            "top_left": [0.1, 0.1],
            "top_right": [0.9, 0.1],
            "bottom_right": [0.9, 0.9],
            "bottom_left": [0.1, 0.9],
        })
        quad2, _, found2 = parse_ai_corner_response(raw_dict, orig_w=600, orig_h=800)
        self.assertTrue(found2)
        self.assertIsNotNone(quad2)
        self.assertAlmostEqual(quad2[0][0], 60.0, delta=2.0)
        self.assertAlmostEqual(quad2[2][1], 720.0, delta=2.0)

        # 3. found=false (ảnh đã crop sát sẵn)
        quad3, _, found3 = parse_ai_corner_response('{"found": false, "confidence": 0.9}', 600, 800)
        self.assertFalse(found3)
        self.assertIsNone(quad3)

    def test_hybrid_ai_plus_cv_edge_snapping(self) -> None:
        """Giả lập AI đoán 4 góc lệch nhẹ ~10px -> kiểm tra OpenCV kéo khít lại chính xác mép giấy."""
        w, h = 600, 760
        bgr = np.full((h, w, 3), (45, 50, 58), dtype=np.uint8)
        gt = np.array([[100, 95], [500, 110], [512, 665], [88, 650]], dtype=np.float32)
        cv2.fillConvexPoly(bgr, gt.astype(np.int32), (245, 245, 245))
        pil_img = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))

        # AI trả về tứ giác lệch ~10px ở các cạnh
        noisy_ai = gt + np.array([[-10, -9], [11, -8], [9, 10], [-10, 11]], dtype=np.float32)
        err_before = float(np.mean(np.linalg.norm(noisy_ai - gt, axis=1)))
        self.assertGreater(err_before, 10.0)

        snapped = refine_ai_quad_with_cv(pil_img, noisy_ai)
        err_after = float(np.mean(np.linalg.norm(snapped - gt, axis=1)))
        self.assertLess(err_after, 3.0)

    def test_ai_config_masking(self) -> None:
        cfg = AICropConfig(enabled=True, api_key="AIzaSyTestSecretKey12345", model="gemini-3.5-flash-lite")
        pub = cfg.to_public_dict()
        self.assertTrue(pub["ready"])
        self.assertTrue(pub["hasApiKey"])
        self.assertNotIn("TestSecret", pub["apiKeyMasked"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
