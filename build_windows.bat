@echo off
REM Run this on Windows with Python 3.10+ installed (tick "Add to PATH" in the Python installer)
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconsole --onefile --name FastDM --collect-all yt_dlp --hidden-import pystray._win32 main.py
echo.
echo Done. Your program: dist\FastDM.exe
echo Tip: put ffmpeg.exe next to FastDM.exe to enable merging video+audio and MP3.
pause
