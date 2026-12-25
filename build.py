#!/usr/bin/env python3
"""Script đóng gói PicCrop siêu nhẹ, tối ưu RAM & dung lượng, hoàn toàn offline:
- macOS: tạo `dist/PicCrop.app` (nhúng Python runtime đã lược gọn tối đa + strip Mach-O + zip stdlib
  + đăng ký định dạng ảnh làm trình xem ảnh mặc định) và đóng gói `dist/PicCrop-1.0.0-macOS-arm64.dmg` (LZMA ULMO).
- Windows: đóng gói `.exe` bằng PyInstaller.

Chạy:
    python3 build.py
"""

from __future__ import annotations

import os
import platform
import py_compile
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, List, Set

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from smart_doc_studio import __app_name__, __author__, __email__, __version__


INFO_PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>{app_name}</string>
    <key>CFBundleDisplayName</key>
    <string>{app_name}</string>
    <key>CFBundleIdentifier</key>
    <string>com.piccrop.app</string>
    <key>CFBundleVersion</key>
    <string>{version}</string>
    <key>CFBundleShortVersionString</key>
    <string>{version}</string>
    <key>CFBundleExecutable</key>
    <string>{app_name}</string>
    <key>CFBundleIconFile</key>
    <string>{app_name}</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>LSApplicationCategoryType</key>
    <string>public.app-category.photography</string>
    <key>LSMinimumSystemVersion</key>
    <string>13.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSPhotoLibraryUsageDescription</key>
    <string>PicCrop cần quyền truy cập Apple Photos để duyệt, mở chỉnh sửa, lưu ảnh và quản lý thư viện ảnh của bạn.</string>
    <key>NSPhotoLibraryAddUsageDescription</key>
    <string>PicCrop cần quyền lưu ảnh đã chỉnh sửa vào thư viện Apple Photos của bạn.</string>
    <key>NSHumanReadableCopyright</key>
    <string>© {author} ({email})</string>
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

RUN_BACKEND_SCRIPT = '''"""Khởi chạy máy chủ xử lý ảnh nội bộ cho gói PicCrop.app độc lập."""

from __future__ import annotations

import signal
import threading

from smart_doc_studio.models import get_session_store
from smart_doc_studio.server import StudioState, create_server


def main() -> None:
    shutdown_event = threading.Event()
    state = StudioState()
    server, _ = create_server(state=state, port=0, shutdown_event=shutdown_event)
    port = server.server_address[1]

    def _handle_sig(_signum, _frame):
        shutdown_event.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    print(f"PICCROP_URL=http://127.0.0.1:{port}/", flush=True)

    try:
        shutdown_event.wait()
    finally:
        server.shutdown()
        server.server_close()
        get_session_store().cleanup()


if __name__ == "__main__":
    main()
'''


