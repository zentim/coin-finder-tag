# 電路板佈局進度與交接

最後更新：2026-12-19（分支 `wip-layout`）

## 1. 目前狀態

- 電路板改為 **Ø26 mm 圓板**，雙層、板厚 1.0 mm（commit `86cf8ad` placement v0.1）。
- 零件已擺放，**尚未佈線、未鋪銅、無過孔**（82 條未連線）。
- 正面 30 顆、背面 7 顆（BT3、USB2、Q1、U1、C6、C7、R3）。
- 天線已由 PCB 倒 F 天線改為晶片天線 Johanson 2450AT18A100E（AE1），匹配為 π 型（C15、R2、C14）。
- DRC 規則已依嘉立創雙層板製程更新（commit `f044e66`）。
- DRC（KiCad 10.0.8 命令列）：錯誤 12 個（銅到板邊 7、孔間隙 5），絲印警告 166 個，原理圖一致性 0 問題。

> 本文件前一版描述的是舊的 35 × 45 mm 方板（已佈線），已不適用。

## 2. 待解決問題（依優先順序）

| # | 問題 | 說明 | 參考 |
| --- | --- | --- | --- |
| 1 | USB 座與電池重疊 | USB2 與 BT3 都在背面，USB 焊墊距電池中心 7–9 mm（電池半徑 10 mm）。JLC 封裝缺 courtyard，DRC 抓不到 | antenna-layout-guide.html 圖 1 |
| 2 | 背面零件 | 經濟型 PCBA 只能單面；建議全部移到正面，電池座可自行手焊 | jlc-ordering-guide.md 第 2 節 |
| 3 | 天線封裝與方向 | 焊墊 1.2 × 1.8 mm、內距 1.7 mm，規格書為 0.8 × 1.6 mm、內距 2.6 mm；饋入腳朝外；第 2 腳壓板邊 | antenna-layout.md 第 3、4 節 |
| 4 | 電池距天線約 2 mm | 規格書要求 > 4 mm。26 mm 板最多改善到約 2.9 mm；27 mm 板可達約 4.4 mm | antenna-layout-guide.html |
| 5 | 匹配元件位置 | R2、C15 離天線 15 mm，應集中到天線饋入端；建議改 T 型 | antenna-layout.md 第 3.3 節 |
| 6 | BOM 欄位 | D3 無 LCSC 號；11 顆被動元件的型號欄位仍是舊 0603 型號（LCSC 號正確，不影響貼片） | jlc-ordering-guide.md 第 4.3 節 |
| 7 | 板邊間隙 | SW3、SW5、SW6、X1、BT3 接點距板邊 0–0.28 mm | `tools/kicad/drc_summary.py` |
| 8 | SW4 貼近 USB 定位孔 | 0.11 mm | 同上 |
| 9 | 文件不一致 | hardware-design.md 第 5 節、requirements.md 仍寫 PCB 倒 F 天線、35 × 45 mm | — |

## 3. 下一步

1. 決定機構：板徑（26 或 27 mm）、USB 位置（或改測試點）、電池座方向與位置。
2. 依 [antenna-layout-guide.html](antenna-layout-guide.html) 重擺天線區：換封裝、旋轉 AE1、雙層禁布區、匹配元件集中。
3. 背面零件移到正面，修板邊間隙。
4. 佈線：先射頻饋線（GCPW 0.60 / 0.20 mm）、晶振、DC-DC，再其餘訊號；鋪雙面 GND，依指南打地孔。
5. DRC 清到 0 錯誤；補 JLC 封裝的 courtyard。
6. 補 D3 料號、更新型號欄位；執行 `export_jlc.py`，上傳嘉立創預覽並核對零件方向。
7. 同步 hardware-design.md、requirements.md。

## 4. 文件與工具

| 檔案 | 內容 |
| --- | --- |
| [antenna-layout.md](antenna-layout.md) | 晶片天線淨空區與佈局要求、目前 PCB 核對 |
| [antenna-layout-guide.html](antenna-layout-guide.html) | 圖解：PCB 現況與問題、建議天線區、地孔、DRC 規則對照嘉立創（另有私人 artifact 版本） |
| [rf-link-budget.md](rf-link-budget.md) | 理論傳輸距離、發射功率與電池取捨、RSSI 驗證方法 |
| [jlc-ordering-guide.md](jlc-ordering-guide.md) | 嘉立創打樣與 SMT 組裝流程、費用、BOM 檢查結果 |
| `datasheet/Johanson_*.pdf` | 天線規格書（新版、舊版）與佈局應用筆記 |
| [../tools/README.md](../tools/README.md) | 讀圖、DRC、射頻計算、PDF 搜尋工具說明 |
| [kicad-mcp-design.md](kicad-mcp-design.md) | KiCad MCP server 設計；第一階段（唯讀）在 `tools/kicad_mcp/`，Claude Code 開啟專案即自動載入 |
| `../hardware/kicad/scripts/export_jlc.py` | 一鍵產生嘉立創下單檔 |

## 5. 環境

- KiCad 10.0.8（`kicad-cli` 用於 DRC 與匯出）。
- Python 工具：見 [tools/README.md](../tools/README.md)，用 uv 建立 `.venv`。
- 修改 `.kicad_pro` 規則前先關閉 KiCad，否則會被 KiCad 存檔蓋回。
