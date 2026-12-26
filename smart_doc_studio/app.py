"""Điểm khởi chạy ứng dụng desktop SmartDoc Studio (100% Native Desktop Window, Offline).

Thứ tự ưu tiên cửa sổ desktop native:
1. macOS: Cửa sổ AppKit + WKWebView native thực sự (`SmartDocStudio.app` với đèn giao thông
   macOS tích hợp trong toolbar, kính mờ NSVisualEffectView, thanh Menu macOS chuẩn & biểu tượng Dock riêng).
2. Windows / cross-platform: `pywebview` (WebView2 native) nếu đã cài đặt.
3. Dự phòng: Cửa sổ App độc lập (`msedge --app` / `chrome --app`) hoặc trình duyệt mặc định.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from typing import Optional

from . import __app_name__, __version__
from .server import StudioState, create_server


NATIVE_MAC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native_mac")
SWIFT_SOURCE = os.path.join(NATIVE_MAC_DIR, "SmartDocHost.swift")
MAC_APP_BUNDLE = os.path.join(NATIVE_MAC_DIR, "PicCrop.app")
MAC_APP_BINARY = os.path.join(MAC_APP_BUNDLE, "Contents", "MacOS", "PicCrop")
MAC_APP_PLIST = os.path.join(MAC_APP_BUNDLE, "Contents", "Info.plist")

MAC_INFO_PLIST_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>PicCrop</string>
    <key>CFBundleDisplayName</key>
    <string>PicCrop</string>
    <key>CFBundleIdentifier</key>
    <string>com.piccrop.app</string>
    <key>CFBundleVersion</key>
    <string>{version}</string>
    <key>CFBundleShortVersionString</key>
    <string>{version}</string>
    <key>CFBundleExecutable</key>
    <string>PicCrop</string>
    <key>CFBundleIconFile</key>
    <string>PicCrop</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>LSMinimumSystemVersion</key>
    <string>13.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>CFBundleDocumentTypes</key>
    <array>
        <dict>
            <key>CFBundleTypeName</key>
            <string>Hình ảnh</string>
            <key>CFBundleTypeRole</key>
            <string>Editor</string>
            <key>LSHandlerRank</key>
            <string>Alternate</string>
            <key>LSItemContentTypes</key>
            <array>
                <string>public.png</string>
                <string>public.jpeg</string>
                <string>org.webmproject.webp</string>
                <string>public.tiff</string>
                <string>com.microsoft.bmp</string>
                <string>public.heic</string>
                <string>public.heif</string>
                <string>public.avif</string>
                <string>com.compuserve.gif</string>
                <string>public.jpeg-2000</string>
                <string>com.microsoft.ico</string>
                <string>public.image</string>
            </array>
            <key>CFBundleTypeExtensions</key>
            <array>
                <string>png</string>
                <string>jpg</string>
                <string>jpeg</string>
                <string>jfif</string>
                <string>heic</string>
                <string>heif</string>
                <string>hif</string>
                <string>avif</string>
                <string>webp</string>
                <string>bmp</string>
                <string>tif</string>
                <string>tiff</string>
                <string>gif</string>
                <string>jp2</string>
                <string>j2k</string>
                <string>ico</string>
                <string>tga</string>
            </array>
        </dict>
    </array>
    <key>NSAppTransportSecurity</key>
    <dict>
        <key>NSAllowsLocalNetworking</key>
        <true/>
    </dict>
</dict>
</plist>
"""


def ensure_native_macos_host() -> Optional[str]:
    """Biên dịch (1 lần duy nhất) và trả về đường dẫn binary native macOS AppKit host."""
    if sys.platform != "darwin":
        return None
    if not os.path.isfile(SWIFT_SOURCE):
        return None

    needs_build = not os.path.isfile(MAC_APP_BINARY)
    if not needs_build:
        try:
            needs_build = os.path.getmtime(SWIFT_SOURCE) > os.path.getmtime(MAC_APP_BINARY)
        except OSError:
            needs_build = True

    if not needs_build:
        return MAC_APP_BINARY

    swiftc = shutil.which("swiftc")
    if not swiftc:
        return None

    os.makedirs(os.path.dirname(MAC_APP_BINARY), exist_ok=True)
    with open(MAC_APP_PLIST, "w", encoding="utf-8") as f:
        f.write(MAC_INFO_PLIST_TEMPLATE.format(version=__version__))

    print("Đang khởi tạo cửa sổ native macOS cho SmartDoc Studio (chỉ chạy 1 lần)...")
    try:
        subprocess.run(
            [
                swiftc,
                "-O",
                "-framework",
                "AppKit",
                "-framework",
                "CoreServices",
                "-framework",
                "PDFKit",
                "-framework",
                "WebKit",
                SWIFT_SOURCE,
                "-o",
                MAC_APP_BINARY,
            ],
            check=True,
        )
        return MAC_APP_BINARY
    except Exception as exc:
        print(f"Không thể biên dịch native macOS host ({exc}), chuyển sang chế độ dự phòng.")
        return None