def _run(cmd: List[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, **kwargs)


def _thin_if_universal(src: Path, dst: Path, arch: str) -> None:
    """Copy Mach-O binary và lọc còn đúng kiến trúc mục tiêu (arm64)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    info = subprocess.run(["lipo", "-info", str(src)], capture_output=True, text=True)
    if info.returncode == 0 and "are:" in info.stdout and arch in info.stdout:
        _run(["lipo", "-thin", arch, str(src), "-output", str(dst)])
    else:
        shutil.copy2(src, dst)
    os.chmod(dst, os.stat(dst).st_mode | stat.S_IWUSR | stat.S_IXUSR)


def _strip_macho(binary: Path) -> None:
    """Loại bỏ symbol cục bộ/debug không cần thiết (an toàn với thư viện động)."""
    subprocess.run(["strip", "-x", str(binary)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _get_otool_deps(binary: Path) -> List[str]:
    res = subprocess.run(["otool", "-L", str(binary)], capture_output=True, text=True)
    if res.returncode != 0:
        return []
    deps: List[str] = []
    for line in res.stdout.splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        deps.append(line.split(" (", 1)[0].strip())
    return deps


def _render_icon_1024():
    """Đọc biểu tượng PicCrop 1024×1024 từ assets/PicCrop.png (ưu tiên icon tùy chỉnh của ứng dụng)."""
    from PIL import Image

    custom_icon = ROOT / "smart_doc_studio" / "assets" / "PicCrop.png"
    if custom_icon.is_file():
        with Image.open(custom_icon) as im:
            rgba = im.convert("RGBA")
            return rgba if rgba.size == (1024, 1024) else rgba.resize((1024, 1024), Image.Resampling.LANCZOS)

    import numpy as np
    from PIL import ImageDraw

    S = 2048
    k = S / 512.0

    y = np.linspace(0.0, 1.0, S, dtype=np.float32)[:, None]
    r = np.clip((0.16 * (1.0 - y) + 0.02 * y) * 255.0, 0, 255).astype(np.uint8)
    g = np.clip((0.58 * (1.0 - y) + 0.38 * y) * 255.0, 0, 255).astype(np.uint8)
    b = np.clip((1.00 * (1.0 - y) + 0.92 * y) * 255.0, 0, 255).astype(np.uint8)
    grad = np.dstack([np.repeat(r, S, axis=1), np.repeat(g, S, axis=1), np.repeat(b, S, axis=1)])
    grad_img = Image.fromarray(grad, mode="RGB").convert("RGBA")

    mask = Image.new("L", (S, S), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([int(32 * k), int(32 * k), int(480 * k), int(480 * k)], radius=int(100 * k), fill=255)

    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    canvas.paste(grad_img, (0, 0), mask)
    draw = ImageDraw.Draw(canvas)

    doc_l, doc_t, doc_r, doc_b = int(150 * k), int(122 * k), int(362 * k), int(390 * k)
    draw.rounded_rectangle([doc_l, doc_t, doc_r, doc_b], radius=int(24 * k), fill=(255, 255, 255, 242))

    for idx in range(3):
        ly = int((198 + idx * 46) * k)
        lw = int((105 if idx == 2 else 144) * k)
        lx = int(184 * k)
        draw.rounded_rectangle([lx, ly, lx + lw, ly + int(14 * k)], radius=int(7 * k), fill=(38, 115, 235, 76))

    pad = int(24 * k)
    arm = int(34 * k)
    lw = int(14 * k)
    cl, ct, cr, cb = doc_l - pad, doc_t - pad, doc_r + pad, doc_b + pad
    white = (255, 255, 255, 238)

    def _corner(p1, p2, p3):
        draw.line([p1, p2, p3], fill=white, width=lw, joint="curve")
        rad = lw // 2
        for px, py in (p1, p2, p3):
            draw.ellipse([px - rad, py - rad, px + rad, py + rad], fill=white)

    _corner((cl, ct + arm), (cl, ct), (cl + arm, ct))
    _corner((cr - arm, ct), (cr, ct), (cr, ct + arm))
    _corner((cr, cb - arm), (cr, cb), (cr - arm, cb))
    _corner((cl + arm, cb), (cl, cb), (cl, cb - arm))

    return canvas.resize((1024, 1024), Image.Resampling.LANCZOS)


def _build_icns(icns_dst: Path) -> None:
    """Tạo file biểu tượng macOS chuẩn PicCrop.icns."""
    from PIL import Image

    icon_1024 = _render_icon_1024()
    icns_dst.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / f"{__app_name__}.iconset"
        iconset.mkdir()
        sizes = [
            (16, "icon_16x16.png"),
            (32, "icon_16x16@2x.png"),
            (32, "icon_32x32.png"),
            (64, "icon_32x32@2x.png"),
            (128, "icon_128x128.png"),
            (256, "icon_128x128@2x.png"),
            (256, "icon_256x256.png"),
            (512, "icon_256x256@2x.png"),
            (512, "icon_512x512.png"),
            (1024, "icon_512x512@2x.png"),
        ]
        for px, fname in sizes:
            resized = icon_1024 if px == 1024 else icon_1024.resize((px, px), Image.Resampling.LANCZOS)
            resized.save(iconset / fname, format="PNG")

        res = subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(icns_dst)], capture_output=True)
        if res.returncode != 0:
            icon_1024.save(icns_dst, format="ICNS")


def _prune_unused_package_dylibs(pkg_dir: Path) -> None:
    """Chỉ giữ lại các .dylib trong <pkg>/.dylibs thực sự được tham chiếu bắc cầu từ .so của gói."""
    dylibs_dir = pkg_dir / ".dylibs"
    if not dylibs_dir.is_dir():
        return

    needed: Set[str] = set()
    queue: List[Path] = [p for p in pkg_dir.rglob("*.so") if p.is_file()]
    visited: Set[Path] = set()

    while queue:
        cur = queue.pop()
        if cur in visited:
            continue
        visited.add(cur)
        for dep in _get_otool_deps(cur):
            if ".dylibs/" in dep or dep.startswith("@loader_path/"):
                name = os.path.basename(dep)
                cand = dylibs_dir / name
                if cand.exists() and name not in needed:
                    needed.add(name)
                    if cand.is_symlink():
                        target = (cand.parent / os.readlink(cand)).resolve()
                        if target.parent == dylibs_dir.resolve():
                            needed.add(target.name)
                            queue.append(target)
                    else:
                        queue.append(cand)

    for item in list(dylibs_dir.iterdir()):
        if item.name not in needed:
            try:
                item.unlink()
            except OSError:
                pass


def _embed_slim_python_runtime(python_dst: Path, arch: str) -> None:
    """Nhúng Python runtime siêu gọn: zip stdlib, lược module/CJK/curses/test thừa, strip Mach-O."""
    py_prefix = Path(sys.prefix).resolve()
    ver = f"{sys.version_info.major}.{sys.version_info.minor}"
    ver_nodot = f"{sys.version_info.major}{sys.version_info.minor}"
    py_ver_prefix_str = str(py_prefix)

    print(f"  • Nhúng Python {ver} ({arch}) chế độ siêu nhẹ…")
    (python_dst / "bin").mkdir(parents=True, exist_ok=True)
    (python_dst / "lib").mkdir(parents=True, exist_ok=True)

    # 1. Python core library & direct executable (không dùng stub wrapper)
    dst_fw_lib = python_dst / "Python"
    _thin_if_universal(py_prefix / "Python", dst_fw_lib, arch)
    _run(["install_name_tool", "-id", "@loader_path/Python", str(dst_fw_lib)])

    src_py_bin = py_prefix / "Resources" / "Python.app" / "Contents" / "MacOS" / "Python"
    if not src_py_bin.exists():
        src_py_bin = py_prefix / "bin" / f"python{ver}"
    dst_py_bin = python_dst / "bin" / "python3"
    _thin_if_universal(src_py_bin, dst_py_bin, arch)
    _run(["install_name_tool", "-change", f"{py_ver_prefix_str}/Python", "@executable_path/../Python", str(dst_py_bin)])
    py_ver_link = python_dst / "bin" / f"python{ver}"
    if not py_ver_link.exists():
        os.symlink("python3", py_ver_link)

    # 2. Chỉ giữ đúng OpenSSL dylibs cần thiết cho HTTPS (loại bỏ ncurses/form/menu/panel/zstd)
    src_lib_dir = py_prefix / "lib"
    dst_lib_dir = python_dst / "lib"
    lib_link = dst_lib_dir / f"libpython{ver}.dylib"
    if not lib_link.exists():
        os.symlink("../Python", lib_link)

    keep_dylib_prefixes = ("libssl.", "libcrypto.")
    copied_dylibs: List[Path] = []
    for item in src_lib_dir.iterdir():
        if item.is_dir() or not item.name.endswith(".dylib"):
            continue
        if not item.name.startswith(keep_dylib_prefixes):
            continue
        dst_item = dst_lib_dir / item.name
        if item.is_symlink():
            os.symlink(os.readlink(item), dst_item)
        else:
            _thin_if_universal(item, dst_item, arch)
            copied_dylibs.append(dst_item)

    for dylib in copied_dylibs:
        _run(["install_name_tool", "-id", f"@loader_path/{dylib.name}", str(dylib)])
        for dep in _get_otool_deps(dylib):
            if dep.startswith(f"{py_ver_prefix_str}/lib/"):
                dep_name = os.path.basename(dep)
                _run(["install_name_tool", "-change", dep, f"@loader_path/{dep_name}", str(dylib)])

    # 3. Nén toàn bộ stdlib cần thiết vào lib/python315.zip (nhỏ hơn ~65% và nạp nhanh hơn)
    excluded_stdlib: Set[str] = {
        "site-packages",
        "lib-dynload",
        "test",
        "tests",
        "tkinter",
        "turtledemo",
        "turtle.py",
        "idlelib",
        "ensurepip",
        "pydoc_data",
        "pydoc.py",
        "profiling",
        "unittest",
        "asyncio",
        "multiprocessing",
        "_pyrepl",
        "venv",
        "sqlite3",
        "curses",
        "dbm",
        "xmlrpc",
        "wsgiref",
        "pdb.py",
        "doctest.py",
        "tarfile.py",
        "zipapp.py",
        "mailbox.py",
        "imaplib.py",
        "poplib.py",
        "smtplib.py",
        "ftplib.py",
        "__pycache__",
        f"config-{ver}-darwin",
    }
    keep_encodings: Set[str] = {
        "__init__.py",
        "aliases.py",
        "ascii.py",
        "base64_codec.py",
        "cp1252.py",
        "cp1258.py",
        "cp437.py",
        "hex_codec.py",
        "idna.py",
        "latin_1.py",
        "mac_roman.py",
        "mbcs.py",
        "punycode.py",
        "raw_unicode_escape.py",
        "unicode_escape.py",
        "utf_8.py",
        "utf_8_sig.py",
        "utf_16.py",
        "utf_16_be.py",
        "utf_16_le.py",
        "utf_32.py",
        "utf_32_be.py",
        "utf_32_le.py",
    }

    src_stdlib = src_lib_dir / f"python{ver}"
    dst_stdlib = dst_lib_dir / f"python{ver}"
    dst_stdlib.mkdir(parents=True, exist_ok=True)
    # 3. Biên dịch bytecode optimize=2 (bỏ docstring/assert) và nén vào lib/python315.zip
    zip_path = dst_lib_dir / f"python{ver_nodot}.zip"

    with tempfile.TemporaryDirectory() as pyc_tmp:
        pyc_root = Path(pyc_tmp)
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            def _add_py(src_py: Path, rel_py: str) -> None:
                cfile = pyc_root / (rel_py + "c")
                cfile.parent.mkdir(parents=True, exist_ok=True)
                try:
                    py_compile.compile(str(src_py), cfile=str(cfile), dfile=rel_py, optimize=2, doraise=True)
                    zf.write(cfile, rel_py + "c")
                except Exception:
                    zf.write(src_py, rel_py)

            for entry in src_stdlib.iterdir():
                if entry.name in excluded_stdlib or entry.name.endswith((".pyc", ".pyo")):
                    continue
                if entry.name == "encodings" and entry.is_dir():
                    for f in entry.iterdir():
                        if f.is_file() and f.name in keep_encodings:
                            _add_py(f, f"encodings/{f.name}")
                elif entry.is_dir():
                    for root_d, dirs, files in os.walk(entry):
                        dirs[:] = [d for d in dirs if d not in ("__pycache__", "test", "tests")]
                        for fname in files:
                            if fname.endswith((".pyc", ".pyo", ".pyi")):
                                continue
                            full = Path(root_d) / fname
                            arc = str(full.relative_to(src_stdlib))
                            if full.suffix == ".py":
                                _add_py(full, arc)
                            else:
                                zf.write(full, arc)
                elif entry.is_file() and entry.suffix == ".py":
                    _add_py(entry, entry.name)

    # 4. Chỉ giữ các extension .so cần thiết trong lib-dynload (bỏ CJK codecs, curses, sqlite, zstd…)
    skip_dynload_prefixes = (
        "_tkinter",
        "_test",
        "xxlimited",
        "xxsubtype",
        "_codecs_cn",
        "_codecs_hk",
        "_codecs_iso2022",
        "_codecs_jp",
        "_codecs_kr",
        "_codecs_tw",
        "_multibytecodec",
        "_curses",
        "_sqlite3",
        "_dbm",
        "_gdbm",
        "_zstd",
        "_remote_debugging",
        "_lsprof",
        "readline",
        "termios",
        "syslog",
        "nis",
    )
    src_dyn = src_stdlib / "lib-dynload"
    dst_dyn = dst_stdlib / "lib-dynload"
    dst_dyn.mkdir(parents=True, exist_ok=True)
    for so in src_dyn.iterdir():
        if not so.is_file() or not so.name.endswith(".so"):
            continue
        if so.name.startswith(skip_dynload_prefixes):
            continue
        dst_so = dst_dyn / so.name
        _thin_if_universal(so, dst_so, arch)
        for dep in _get_otool_deps(dst_so):
            if dep.startswith(f"{py_ver_prefix_str}/lib/"):
                dep_name = os.path.basename(dep)
                _run(["install_name_tool", "-change", dep, f"@loader_path/../../{dep_name}", str(dst_so)])
            elif dep == f"{py_ver_prefix_str}/Python":
                _run(["install_name_tool", "-change", dep, "@loader_path/../../../Python", str(dst_so)])

    # 5. Đóng gói 3 thư viện xử lý ảnh (PIL, cv2, numpy) và lược bỏ phần thừa
    src_sp = src_stdlib / "site-packages"
    dst_sp = dst_stdlib / "site-packages"
    dst_sp.mkdir(parents=True, exist_ok=True)

    def _ignore_pkg_junk(dir_path: str, names: List[str]) -> Set[str]:
        base = os.path.basename(dir_path)
        drop: Set[str] = set()
        for n in names:
            if n in ("__pycache__", "tests", "test", "testing", "doc", "docs"):
                drop.add(n)
            elif n.endswith((".pyc", ".pyo", ".pyi", ".a", ".h", ".hpp", ".pxd", ".c", ".cpp")):
                drop.add(n)
            elif base == "numpy" and n in ("f2py", "distutils"):
                drop.add(n)
            elif base == "cv2" and n in ("data", "gapi", "typing", "qt", "LICENSE.txt", "LICENSE-3RD-PARTY.txt"):
                drop.add(n)
            elif base == "PIL" and (
                n.startswith(("_imagingtk", "_imagingmorph", "_imagingcms", "_imagingmath"))
                or n in (
                    "ImageTk.py",
                    "ImageQt.py",
                    "ImageShow.py",
                    "ImageWin.py",
                    "ImageGrab.py",
                    "ImageCms.py",
                    "ImageMath.py",
                    "BlpImagePlugin.py",
                    "BufrStubImagePlugin.py",
                    "CurImagePlugin.py",
                    "DcxImagePlugin.py",
                    "DdsImagePlugin.py",
                    "EpsImagePlugin.py",
                    "FitsImagePlugin.py",
                    "FliImagePlugin.py",
                    "FpxImagePlugin.py",
                    "FtexImagePlugin.py",
                    "GbrImagePlugin.py",
                    "GribStubImagePlugin.py",
                    "Hdf5StubImagePlugin.py",
                    "ImImagePlugin.py",
                    "ImtImagePlugin.py",
                    "IptcImagePlugin.py",
                    "McIdasImagePlugin.py",
                    "MicImagePlugin.py",
                    "MpegImagePlugin.py",
                    "MspImagePlugin.py",
                    "PalmImagePlugin.py",
                    "PcdImagePlugin.py",
                    "PcxImagePlugin.py",
                    "PixarImagePlugin.py",
                    "QoiImagePlugin.py",
                    "SgiImagePlugin.py",
                    "SpiderImagePlugin.py",
                    "SunImagePlugin.py",
                    "TgaImagePlugin.py",
                    "WalImagePlugin.py",
                    "WmfImagePlugin.py",
                    "XbmImagePlugin.py",
                    "XpmImagePlugin.py",
                    "XVThumbImagePlugin.py",
                )
            ):
                drop.add(n)
        return drop

    for pkg in ("PIL", "cv2", "numpy"):
        src_pkg = src_sp / pkg
        if not src_pkg.exists():
            raise RuntimeError(f"Thiếu thư viện bắt buộc '{pkg}' trong {src_sp}")
        print(f"    + Đóng gói tối gọn {pkg}…")
        dst_pkg = dst_sp / pkg
        shutil.copytree(src_pkg, dst_pkg, ignore=_ignore_pkg_junk, symlinks=True)
        _prune_unused_package_dylibs(dst_pkg)

    # 6. Strip symbol debug/cục bộ toàn bộ Mach-O để giảm mạnh kích thước file cài đặt
    print("  • Tối ưu kích thước nhị phân Mach-O (strip -x)…")
    for path in python_dst.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        if path.suffix in (".so", ".dylib") or path.name in ("python3", "Python"):
            _strip_macho(path)


def _verify_no_external_python_links(app_bundle: Path) -> None:
    bad: List[str] = []
    for path in app_bundle.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        if path.suffix in (".so", ".dylib") or path.name in ("python3", "Python", __app_name__):
            for dep in _get_otool_deps(path):
                if "/Library/Frameworks/Python.framework" in dep:
                    bad.append(f"{path}: {dep}")
    if bad:
        raise RuntimeError("Phát hiện liên kết Python ngoài bundle:\n" + "\n".join(bad[:10]))


def _clean_pycache(root: Path) -> None:
    for pc in list(root.rglob("__pycache__")):
        shutil.rmtree(pc, ignore_errors=True)
    for pyc in list(root.rglob("*.pyc")):
        try:
            pyc.unlink()
        except OSError:
            pass


def _codesign_bundle(app_bundle: Path) -> None:
    print("  • Ký số ad-hoc toàn bộ gói ứng dụng (codesign)…")
    _clean_pycache(app_bundle)
    macho_files: List[Path] = []
    for path in app_bundle.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        if path.suffix in (".so", ".dylib") or path.name in ("python3", "Python"):
            macho_files.append(path)

    for f in macho_files:
        _run(["codesign", "--force", "--sign", "-", str(f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    host = app_bundle / "Contents" / "MacOS" / __app_name__
    _strip_macho(host)
    _run(["codesign", "--force", "--sign", "-", str(host)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _run(["codesign", "--force", "--sign", "-", str(app_bundle)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _create_dmg(app_bundle: Path, dmg_path: Path, icns_path: Path) -> None:
    """Tạo file cài đặt .dmg nén LZMA (ULMO) tối ưu dung lượng nhỏ nhất trên macOS."""
    print(f"  • Đóng gói bộ cài đặt DMG nén LZMA (ULMO): {dmg_path.name}…")
    if dmg_path.exists():
        dmg_path.unlink()

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "dmg_stage"
        stage.mkdir()
        shutil.copytree(app_bundle, stage / app_bundle.name, symlinks=True)
        os.symlink("/Applications", stage / "Applications")

        if icns_path.exists():
            shutil.copy2(icns_path, stage / ".VolumeIcon.icns")

        _run([
            "hdiutil", "create",
            "-volname", __app_name__,
            "-srcfolder", str(stage),
            "-ov",
            "-format", "ULMO",
            str(dmg_path),
        ])


def build_macos() -> None:
    arch = platform.machine() or "arm64"
    dist_dir = ROOT / "dist"
    dist_dir.mkdir(exist_ok=True)

    app_bundle = dist_dir / f"{__app_name__}.app"
    if app_bundle.exists():
        shutil.rmtree(app_bundle)

    contents = app_bundle / "Contents"
    macos_dir = contents / "MacOS"
    res_dir = contents / "Resources"
    app_dir = res_dir / "app"
    python_dir = res_dir / "python"

    macos_dir.mkdir(parents=True)
    app_dir.mkdir(parents=True)

    # 1. Biên dịch Swift native AppKit + CoreServices + WKWebView host
    swift_src = ROOT / "smart_doc_studio" / "native_mac" / "SmartDocHost.swift"
    host_bin = macos_dir / __app_name__
    print(f"1/6 Biên dịch cửa sổ native macOS ({arch})…")
    _run([
        "swiftc",
        "-Osize",
        "-framework", "AppKit",
        "-framework", "CoreServices",
        "-framework", "PDFKit",
        "-framework", "Photos",
        "-framework", "WebKit",
        str(swift_src),
        "-o", str(host_bin),
    ])

    # Cập nhật đồng bộ bản dev host
    dev_host = ROOT / "smart_doc_studio" / "native_mac" / f"{__app_name__}.app" / "Contents" / "MacOS" / __app_name__
    if dev_host.parent.exists():
        shutil.copy2(host_bin, dev_host)

    # 2. Info.plist (kèm CFBundleDocumentTypes cho trình xem ảnh mặc định) & PicCrop.icns
    print("2/6 Tạo Info.plist (đăng ký định dạng ảnh) và PicCrop.icns…")
    (contents / "Info.plist").write_text(
        INFO_PLIST.format(app_name=__app_name__, version=__version__, author=__author__, email=__email__),
        encoding="utf-8",
    )
    icns_path = res_dir / f"{__app_name__}.icns"
    _build_icns(icns_path)

    # 3. Mã nguồn & giao diện PicCrop
    print("3/6 Đóng gói mã nguồn và giao diện PicCrop…")
    def _ignore_app(_d: str, names: List[str]) -> Set[str]:
        return {n for n in names if n in ("__pycache__", "native_mac") or n.endswith((".pyc", ".pyo"))}

    shutil.copytree(ROOT / "smart_doc_studio", app_dir / "smart_doc_studio", ignore=_ignore_app)
    (app_dir / "run_backend.py").write_text(RUN_BACKEND_SCRIPT, encoding="utf-8")

    # 4. Nhúng Python runtime siêu gọn
    print("4/6 Nhúng Python runtime tối gọn & thư viện xử lý ảnh…")
    _embed_slim_python_runtime(python_dir, arch)
    _verify_no_external_python_links(app_bundle)

    # 5. Ký số ad-hoc toàn bộ ứng dụng
    print("5/6 Xác thực và ký ứng dụng…")
    _codesign_bundle(app_bundle)

    if "--app-only" in sys.argv:
        print(f"\nHoàn tất đóng gói ứng dụng: {app_bundle}")
        return

    # 6. Tạo file cài đặt .dmg nén LZMA (ULMO)
    dmg_name = f"{__app_name__}-{__version__}-macOS-{arch}.dmg"
    dmg_path = dist_dir / dmg_name
    print("6/6 Tạo file cài đặt macOS (.dmg nén LZMA)…")
    _create_dmg(app_bundle, dmg_path, icns_path)

    size_mb = dmg_path.stat().st_size / (1024 * 1024)
    print(f"\nHoàn tất đóng gói macOS!")
    print(f"  • Ứng dụng độc lập : {app_bundle}")
    print(f"  • Bộ cài đặt DMG   : {dmg_path} ({size_mb:.1f} MB)")


def build_windows() -> None:
    """Đóng gói PicCrop siêu nhẹ trên Windows: PyInstaller (--onedir + optimize=2) + Inno Setup LZMA2."""
    web_src = str(ROOT / "smart_doc_studio" / "web")
    ico_path = ROOT / "windows" / "PicCrop.ico"
    if not ico_path.exists():
        ico_path.parent.mkdir(parents=True, exist_ok=True)
        _render_icon_1024().save(
            ico_path,
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )

    excludes = [
        "unittest",
        "pydoc",
        "doctest",
        "sqlite3",
        "multiprocessing",
        "xmlrpc",
        "pdb",
        "tarfile",
        "turtle",
        "turtledemo",
        "idlelib",
        "ensurepip",
        "venv",
        "numpy.f2py",
        "numpy.testing",
        "PIL.ImageTk",
        "PIL.ImageQt",
        "PIL.ImageShow",
        "PIL.ImageCms",
        "PIL.ImageMath",
        "cv2.gapi",
        "cv2.data",
    ]

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onedir",
        "--optimize",
        "2",
        "--name",
        __app_name__,
        "--icon",
        str(ico_path),
        "--add-data",
        f"{web_src};smart_doc_studio/web",
        "--collect-data",
        "webview",
        "--collect-binaries",
        "webview",
        "--collect-data",
        "clr_loader",
        "--hidden-import",
        "webview.platforms.edgechromium",
        "--hidden-import",
        "webview.platforms.winforms",
        "--hidden-import",
        "pillow_heif",
        "--collect-binaries",
        "pillow_heif",
    ]
    for mod in excludes:
        cmd.extend(["--exclude-module", mod])
    cmd.append(str(ROOT / "main.py"))

    print("1/3 Biên dịch gói PicCrop.exe tối ưu dung lượng & tốc độ khởi động…")
    _run(cmd)

    app_dir = ROOT / "dist" / __app_name__
    # Dọn dẹp file thừa (test/pyi/header) sau PyInstaller
    for pattern in ("*.pyi", "*.h", "*.hpp", "*.a", "*.lib"):
        for f in app_dir.rglob(pattern):
            try:
                f.unlink()
            except OSError:
                pass

    # 2/3 Đóng gói bản Portable ZIP
    portable_zip = ROOT / "dist" / f"{__app_name__}-{__version__}-Windows-x64-Portable.zip"
    if portable_zip.exists():
        portable_zip.unlink()
    print(f"2/3 Tạo bản Portable: {portable_zip.name}…")
    with zipfile.ZipFile(portable_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for full in app_dir.rglob("*"):
            if full.is_file():
                zf.write(full, str(Path(__app_name__) / full.relative_to(app_dir)))

    # 3/3 Tạo file cài đặt Setup.exe bằng Inno Setup 6 (nếu có sẵn ISCC.exe)
    iss_file = ROOT / "windows" / "PicCrop.iss"
    iscc_candidates = [
        shutil.which("ISCC"),
        shutil.which("iscc"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ]
    iscc = next((p for p in iscc_candidates if p and os.path.isfile(p)), None)
    if iscc and iss_file.exists():
        print("3/3 Tạo file cài đặt Windows Setup.exe (nén LZMA2/ultra64)…")
        _run([iscc, str(iss_file)])
        setup_exe = ROOT / "dist" / f"{__app_name__}-{__version__}-Windows-x64-Setup.exe"
        if setup_exe.exists():
            mb = setup_exe.stat().st_size / (1024 * 1024)
            print(f"\nHoàn tất đóng gói Windows!\n  • Bộ cài đặt Setup : {setup_exe} ({mb:.1f} MB)")
    else:
        print(
            "\nĐã tạo xong dist\\PicCrop\\PicCrop.exe và bản Portable ZIP.\n"
            "Để tạo thêm file cài đặt Setup.exe nén LZMA2, hãy cài Inno Setup 6 miễn phí (jrsoftware.org) rồi chạy lại build_windows.bat."
        )


def main() -> None:
    if sys.platform == "darwin":
        build_macos()
    else:
        build_windows()


if __name__ == "__main__":
    main()
