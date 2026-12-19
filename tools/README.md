# tools：設計檢查與計算工具

不用打開 KiCad，就能讀原理圖與電路板、跑 DRC、做射頻計算、查規格書。這些腳本是整理 v1 天線與打樣文件時使用的工具，結果都已寫進 `docs/`。

## 1. 環境設定

需要 Python 3.10 以上與 [uv](https://docs.astral.sh/uv/)（也可用一般 `venv` + `pip`）。在專案根目錄執行：

```powershell
uv venv .venv --python 3.13
uv pip install --python .venv -r tools/requirements.txt
```

之後用 `.venv\Scripts\python.exe`（macOS／Linux：`.venv/bin/python`）執行下面的指令。`.venv/` 已列入 `.gitignore`。

Windows 輸出中文時，加上 `-X utf8`，或先設定環境變數 `PYTHONIOENCODING=utf-8`。

**kicad-cli**：`drc_summary.py` 與 `hardware/kicad/scripts/export_jlc.py` 需要 KiCad 10 附帶的 `kicad-cli`。腳本會依序尋找 `--kicad-cli` 參數、環境變數 `KICAD_CLI`、`PATH`，以及常見安裝路徑。找不到時請設定：

```powershell
$env:KICAD_CLI = "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
```

## 2. 工具一覽

| 腳本 | 用途 | 需要 |
| --- | --- | --- |
| `kicad/sch_summary.py` | 原理圖零件表（值、封裝、LCSC 料號、DNP）、網路標籤、圖上註解；列出缺 LCSC 料號的零件 | sexpdata |
| `kicad/pcb_summary.py` | 電路板資訊、零件座標、焊墊座標與網路、某點附近的零件、匯出 JSON | sexpdata |
| `kicad/drc_summary.py` | 以 kicad-cli 跑 DRC，依類型統計並列出錯誤位置 | kicad-cli |
| `rf/gcpw_calc.py` | 50 Ω 帶地共面波導線寬、導波波長、地孔間距上限 | — |
| `rf/link_budget.py` | BLE 連結預算與理論距離表，可輸出圖表 | matplotlib（僅 `--plot`） |
| `pdf_grep.py` | 以正規表示式搜尋規格書 PDF，或印出指定頁文字 | pypdf |
| `kicad_mcp/` | 給 AI 助理用的 KiCad MCP server（唯讀）：即時讀 PCB 編輯器、DRC、原理圖、嘉立創選料，見 [kicad_mcp/README.md](kicad_mcp/README.md) | mcp、kicad-python |
| `../hardware/kicad/scripts/export_jlc.py` | 一鍵產生嘉立創 Gerber、鑽孔、BOM、CPL | kicad-cli |

`kicad/kicad_common.py` 是共用函式（讀 S-expression、座標轉換、找 kicad-cli），不需直接執行。

## 3. 常用指令

```powershell
# 原理圖零件與缺料號檢查；--csv 另存零件表
.venv\Scripts\python.exe -X utf8 tools\kicad\sch_summary.py
.venv\Scripts\python.exe -X utf8 tools\kicad\sch_summary.py --csv parts.csv

# 電路板概況：板形、板厚、正反面零件數、走線／過孔／鋪銅數、缺 courtyard 的封裝
.venv\Scripts\python.exe tools\kicad\pcb_summary.py info

# 零件座標、焊墊與網路、某點 5 mm 內的零件
.venv\Scripts\python.exe tools\kicad\pcb_summary.py parts
.venv\Scripts\python.exe tools\kicad\pcb_summary.py pads AE1 U2
.venv\Scripts\python.exe tools\kicad\pcb_summary.py near 124.5 132.3 5

# DRC（使用 .kicad_pro 內的規則）；--all 連警告一起列
.venv\Scripts\python.exe -X utf8 tools\kicad\drc_summary.py

# 射頻計算
.venv\Scripts\python.exe tools\rf\gcpw_calc.py
.venv\Scripts\python.exe tools\rf\gcpw_calc.py --check 0.6 0.2 --er 4.5
.venv\Scripts\python.exe tools\rf\link_budget.py
.venv\Scripts\python.exe tools\rf\link_budget.py --gain -7 --loss 1   # 量到實際天線增益後代入
.venv\Scripts\python.exe tools\rf\link_budget.py --plot docs\img\rf-link-budget.png

# 規格書搜尋
.venv\Scripts\python.exe -X utf8 tools\pdf_grep.py docs\datasheet\CH592DS1.PDF "dBm|灵敏度"
.venv\Scripts\python.exe -X utf8 tools\pdf_grep.py docs\datasheet\CH592DS1.PDF --page 122

# 嘉立創下單檔（輸出在 hardware\kicad\production\，不進 git）
.venv\Scripts\python.exe hardware\kicad\scripts\export_jlc.py
```

## 4. 注意事項

- **座標**：`pcb_summary.py` 輸出 KiCad 電路板座標（mm，y 向下），與 KiCad 狀態列顯示一致。焊墊座標已計入封裝旋轉。
- **KiCad 開著時**：腳本讀的是磁碟上的檔案。在 KiCad 裡還沒存檔的修改讀不到；在 KiCad 改了規則就要先存檔，再跑 DRC。
- **修改 `.kicad_pro`**：如果用腳本或文字編輯器改規則，要先關閉 KiCad，否則 KiCad 存檔時會蓋回它記憶體中的設定。
- **`gcpw_calc.py`**：只是解析公式，沒有計入綠漆的影響。下單前請用嘉立創阻抗計算器再確認。
- **`link_budget.py`**：情境 B／C 的天線增益是估計值。打樣後請用手機量 1 m 的 RSSI 回推實際增益，方法見 `docs/rf-link-budget.md` 第 6 節。
- **`docs/antenna-layout-guide.html`**：頁面內嵌了 `pcb_summary.py json` 匯出的焊墊資料，建議幾何（淨空區、饋線、地孔）則寫死在頁面腳本裡。板子改版後，要重新匯出 JSON，替換頁面中的 `const D=` 資料，並依新位置調整腳本開頭的常數。
- **舊腳本**：`hardware/kicad/scripts/` 內的 `gen_pcb.py`、`gen_sch.py`、`pcb_route.py` 等是早期 35 × 45 mm 版本用的腳本，內含其他電腦的絕對路徑，不適用目前的 26 mm 圓板。
