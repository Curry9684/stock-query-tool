# 用法：在專案根目錄執行  python 測試包工具/打包_mac.py
# 產出放在 產出/ （已 gitignore），之後把 ZIP 上傳到 GitHub Release 給同學下載。
# 改了六個 .py、requirements.txt 或 執行_Windows.bat 之後都要重新打包。
import os, shutil, sys, zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(TOOLS)                       # 專案根目錄
DEST_PARENT = os.path.join(SRC, "產出")
os.makedirs(DEST_PARENT, exist_ok=True)
SHOT_SCRIPT = os.path.join(TOOLS, "自動截圖_mac.py")
NAME = "新電腦測試檔_mac版"
PACK = os.path.join(DEST_PARENT, NAME)
PROJ = os.path.join(PACK, "股票查詢器")

if os.path.exists(PACK):
    shutil.rmtree(PACK)
os.makedirs(os.path.join(PROJ, "測試"))

for f in ["stock_api.py", "import_database.py", "analyze_data.py", "charts.py",
          "ai_summary.py", "stock_demo_v8.py", "requirements.txt", "執行_Windows.bat", "README.md"]:
    shutil.copy2(os.path.join(SRC, f), os.path.join(PROJ, f))
shutil.copy2(os.path.join(SRC, "測試", "自我測試.py"), os.path.join(PROJ, "測試", "自我測試.py"))
shutil.copy2(SHOT_SCRIPT, os.path.join(PACK, "自動截圖.py"))

EXEC = set()


