# 用法：在專案根目錄執行  python 測試包工具/打包_Windows.py
# 產出放在 產出/ （已 gitignore），之後把 ZIP 上傳到 GitHub Release 給同學下載。
# 改了六個 .py、requirements.txt 或 執行_Windows.bat 之後都要重新打包。
import os, shutil, sys, zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(TOOLS)                       # 專案根目錄
DEST_PARENT = os.path.join(SRC, "產出")
os.makedirs(DEST_PARENT, exist_ok=True)
PACK = os.path.join(DEST_PARENT, "新電腦測試包")
PROJ = os.path.join(PACK, "股票查詢器")

if os.path.exists(PACK):
    shutil.rmtree(PACK)
os.makedirs(os.path.join(PROJ, "測試"))

for f in ["stock_api.py", "import_database.py", "analyze_data.py", "charts.py",
          "ai_summary.py", "stock_demo_v8.py", "requirements.txt",
          "執行_Windows.bat", "README.md"]:
    shutil.copy2(os.path.join(SRC, f), os.path.join(PROJ, f))
shutil.copy2(os.path.join(SRC, "測試", "自我測試.py"), os.path.join(PROJ, "測試", "自我測試.py"))


def write_bat(name, text):
    # .bat：UTF-8 不帶 BOM（帶 BOM 第一行會壞），CRLF 換行
    with open(os.path.join(PACK, name), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(text.strip("\n") + "\n")


def write_txt(path, text):
    # 給人看的文字檔：UTF-8 with BOM + CRLF，記事本直接開不亂碼
    with open(path, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(text.strip("\n") + "\n")


write_bat("1_安裝環境.bat", r'''
@echo off
chcp 65001 >nul
cd /d "%~dp0股票查詢器"
echo ==================================================
echo   步驟 1：安裝環境（每台電腦只要做一次）
echo ==================================================
echo.

echo [1/4] 檢查 Python ...
set "PYEXE="
call :find_py
if defined PYEXE goto have_python

echo   這台還沒有 Python，改用 winget 自動安裝 Python 3.12（約 1~3 分鐘）...
where winget >nul 2>nul
if errorlevel 1 goto no_winget
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
call :find_py
if not defined PYEXE goto reopen

:have_python
"%PYEXE%" -3 -c "import sys; print('  找到 Python', sys.version.split()[0]); sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 goto too_old
"%PYEXE%" -3 -c "import tkinter" >nul 2>nul
if errorlevel 1 goto no_tk

echo.
echo [2/4] 建立專用環境 .venv（套件只裝在這個資料夾裡，不會弄亂電腦）...
if not exist ".venv\Scripts\python.exe" "%PYEXE%" -3 -m venv .venv
if not exist ".venv\Scripts\python.exe" goto fail

echo.
echo [3/4] 安裝套件 requests / pandas / matplotlib（約 1~3 分鐘）...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto pip_fail

echo.
echo [4/4] 確認全部裝好 ...
".venv\Scripts\python.exe" -c "import requests, pandas, matplotlib, tkinter, PIL; print('  pandas', pandas.__version__, '/ matplotlib', matplotlib.__version__)"
if errorlevel 1 goto fail

echo.
echo ==================================================
echo   安裝完成！接著請雙擊「2_執行測試.bat」
echo ==================================================
pause
exit /b 0

:find_py
where py >nul 2>nul
if not errorlevel 1 set "PYEXE=py"
if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Launcher\py.exe"
if not defined PYEXE if exist "%WINDIR%\py.exe" set "PYEXE=%WINDIR%\py.exe"
exit /b 0

:reopen
echo.
echo   Python 裝好了，但這個視窗還認不得它。
echo   請關掉這個視窗，再雙擊一次「1_安裝環境.bat」。
pause
exit /b 1

:no_winget
echo.
echo   這台電腦沒有 winget，請照說明檔「手動安裝 Python」那一段做，
echo   裝好後再雙擊一次「1_安裝環境.bat」。
pause
exit /b 1

:too_old
echo.
echo   Python 版本太舊（需要 3.10 以上），請照說明檔「手動安裝 Python」裝新版。
pause
exit /b 1

:no_tk
echo.
echo   這個 Python 沒有 tkinter（視窗元件）。重新安裝 Python 時，
echo   請確認有勾選「tcl/tk and IDLE」。
pause
exit /b 1

:pip_fail
echo.
echo   套件下載失敗，通常是網路問題（學校或公司網路可能擋下載）。
echo   換個網路（例如手機熱點）再雙擊一次「1_安裝環境.bat」。
pause
exit /b 1

:fail
echo.
echo   安裝沒有成功，請把這個視窗截圖回報。
pause
exit /b 1
''')

write_bat("2_執行測試.bat", r'''
@echo off
chcp 65001 >nul
cd /d "%~dp0股票查詢器"
if not exist ".venv\Scripts\python.exe" goto not_installed
set PYTHONIOENCODING=utf-8
if not exist "..\測試結果" mkdir "..\測試結果"

echo ==================================================
echo   步驟 2-1：自我測試 21 項（約 1 分鐘，需要網路）
echo   中間會閃出程式視窗，是正常的，不用理它
echo ==================================================
".venv\Scripts\python.exe" "測試\自我測試.py" > "..\測試結果\自我測試結果.txt" 2>&1
type "..\測試結果\自我測試結果.txt"

echo.
echo ==================================================
echo   步驟 2-2：自動截圖（約 30 秒）
echo   程式會自己查「台積電 近一季」並截下每一頁，
echo   程式視窗會自己打開、截完自己關掉，不用理它
echo ==================================================
".venv\Scripts\python.exe" "..\自動截圖.py" "..\測試結果"

echo.
echo ==================================================
echo   測試跑完了！結果都在「測試結果」資料夾（已幫你打開）
echo   請照說明檔「步驟 3」看一下截圖
echo ==================================================
start "" explorer "..\測試結果"
pause
exit /b 0

:not_installed
echo 還沒安裝環境，請先雙擊「1_安裝環境.bat」。
pause
exit /b 1
''')

write_bat("3_開啟程式.bat", r'''
@echo off
chcp 65001 >nul
cd /d "%~dp0股票查詢器"
if not exist ".venv\Scripts\pythonw.exe" goto not_installed
start "" ".venv\Scripts\pythonw.exe" stock_demo_v8.py
exit /b 0

:not_installed
echo 還沒安裝環境，請先雙擊「1_安裝環境.bat」。
pause
exit /b 1
''')

with open(os.path.join(PACK, "自動截圖.py"), "w", encoding="utf-8", newline="\n") as f:
    f.write(open(os.path.join(TOOLS, "自動截圖_Windows.py"), encoding="utf-8").read())

write_txt(os.path.join(PACK, "請先看我_安裝與測試步驟.txt"), r'''
股票查詢器 V8 — 全新 Windows 電腦安裝與測試步驟
==================================================

這包是給「什麼都還沒裝」的 Windows 電腦用的。
照著做大概 10 分鐘，全程只要雙擊三個檔案。


【需要準備】
  ・Windows 10 或 11
  ・可以上網（裝 Python、裝套件、程式抓股價都要網路）
  ・約 1 GB 硬碟空間
  ・不需要任何帳號或 API 金鑰


【步驟 0：解壓縮】
  1. 把「新電腦測試包.zip」複製到新電腦，建議放桌面
  2. 在 ZIP 上按右鍵 →「全部解壓縮」
     ⚠ 一定要先解壓縮。直接在 ZIP 裡面點兩下 .bat 會跑不起來


【步驟 1：安裝環境】→ 雙擊「1_安裝環境.bat」
  它會自動做這四件事：
    (1) 檢查有沒有 Python，沒有的話用 winget 自動裝 Python 3.12
    (2) 在「股票查詢器」資料夾裡建一個專用環境 .venv
    (3) 安裝 requests、pandas、matplotlib 三個套件
    (4) 確認全部都能用
  最後看到「安裝完成！」就成功了。

  可能遇到的畫面：
    ・藍色視窗「Windows 已保護您的電腦」
        → 點「其他資訊」→「仍要執行」
    ・跳出「是否允許此 App 變更您的裝置」
        → 按「是」（安裝 Python 時會出現）
    ・顯示「請關掉這個視窗，再雙擊一次」
        → 剛裝好 Python，照做就好，這是正常的


【步驟 2：執行測試】→ 雙擊「2_執行測試.bat」
  分兩段，全部約 2 分鐘：
    2-1 自我測試：跑 21 項檢查，最後要看到「>>> 全部通過」
    2-2 自動截圖：程式會自己查「台積電 近一季」，把每一頁都截下來
        程式視窗會自己打開、截完自己關掉，這段時間可以做別的事
  跑完會自動打開「測試結果」資料夾。


【步驟 3：用眼睛檢查截圖】
  打開「測試結果\截圖」，逐張看下面幾點，有問題就記下是哪一張：

    □ 中文字都正常，沒有出現「□□□」空心方框
    □ 01_查詢總覽：有「漲跌分析」「籌碼分析」等段落和數字
    □ 03_三大法人：表格有數字，買超紅色、賣超綠色
    □ 07_圖表_日K線：最上面的大標題「台積電（2330）近一季」、
                     小標題「日 K 線圖（含 MA5…）」、MA5／MA20／MA60 圖例
                     三行要分開，不能疊在一起   ← 這次修正的重點
    □ 10_圖表_圓餅：圓餅和右邊的說明文字沒有互相蓋住
    □ 11_圖表_四張一起看：四張圖都有畫出來、沒有重疊

  也可以雙擊「3_開啟程式.bat」自己操作看看：
    輸入 2330 或「台積電」→ 選期間 → 按「查詢」，
    等 3~15 秒（會有「查詢中」提示，不是當機）。


【步驟 4：回報結果】
  把整個「測試結果」資料夾壓縮起來傳回來就好，裡面有：
    ・自我測試結果.txt   21 項測試的完整輸出
    ・環境資訊.txt       Windows 版本、螢幕縮放、Python 和套件版本、字體
    ・截圖\              11 張截圖


==================================================
疑難排解
==================================================

■ 手動安裝 Python（winget 失敗、或提示要手動裝時才需要）
  1. 打開 https://www.python.org/downloads/windows/
  2. 下載 Python 3.12 的「Windows installer (64-bit)」
  3. 執行安裝檔，第一個畫面：
       ☑ 勾選最下面的「Add python.exe to PATH」
       然後按「Install Now」（預設就會裝 tkinter，不用另外勾）
  4. 裝完後再雙擊「1_安裝環境.bat」

■ 打 python 指令時跳出 Microsoft Store
  那是 Windows 內建的假捷徑，不用理它。這包的 .bat 都用 py 啟動器，
  不會被它影響。

■ 安裝套件失敗（pip 出現一堆紅字、SSL、timeout）
  通常是學校或公司網路擋下載。改用手機熱點再跑一次步驟 1。

■ 自我測試有幾項「失敗」
  先確認網路正常再跑一次（證交所偶爾會慢或暫時擋太頻繁的請求）。
  還是失敗就把「測試結果」整包傳回來。

■ 防毒軟體擋 .bat
  選「允許」或「信任」。這三個 .bat 都只在這個資料夾裡安裝和執行，
  可以用記事本打開看內容。

■ 想要整個移除
  直接刪掉整個資料夾即可。Python 本身可以在
  「設定 → 應用程式」裡解除安裝。
''')

zpath = os.path.join(DEST_PARENT, "新電腦測試包.zip")
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk(PACK):
        dirs[:] = [d for d in dirs if d not in (".venv", "__pycache__", "測試結果")]
        for fn in files:
            full = os.path.join(root, fn)
            z.write(full, os.path.join("新電腦測試包", os.path.relpath(full, PACK)))
with zipfile.ZipFile(zpath) as z:
    names = z.namelist()
    assert all(i.flag_bits & 0x800 for i in z.infolist()
               if any(ord(c) > 127 for c in i.filename)), "中文檔名會亂碼"
print("ZIP ok", len(names), "files")
for n in names:
    print(" ", n)
