@echo off
chcp 65001 >nul
rem 股票查詢器 - Windows 啟動檔（點兩下執行）
rem 第一次使用前請先在命令提示字元執行：pip install -r requirements.txt
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 stock_demo_v8.py
) else (
    python stock_demo_v8.py
)

if errorlevel 1 (
    echo.
    echo 程式沒有正常啟動。請確認：
    echo   1. 已安裝 Python 3.10 以上
    echo   2. 已執行 pip install -r requirements.txt
    echo.
    pause
)