def write_cmd(name, text):
    # .command：UTF-8、LF 換行（CRLF 在 macOS 的 bash 會壞），之後打包時設成可執行
    with open(os.path.join(PACK, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text.strip("\n") + "\n")
    EXEC.add(name)


COMMON = r'''#!/bin/bash
# 股票查詢器 macOS 測試包
cd "$(dirname "$0")/股票查詢器" || exit 1

# Apple Silicon 上強制用 arm64 執行，避免被 Rosetta 用 x86_64 跑起來、跟 arm64 套件不合而閃退
# （判斷不能用 uname -m，它在 Rosetta 底下會謊報 x86_64）
ARCH=""
if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ]; then ARCH="arch -arm64"; fi
VPY=".venv/bin/python"
'''

write_cmd("1_安裝環境.command", COMMON + r'''
PKG_URL="https://www.python.org/ftp/python/3.12.10/python-3.12.10-macos11.pkg"

echo "=================================================="
echo "  步驟 1：安裝環境（每台電腦只要做一次）"
echo "=================================================="
echo

# 只用 python.org 的 Python：它內建 tkinter（視窗元件）。
# Mac 內建的 /usr/bin/python3 版本太舊，Homebrew 的 Python 預設沒有 tkinter，都不用。
find_py() {
  PY=""
  for v in 3.12 3.13 3.11 3.10 3.14; do
    p="/Library/Frameworks/Python.framework/Versions/$v/bin/python$v"
    if [ -x "$p" ] && $ARCH "$p" -c "import tkinter" >/dev/null 2>&1; then
      PY="$p"; return 0
    fi
  done
  return 1
}

echo "[1/4] 檢查 Python ..."
if ! find_py; then
  echo "  這台還沒有可用的 Python，現在下載官方安裝檔（約 45 MB）..."
  TMP_PKG="$(mktemp -d)/python-3.12.10.pkg"
  if ! curl -fL --progress-bar -o "$TMP_PKG" "$PKG_URL"; then
    echo
    echo "  下載失敗，請檢查網路，或照說明檔「手動安裝 Python」那一段做。"
    read -r -p "按 Enter 關閉..." _; exit 1
  fi
  echo
  echo "  ▶ 等一下會跳出 Python 安裝程式，請一路按「繼續」→「同意」→「安裝」，"
  echo "    中間要輸入這台 Mac 的開機密碼。"
  echo "  ▶ 看到「安裝成功」後按「關閉」，再回到這個視窗按 Enter。"
  open "$TMP_PKG"
  read -r -p "  裝好了請按 Enter 繼續..." _
  if ! find_py; then
    echo
    echo "  還是找不到 Python。請確認安裝有完成，再雙擊一次「1_安裝環境.command」。"
    read -r -p "按 Enter 關閉..." _; exit 1
  fi
fi
$ARCH "$PY" -c "import sys; print('  找到 Python', sys.version.split()[0])"

echo
echo "[2/4] 建立專用環境 .venv（套件只裝在這個資料夾裡，不會弄亂電腦）..."
if [ ! -x "$VPY" ]; then
  $ARCH "$PY" -m venv .venv || { echo "  建立失敗，請把這個視窗截圖回報。"; read -r -p "按 Enter 關閉..." _; exit 1; }
fi

echo
echo "[3/4] 安裝套件 requests / pandas / matplotlib（約 1~3 分鐘）..."
if ! $ARCH "$VPY" -m pip install --disable-pip-version-check -r requirements.txt; then
  echo
  echo "  套件下載失敗，通常是網路問題（學校或公司網路可能擋下載）。"
  echo "  換個網路（例如手機熱點）再雙擊一次「1_安裝環境.command」。"
  read -r -p "按 Enter 關閉..." _; exit 1
fi

echo
echo "[4/4] 確認全部裝好 ..."
if ! $ARCH "$VPY" -c "import requests, pandas, matplotlib, tkinter; print('  pandas', pandas.__version__, '/ matplotlib', matplotlib.__version__)"; then
  echo "  安裝沒有成功，請把這個視窗截圖回報。"
  read -r -p "按 Enter 關閉..." _; exit 1
fi

echo
echo "=================================================="
echo "  安裝完成！接著請雙擊「2_執行測試.command」"
echo "=================================================="
read -r -p "按 Enter 關閉..." _
''')

write_cmd("2_執行測試.command", COMMON + r'''
if [ ! -x "$VPY" ]; then
  echo "還沒安裝環境，請先雙擊「1_安裝環境.command」。"
  read -r -p "按 Enter 關閉..." _; exit 1
fi
mkdir -p "../測試結果"

echo "=================================================="
echo "  步驟 2-1：自我測試 21 項（約 1 分鐘，需要網路）"
echo "  中間會閃出程式視窗，是正常的，不用理它"
echo "=================================================="
$ARCH "$VPY" "測試/自我測試.py" 2>&1 | tee "../測試結果/自我測試結果.txt"

echo
echo "=================================================="
echo "  步驟 2-2：自動截圖（約 30 秒）"
echo "  程式視窗會自己打開、截完自己關掉，這段時間請不要動滑鼠"
echo "=================================================="
$ARCH "$VPY" "../自動截圖.py" "../測試結果"

echo
echo "=================================================="
echo "  測試跑完了！結果都在「測試結果」資料夾（已幫你打開）"
echo "  請照說明檔「步驟 3」看一下截圖"
echo "=================================================="
open "../測試結果"
read -r -p "按 Enter 關閉..." _
''')

write_cmd("3_開啟程式.command", COMMON + r'''
if [ ! -x "$VPY" ]; then
  echo "還沒安裝環境，請先雙擊「1_安裝環境.command」。"
  read -r -p "按 Enter 關閉..." _; exit 1
fi
echo "股票查詢器執行中。用完把程式視窗關掉，這個終端機視窗就可以關了。"
$ARCH "$VPY" stock_demo_v8.py
''')

with open(os.path.join(PACK, "請先看我_安裝與測試步驟.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write(r'''股票查詢器 V8 — 全新 Mac 安裝與測試步驟
==================================================

這包是給「什麼都還沒裝」的 Mac 用的。
照著做大概 10～15 分鐘，主要就是雙擊三個檔案。
Intel 和 Apple Silicon（M1～M4）的 Mac 都能用。


【需要準備】
  ・macOS 11（Big Sur）以上
  ・可以上網（裝 Python、裝套件、程式抓股價都要網路）
  ・約 1 GB 硬碟空間
  ・這台 Mac 的開機密碼（安裝 Python 時要輸入）
  ・不需要任何帳號或 API 金鑰


【步驟 0：解壓縮＋解除封鎖】（很重要，只要做一次）
  1. 把「新電腦測試檔_mac版.zip」放到「桌面」，雙擊解壓縮
  2. 從網路、LINE、AirDrop 拿到的檔案，macOS 會擋著不讓雙擊執行。
     最簡單的解法：打開「終端機」（啟動台 → 其他 → 終端機），
     把下面這一行整行複製貼上，按 Enter：

       xattr -dr com.apple.quarantine ~/Desktop/新電腦測試檔_mac版

     沒有任何訊息就是成功了。

  ※ 如果不想用終端機：雙擊 .command 被擋時，
     到「系統設定 → 隱私權與安全性」，往下拉找到被擋的檔名，
     按「強制打開」或「仍要打開」。三個 .command 都要各做一次。


【步驟 1：安裝環境】→ 雙擊「1_安裝環境.command」
  它會自動做這四件事：
    (1) 檢查有沒有 Python，沒有的話自動下載官方 Python 3.12
        → 會跳出安裝程式：一路按「繼續」→「同意」→「安裝」，輸入開機密碼
        → 看到「安裝成功」按「關閉」，回到黑色視窗按 Enter
    (2) 在「股票查詢器」資料夾裡建一個專用環境 .venv
    (3) 安裝 requests、pandas、matplotlib 三個套件
    (4) 確認全部都能用
  最後看到「安裝完成！」就成功了。


【步驟 2：執行測試】→ 雙擊「2_執行測試.command」
  分兩段，全部約 2 分鐘：
    2-1 自我測試：跑 21 項檢查，最後要看到「>>> 全部通過」
    2-2 自動截圖：程式會自己查「台積電 近一季」，把每一頁都截下來
        ⚠ 截圖時請不要動滑鼠、不要切換到別的視窗
  跑完會自動打開「測試結果」資料夾。

  ⚠ 第一次截圖時，macOS 可能會問「終端機想要錄製這部電腦的螢幕」
     → 按「打開系統設定」，在「螢幕與系統錄音」裡把「終端機」打開，
       然後再雙擊一次「2_執行測試.command」。
     沒給權限的話，「截圖」資料夾裡只會拍到桌面、看不到程式。
     不過「圖表原檔」資料夾一定拿得到，不受影響。


【步驟 3：用眼睛檢查截圖】
  打開「測試結果\截圖」，逐張看下面幾點，有問題就記下是哪一張：

    □ 中文字都正常，沒有出現「□□□」空心方框
    □ 01_查詢總覽：有「漲跌分析」「籌碼分析」等段落和數字
    □ 03_三大法人：表格有數字，買超紅色、賣超綠色
    □ 07_圖表_日K線：最上面的大標題「台積電（2330）近一季」、
                     小標題「日 K 線圖（含 MA5…）」、MA5／MA20／MA60 圖例
                     三行要分開，不能疊在一起
    □ 10_圖表_圓餅：圓餅和右邊的說明文字沒有互相蓋住
    □ 11_圖表_四張一起看：四張圖都有畫出來、沒有重疊

  也可以雙擊「3_開啟程式.command」自己操作看看：
    輸入 2330 或「台積電」→ 選期間 → 按「查詢」，
    等 3~15 秒（會有「查詢中」提示，不是當機）。
    ※ 用這個方式開，終端機視窗會一直留著，程式關掉後再把它關掉就好。


【步驟 4：回報結果】
  把整個「測試結果」資料夾壓縮起來（右鍵 →「壓縮」）傳回來就好，裡面有：
    ・自我測試結果.txt   21 項測試的完整輸出
    ・環境資訊.txt       macOS 版本、晶片、Python 和套件版本、字體
    ・截圖/              11 張視窗截圖
    ・圖表原檔/          5 張圖表 PNG


==================================================
疑難排解
==================================================

■ 手動安裝 Python（自動下載失敗時）
  1. 打開 https://www.python.org/downloads/macos/
  2. 下載 Python 3.12.10 的「macOS 64-bit universal2 installer」
  3. 雙擊安裝，一路按「繼續」→「安裝」
  4. 裝完再雙擊「1_安裝環境.command」

■ 雙擊 .command 只打開文字編輯器，沒有執行
  檔案的執行權限不見了（通常是被其他壓縮軟體解壓縮）。打開終端機，貼上：
    chmod +x ~/Desktop/新電腦測試檔_mac版/*.command

■ 已經用 Homebrew 裝過 Python
  不衝突。這包只會用 python.org 的 Python，因為 Homebrew 的版本預設沒有 tkinter。

■ 安裝套件失敗（一堆紅字、SSL、timeout）
  通常是學校或公司網路擋下載。改用手機熱點再跑一次步驟 1。

■ 自我測試有幾項「失敗」
  先確認網路正常再跑一次（證交所偶爾會慢或暫時擋太頻繁的請求）。
  還是失敗就把「測試結果」整包傳回來。

■ 第 4 段測試寫「這台是 macOS」
  那行是固定的文字，不影響結果。

■ 想要整個移除
  直接把整個資料夾丟到垃圾桶即可。
  Python 本身在「應用程式 → Python 3.12」，連同資料夾一起刪除即可。
''')

zpath = os.path.join(DEST_PARENT, NAME + ".zip")
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk(PACK):
        dirs[:] = [d for d in dirs if d not in (".venv", "__pycache__", "測試結果")]
        for fn in files:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, PACK).replace(os.sep, "/")
            info = zipfile.ZipInfo(NAME + "/" + rel)
            info.create_system = 3                       # 標成 Unix，macOS 才會套用權限
            mode = 0o755 if rel in EXEC else 0o644
            info.external_attr = (0o100000 | mode) << 16  # 一般檔案 + 權限
            info.compress_type = zipfile.ZIP_DEFLATED
            info.flag_bits |= 0x800                       # 檔名是 UTF-8
            with open(full, "rb") as fh:
                z.writestr(info, fh.read())

with zipfile.ZipFile(zpath) as z:
    infos = z.infolist()
    assert all(i.flag_bits & 0x800 for i in infos), "中文檔名會亂碼"
    for i in infos:
        if i.filename.endswith(".command"):
            assert (i.external_attr >> 16) & 0o111, i.filename + " 沒有執行權限"
            assert b"\r\n" not in z.read(i), i.filename + " 是 CRLF"
print("ZIP ok", len(infos), "files")
