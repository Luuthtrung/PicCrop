"""Module Vision AI (Google Gemini) nhận diện 4 góc tài liệu + bám mép OpenCV (Hybrid AI+CV).

- Không phụ thuộc thư viện ngoài (chỉ dùng Python stdlib `urllib`, `ssl`, `json`, `base64`).
- Tự động xử lý chứng chỉ SSL trên macOS (`/etc/ssl/cert.pem`) & Windows.
- Tự động chuyển về engine OpenCV 6 tầng offline khi tắt AI, chưa nhập API key, hoặc mất mạng.
- Lưu cấu hình cục bộ an toàn tại `~/.smartdoc_studio/config.json` (quyền `0600`).
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import ssl
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

from .processor import (
    _build_directional_gradient_stack,
    _is_valid_document_quad,
    _line_intersection,
    _order_quad_points,
    cv2,
    pil_to_bgr,
)


CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".smartdoc_studio")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

CORNER_PROMPT = """You are a precision document & photo scanner boundary detector (like Google Photos 'Crop document').
Identify the EXACT 4 outer physical corners of the primary document, sheet of paper, receipt, book page, ID card, business card, whiteboard, or printed photo in this image.

STRICT RULES:
1. Find the OUTERMOST physical edges of the paper/card/document/photo itself.
2. NEVER crop inside to a printed table, text block, header box, or inner graphic.
3. Ignore background desk, wooden surface, hands/fingers holding the edge, shadows, or black scan bars.
4. If the image is ALREADY tightly cropped edge-to-edge with no background/borders to remove, set "found": false.
5. Coordinates MUST be in a 0..1000 normalized grid where:
   - x = 0 is the LEFT edge, x = 1000 is the RIGHT edge
   - y = 0 is the TOP edge, y = 1000 is the BOTTOM edge
6. Order the 4 corners strictly clockwise: [top_left, top_right, bottom_right, bottom_left].

Return ONLY valid JSON with this exact schema:
{
  "found": true,
  "subject": "document",
  "confidence": 0.95,
  "corners": [[x_tl, y_tl], [x_tr, y_tr], [x_br, y_br], [x_bl, y_bl]]
}"""


@dataclass
class AICropConfig:
    enabled: bool = False
    api_key: str = ""
    model: str = DEFAULT_GEMINI_MODEL
    refine_edges: bool = True
    timeout_sec: float = 20.0

    def effective_api_key(self) -> str:
        if self.api_key.strip():
            return self.api_key.strip()
        return os.environ.get("GEMINI_API_KEY", "").strip()

    def effective_model(self) -> str:
        return self.model.strip() or DEFAULT_GEMINI_MODEL

    def is_ready(self) -> bool:
        return bool(self.enabled and self.effective_api_key())

    def to_public_dict(self) -> Dict[str, Any]:
        key = self.effective_api_key()
        masked = ""
        if key:
            masked = f"{key[:4]}•••{key[-4:]}" if len(key) > 10 else "••••••••"
        return {
            "enabled": self.enabled,
            "hasApiKey": bool(key),
            "apiKeyMasked": masked,
            "model": self.effective_model(),
            "refineEdges": self.refine_edges,
            "ready": self.is_ready(),
        }


def load_ai_config() -> AICropConfig:
    """Đọc cấu hình Vision AI đã lưu cục bộ trên máy."""
    cfg = AICropConfig()
    if os.path.isfile(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            ai_data = data.get("ai_crop", data)
            cfg.enabled = bool(ai_data.get("enabled", False))
            cfg.api_key = str(ai_data.get("api_key", ""))
            model = str(ai_data.get("model", DEFAULT_GEMINI_MODEL)).strip()
            # Tự động nâng cấp model cũ đã ngừng hỗ trợ hoặc model sinh ảnh không phù hợp
            if not model or model in ("gemini-2.5-flash", "gemini-2.0-flash") or "nano-banana" in model.lower():
                model = DEFAULT_GEMINI_MODEL
            cfg.model = model
            cfg.refine_edges = bool(ai_data.get("refine_edges", True))
            cfg.timeout_sec = float(ai_data.get("timeout_sec", 20.0))
        except Exception:
            pass
    return cfg


def save_ai_config(cfg: AICropConfig) -> None:
    """Lưu cấu hình Vision AI cục bộ tại ~/.smartdoc_studio/config.json (quyền 0600)."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    payload = {"ai_crop": asdict(cfg)}
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass


def _build_ssl_context() -> ssl.SSLContext:
    """Tạo SSLContext tin cậy trên cả macOS (`/etc/ssl/cert.pem`) và Windows."""
    try:
        import certifi  # type: ignore

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass

    paths = ssl.get_default_verify_paths()
    cafile = paths.cafile or paths.openssl_cafile
    if cafile and os.path.isfile(cafile):
        return ssl.create_default_context(cafile=cafile)

    for candidate in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
        if os.path.isfile(candidate):
            return ssl.create_default_context(cafile=candidate)

    return ssl.create_default_context()


def _encode_image_for_ai(img: Image.Image, max_dim: int = 1024) -> Tuple[str, int, int]:
    work = img.convert("RGB")
    if max(work.size) > max_dim:
        work = work.copy()
        work.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    work.save(buf, format="JPEG", quality=88, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return b64, work.width, work.height


def _http_request_json(
    url: str,
    headers: Dict[str, str],
    timeout: float,
    body: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    raw = json.dumps(body).encode("utf-8") if body is not None else None
    method = "POST" if body is not None else "GET"
    req = urllib.request.Request(url, data=raw, headers=headers, method=method)
    ctx = _build_ssl_context() if url.lower().startswith("https://") else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="ignore")[:400]
        except Exception:
            pass
        raise RuntimeError(f"HTTP {exc.code}: {err_body or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Không kết nối được tới Gemini Vision AI ({exc.reason})") from exc


def list_ai_models(cfg: AICropConfig) -> List[str]:
    """Lấy danh sách các model Gemini Vision khả dụng cho API Key của người dùng."""
    api_key = cfg.effective_api_key()
    if not api_key:
        raise RuntimeError("Vui lòng nhập Gemini API Key trước.")

    url = f"{GEMINI_BASE_URL}/models?pageSize=100"
    data = _http_request_json(url, headers={"x-goog-api-key": api_key}, timeout=12.0)

    skip_tokens = ("embedding", "aqa", "imagen", "veo", "tts", "audio", "nano-banana", "image-generation", "robotics")
    models: List[str] = []
    for item in data.get("models", []):
        methods = item.get("supportedGenerationMethods", [])
        name = str(item.get("name", "")).replace("models/", "")
        low = name.lower()
        if "generateContent" in methods and "gemini" in low and not any(t in low for t in skip_tokens):
            models.append(name)

    models.sort(reverse=True)
    return models[:16]


def parse_ai_corner_response(
    text: str,
    orig_w: int,
    orig_h: int,
    sent_w: int = 1000,
    sent_h: int = 1000,
) -> Tuple[Optional[np.ndarray], float, bool]:
    """Phân tích phản hồi JSON từ Vision AI thành 4 góc [TL, TR, BR, BL] ở tọa độ ảnh gốc."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if brace:
            cleaned = brace.group(0)

    data = json.loads(cleaned)
    found = bool(data.get("found", True))
    conf = float(data.get("confidence", 0.90))
    if not found:
        return None, conf, False

    raw_corners = data.get("corners")
    if not raw_corners or len(raw_corners) != 4:
        keys = ("top_left", "top_right", "bottom_right", "bottom_left")
        if all(k in data for k in keys):
            raw_corners = [data[k] for k in keys]
        else:
            return None, 0.0, False

    pts = np.array(raw_corners, dtype=np.float32).reshape(4, 2)
    max_val = float(pts.max())
    if float(pts.min()) < -50:
        return None, 0.0, False

    if max_val <= 1.05:
        nx = np.clip(pts[:, 0], 0.0, 1.0)
        ny = np.clip(pts[:, 1], 0.0, 1.0)
    elif max_val <= 1020.0:
        nx = np.clip(pts[:, 0] / 1000.0, 0.0, 1.0)
        ny = np.clip(pts[:, 1] / 1000.0, 0.0, 1.0)
    else:
        nx = np.clip(pts[:, 0] / max(1.0, float(sent_w)), 0.0, 1.0)
        ny = np.clip(pts[:, 1] / max(1.0, float(sent_h)), 0.0, 1.0)

    orig_pts = np.stack([nx * (orig_w - 1), ny * (orig_h - 1)], axis=1).astype(np.float32)
    ordered = _order_quad_points(orig_pts)

    if not _is_valid_document_quad(ordered, orig_w, orig_h):
        return None, 0.0, False

    return ordered, float(np.clip(conf, 0.0, 1.0)), True


def _call_gemini(img_b64: str, cfg: AICropConfig) -> str:
    api_key = cfg.effective_api_key()
    model = cfg.effective_model().replace("models/", "")
    url = f"{GEMINI_BASE_URL}/models/{model}:generateContent"
    body = {
        "contents": [
            {
                "parts": [
                    {"text": CORNER_PROMPT},
                    {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    res = _http_request_json(
        url,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        timeout=cfg.timeout_sec,
        body=body,
    )
    candidates = res.get("candidates", [])
    if not candidates:
        raise RuntimeError("Vision AI không trả về kết quả hợp lệ.")
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(str(p.get("text", "")) for p in parts)
    if not text.strip():
        raise RuntimeError("Phản hồi Vision AI trống.")
    return text


def refine_ai_quad_with_cv(img: Image.Image, ai_quad: np.ndarray) -> np.ndarray:
    """Hybrid AI + OpenCV: Giữ đúng khung ngữ nghĩa từ Vision AI, bám khít từng pixel mép giấy trong ±3.6%."""
    bgr = pil_to_bgr(img)
    orig_h, orig_w = bgr.shape[:2]
    max_dim = 560.0
    scale = min(1.0, max_dim / max(orig_h, orig_w))
    small = (
        cv2.resize(bgr, (int(round(orig_w * scale)), int(round(orig_h * scale))), interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else bgr.copy()
    )
    sh, sw = small.shape[:2]

    bilateral_bgr = cv2.bilateralFilter(small, d=7, sigmaColor=48, sigmaSpace=48)
    pad_m = 10
    padded = cv2.copyMakeBorder(bilateral_bgr, pad_m, pad_m, pad_m, pad_m, cv2.BORDER_REPLICATE)
    k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    text_erased = cv2.morphologyEx(padded, cv2.MORPH_CLOSE, k_close, iterations=2)[pad_m:-pad_m, pad_m:-pad_m]

    lab_bi = cv2.cvtColor(bilateral_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l_closed = cv2.cvtColor(text_erased, cv2.COLOR_BGR2LAB)[:, :, 0]
    sat_bi = cv2.cvtColor(bilateral_bgr, cv2.COLOR_BGR2HSV)[:, :, 1]
    grad_stack = _build_directional_gradient_stack(lab_bi, l_closed, sat_bi)

    q = _order_quad_points(ai_quad.copy())
    q[:, 0] *= sw / float(orig_w)
    q[:, 1] *= sh / float(orig_h)
    center = q.mean(axis=0)

    max_shift = max(5, min(20, int(round(min(sw, sh) * 0.036))))
    refined_lines = []

    def _sharp_edge_score(sp0: np.ndarray, sp1: np.ndarray, normal: np.ndarray) -> float:
        ev = sp1 - sp0
        ts = np.linspace(0.08, 0.92, 40)
        pts = sp0[None, :] + ts[:, None] * ev[None, :]
        xs = np.clip(np.round(pts[:, 0]).astype(int), 0, sw - 1)
        ys = np.clip(np.round(pts[:, 1]).astype(int), 0, sh - 1)
        nx, ny = float(normal[0]), float(normal[1])
        best_ch = 0.0
        for gx, gy, s_ref in grad_stack:
            proj = (gx[ys, xs] * nx + gy[ys, xs] * ny) / s_ref
            th = np.tanh(proj)
            sc = 0.60 * float(abs(np.mean(th))) + 0.40 * float((np.abs(th) >= 0.28).mean())
            if sc > best_ch:
                best_ch = sc
        return best_ch

    for i in range(4):
        p0 = q[i]
        p1 = q[(i + 1) % 4]
        edge_vec = p1 - p0
        length = float(np.linalg.norm(edge_vec))
        if length < 12.0:
            return _order_quad_points(ai_quad)
        dir_v = edge_vec / length
        normal = np.array([-dir_v[1], dir_v[0]], dtype=np.float32)
        if float(np.dot(normal, center - 0.5 * (p0 + p1))) < 0:
            normal = -normal

        base_val = _sharp_edge_score(p0, p1, normal)
        best_shift = 0.0
        best_val = base_val

        for shift in range(-max_shift, max_shift + 1):
            if shift == 0:
                continue
            sp0 = p0 + shift * normal
            sp1 = p1 + shift * normal
            val = _sharp_edge_score(sp0, sp1, normal)
            penalized = val - abs(shift) * 0.0025
            if val >= 0.42 and penalized > best_val + 0.03:
                best_val = penalized
                best_shift = float(shift)

        np0 = p0 + best_shift * normal
        refined_lines.append((float(dir_v[0]), float(dir_v[1]), float(np0[0]), float(np0[1])))

    new_pts = []
    for i in range(4):
        inter = _line_intersection(refined_lines[(i - 1) % 4], refined_lines[i])
        if inter is None:
            return _order_quad_points(ai_quad)
        new_pts.append(inter)

    refined_small = _order_quad_points(np.array(new_pts, dtype=np.float32))
    if not _is_valid_document_quad(refined_small, sw, sh):
        return _order_quad_points(ai_quad)

    out = refined_small.copy()
    out[:, 0] = np.clip(out[:, 0] * (orig_w / float(sw)), 0, orig_w - 1)
    out[:, 1] = np.clip(out[:, 1] * (orig_h / float(sh)), 0, orig_h - 1)
    return _order_quad_points(out)


def detect_document_corners_ai(
    img: Image.Image,
    cfg: AICropConfig,
) -> Tuple[Optional[np.ndarray], float, str]:
    """Gọi Vision AI (Gemini) nhận diện 4 góc tài liệu, sau đó tinh chỉnh bám mép bằng OpenCV."""
    if not cfg.is_ready():
        return None, 0.0, ""

    orig_w, orig_h = img.size
    img_b64, sent_w, sent_h = _encode_image_for_ai(img, max_dim=1024)
    raw_text = _call_gemini(img_b64, cfg)

    quad, conf, found = parse_ai_corner_response(raw_text, orig_w, orig_h, sent_w=sent_w, sent_h=sent_h)
    if not found or quad is None:
        return None, conf, "ai_vision_none"

    if cfg.refine_edges:
        quad = refine_ai_quad_with_cv(img, quad)
        return quad, conf, "ai_vision+cv"

    return quad, conf, "ai_vision"


def test_ai_connection(cfg: AICropConfig) -> Dict[str, Any]:
    """Kiểm tra kết nối Vision AI bằng ảnh tài liệu mẫu nhỏ."""
    test_cfg = AICropConfig(
        enabled=True,
        api_key=cfg.api_key,
        model=cfg.model,
        refine_edges=False,
        timeout_sec=15.0,
    )
    if not test_cfg.is_ready():
        return {"ok": False, "message": "Vui lòng nhập Gemini API Key trước khi kiểm tra."}

    sample = Image.new("RGB", (240, 300), (40, 44, 52))
    draw = ImageDraw.Draw(sample)
    draw.polygon([(40, 35), (200, 45), (205, 265), (35, 255)], fill=(246, 246, 246))
    for y in range(80, 220, 26):
        draw.rectangle([60, y, 180, y + 6], fill=(35, 35, 40))

    try:
        quad, conf, method = detect_document_corners_ai(sample, test_cfg)
        if quad is not None:
            return {
                "ok": True,
                "message": f"Kết nối Vision AI ({test_cfg.effective_model()}) thành công — nhận diện 4 góc chính xác!",
                "method": method,
                "confidence": round(conf, 2),
            }
        return {
            "ok": True,
            "message": f"Kết nối Vision AI ({test_cfg.effective_model()}) thành công.",
        }
    except Exception as exc:
        return {"ok": False, "message": f"Lỗi kết nối Vision AI: {exc}"}