def _find_chromium_app_binary() -> Optional[str]:
    if sys.platform == "darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]
        for path in candidates:
            if os.path.isfile(path):
                return path
        return None

    if sys.platform == "win32":
        program_files = [
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        rel_paths = [
            r"Microsoft\Edge\Application\msedge.exe",
            r"Google\Chrome\Application\chrome.exe",
            r"BraveSoftware\Brave-Browser\Application\brave.exe",
        ]
        for base in program_files:
            if not base:
                continue
            for rel in rel_paths:
                full = os.path.join(base, rel)
                if os.path.isfile(full):
                    return full
        return shutil.which("msedge") or shutil.which("chrome")

    for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _launch_app_window(url: str) -> Optional[subprocess.Popen]:
    binary = _find_chromium_app_binary()
    if not binary:
        webbrowser.open(url)
        return None

    profile_dir = os.path.join(tempfile.gettempdir(), "smartdoc_studio_app_profile")
    os.makedirs(profile_dir, exist_ok=True)
    cmd = [
        binary,
        f"--app={url}",
        f"--user-data-dir={profile_dir}",
        "--window-size=1360,860",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    try:
        return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        webbrowser.open(url)
        return None


def main(argv: Optional[list[str]] = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help") for a in args):
        print(
            f"{__app_name__} v{__version__}\n"
            "Cách dùng:\n"
            "  piccrop                    Mở ứng dụng PicCrop\n"
            "  piccrop <ảnh|thư_mục>...   Mở trực tiếp một hoặc nhiều ảnh / thư mục ảnh\n"
            "  piccrop --version          Xem phiên bản\n"
        )
        return
    if any(a in ("-v", "--version") for a in args):
        print(f"{__app_name__} {__version__}")
        return

    initial_paths = [os.path.abspath(os.path.expanduser(a)) for a in args if not a.startswith("-")]

    shutdown_event = threading.Event()
    state = StudioState()
    if initial_paths:
        state.add_paths(initial_paths, replace=True)
    server, state = create_server(state=state, port=0, shutdown_event=shutdown_event)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"

    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    # Ưu tiên 1 (macOS): Cửa sổ AppKit + WKWebView native thực sự (không dùng Chrome!)
    if sys.platform == "darwin":
        mac_bin = ensure_native_macos_host()
        if mac_bin:
            proc = subprocess.Popen([mac_bin, url])
            try:
                proc.wait()
            except KeyboardInterrupt:
                proc.terminate()
            finally:
                server.shutdown()
                server.server_close()
            return

    # Ưu tiên 2 (Windows / macOS fallback): pywebview native WebView2 / WKWebView
    try:
        import webview  # type: ignore
        from .processor import SUPPORTED_IMAGE_EXTENSIONS, save_image
        from .server import native_choose_folder_dialog, set_pywebview_window

        win = webview.create_window(
            __app_name__,
            url,
            width=1360,
            height=860,
            min_size=(980, 640),
        )
        set_pywebview_window(win)

        quit_confirmed = {"done": False}

        def _prompt_save_before_quit(dirty_count: int) -> Optional[bool]:
            """Hỏi lưu trước khi thoát: True=Lưu & Thoát, False=Thoát không lưu, None=Hủy."""
            title = "Lưu thay đổi trước khi thoát?"
            msg = (
                f"Có {dirty_count} ảnh đã chỉnh sửa nhưng chưa lưu.\n\n"
                "• Chọn Yes: Lưu tất cả thay đổi rồi thoát\n"
                "• Chọn No: Thoát không lưu\n"
                "• Chọn Cancel: Ở lại ứng dụng"
            )
            if sys.platform == "win32":
                import ctypes

                # MB_YESNOCANCEL (0x3) | MB_ICONWARNING (0x30) | MB_SETFOREGROUND (0x10000) | MB_TOPMOST (0x40000)
                res = ctypes.windll.user32.MessageBoxW(0, msg, title, 0x00050033)
                if res == 6:  # IDYES
                    return True
                if res == 7:  # IDNO
                    return False
                return None

            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            try:
                return messagebox.askyesnocancel(title, msg, parent=root)
            finally:
                root.destroy()

        def _on_pywebview_closing() -> bool:
            if quit_confirmed["done"]:
                return True
            with state.lock:
                dirty_docs = [d for d in state.documents if d.dirty]
                quality = state.save_quality

            # Không có ảnh cần lưu -> thoát ngay lập tức, không hỏi
            if not dirty_docs:
                quit_confirmed["done"] = True
                return True

            choice = _prompt_save_before_quit(len(dirty_docs))
            if choice is None:
                return False
            if choice is True:
                need_folder = any(not d.file_path for d in dirty_docs)
                folder = (
                    native_choose_folder_dialog("Chọn thư mục lưu các ảnh chưa có file gốc")
                    if need_folder
                    else None
                )
                if need_folder and not folder:
                    return False
                for idx, d in enumerate(dirty_docs):
                    with state.lock:
                        img_copy = d.current.copy()
                        target = d.file_path
                        name = d.display_name
                    if not target:
                        stem, ext = os.path.splitext(name)
                        if ext.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
                            ext = ".png"
                        target = os.path.join(folder or os.path.expanduser("~"), f"{stem}_{idx + 1:02d}{ext}")
                    saved = save_image(img_copy, target, quality=quality)
                    with state.lock:
                        d.mark_saved(saved)
            quit_confirmed["done"] = True
            return True

        def _request_quit_pywebview() -> None:
            if _on_pywebview_closing():
                win.destroy()

        win.events.closing += _on_pywebview_closing
        state.on_request_quit = _request_quit_pywebview
        try:
            webview.start()
        finally:
            set_pywebview_window(None)
            server.shutdown()
            server.server_close()
        return
    except ImportError:
        pass

    # Ưu tiên 3: Cửa sổ App độc lập dự phòng
    print(f"{__app_name__} đang chạy tại {url}")
    proc = _launch_app_window(url)

    try:
        start_ts = time.time()
        while not shutdown_event.is_set():
            if proc is not None and proc.poll() is not None and state.client_connected:
                if time.time() - state.last_heartbeat > 4.5:
                    break
            if state.client_connected and (time.time() - state.last_heartbeat > 7.0):
                break
            if not state.client_connected and (time.time() - start_ts > 60.0):
                break
            time.sleep(0.4)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
