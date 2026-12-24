@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
setlocal

echo ============================================================
echo   PicCrop - Dong goi bo cai dat Windows x64 (100%% Offline)
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay Python 3. Hay cai Python 3.11+ tu python.org va tick "Add Python to PATH".
    pause
    exit /b 1
)

echo [1/3] Tao moi truong build sach (.venv_win_build)...
if not exist ".venv_win_build" (
    python -m venv .venv_win_build
)
call .venv_win_build\Scripts\activate.bat

echo [2/3] Cai dat thu vien toi gian (dung opencv-python-headless de giam ~30MB)...
python -m pip install --upgrade pip >nul
pip install pillow pillow-heif numpy opencv-python-headless pywebview pyinstaller

echo [3/3] Bien dich PicCrop.exe & tao bo cai dat Windows...
python build.py

if errorlevel 1 (
    echo [LOI] Bien dich that bai!
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   HOAN TAT! Kiem tra thu muc dist\ :
echo   - dist\PicCrop-1.0.0-Windows-x64-Setup.exe (neu da cai Inno Setup 6)
echo   - dist\PicCrop-1.0.0-Windows-x64-Portable.zip
echo   - dist\PicCrop\PicCrop.exe
echo ============================================================
pause
