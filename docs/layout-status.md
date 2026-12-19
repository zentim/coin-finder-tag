# 電路板佈局進度與交接

> **B 版（27 mm，保留 USB-C）進行中，分支 `layout-b-usb-tag`。** 本節為最新狀態；下方「舊版內容」為 `wip-layout` 26 mm 版的紀錄，僅供參考。

## B 版目前進度（最後更新：2026-12-19 16:20 台北時間）

| 步驟 | 狀態 |
| --- | --- |
| 原理圖 B 版 | 完成（commit `759fb0c`） |
| 電路板同步原理圖 | 完成，原理圖一致性 0 差異 |
| 27 mm 擺件 | **進行中**：新增零件（D1、D2、TP1–TP7、新 USB2、新 D3）暫放在板外 (100, 100)，尚未擺入 |
| 天線段佈線 | 未開始 |
| DRC、板圖、文件 | 未開始 |

### 已定決策

詳細理由見 [設計決策紀錄](decisions/README.md)（ADR 0001–0009）。


- 方向 B：保留 USB-C 與 XC6206（燒錄、開發供電）；板徑 27 mm。
- 拿掉電池切換電路 Q1（AO3401）、D3（BAT54C）、R3；XC6206 輸出與電池正極直接接到 Vout。
- **規則：裝著電池時禁止接 USB。** 同時接上時，XC6206 的 3.3 V 會直接灌入 CR2032（不可充電鋰電池），可能發熱、漏液甚至爆裂。只裝電池時，XC6206 輸出端被電池拉高，可能有微安級電流倒灌到 VBUS 側，需實測睡眠電流確認。空間允許時把此規則印在絲印上。
- USB-C 改為首韓 TYPE-C 16P QTWT（LCSC C5187472），外殼四腳全貼片。原本的 C393939 有四支穿孔固定腳會穿到背面；電池座在背面且電池負極直接貼板，固定腳必須避開電池範圍。試算 27、27.5、28 mm 都放不下（至少 28.5 mm），USB 凸出板邊 0–3 mm 也放不下（`tools/kicad/layout-b/fit_search.py`）。改全貼片後 27 mm、不凸出即可。
  - 負責佈線之協作者的看法：原本選插件款是為了省面積，穿孔腳只用來固定，雖會違反 DRC，但實際上不影響電池。改用全貼片後此疑慮消失，USB 也由嘉立創一起貼。
- 指示燈改三顆獨立 LED：紅 C2286（R4 330 Ω）、綠 C72043（R8 47 Ω）、藍 C72041（R9 47 Ω）。綠、藍光在電池低於約 2.8 V 時會變暗。R8／R9 料號 C25118 待確認。
- 按鍵：SW4 使用者鍵（PB12）、SW6 BOOT 鍵（PB22，USB 燒錄時按住再插線）；SW2、SW3、SW5 移除，重置改測試點。
- 測試點 TP1–TP7：Vout、GND、RST、UART TX、UART RX、SWDIO、SWCLK。
- 電池電壓用 CH592 內建 VBAT 量測（ADC 通道 0x0E），不加分壓電阻。
- 組裝：正面全部貼片，嘉立創經濟型單面組裝。**背面只放電池座 BT3，嘉立創不貼，由負責佈線之協作者手焊**；BOM／CPL 只列正面零件。
- 分工：本次只擺件並拉天線段（饋線、π 匹配、正反兩面禁布區、地孔），其餘佈線由負責佈線之協作者完成。

### 擺件規劃（試算結果）

- 天線 AE1 在上方板邊，長軸沿切線；禁布區約 7.2 × 6 mm，正反兩面。
- 電池座 BT3 在背面，中心往天線反方向偏移約 2.8 mm，兩焊腳左右水平；電池距天線約 4.4 mm。
- USB-C 在左側板邊，口朝外，不凸出板邊。
- 測試點放背面上方兩側（電池範圍外、禁布區外）。
- 擺件腳本：`tools/kicad/layout-b/place.py`（讀 `pl3.json` 的相對座標，板心 (130.7249, 141.95)，會檢查重疊、板邊與禁布區）；同步腳本 `sync.py`。

### 下一步（中斷後接手照做）

1. 用 `place.py` 調整 `pl3.json` 到無重疊（目前卡在 U2 周邊去耦電容與左側 USB、U1 的空間）。
2. 拉天線段，畫禁布區，跑 DRC。
3. 匯出正反面渲染圖，更新本文件、規格（requirements.md、hardware-design.md）與 jlc-ordering-guide.md。

---

## 舊版內容（wip-layout，26 mm）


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
| 6 | 料號尺寸不符 | C9、C10、C11、C13、R3、R4、R6、R7 封裝為 0402 但料號是 0603；R1、R8、R9 待確認；D3 無料號 | jlc-ordering-guide.md 第 4.3 節 |
| 7 | 板邊間隙 | SW3、SW5、SW6、X1、BT3 接點距板邊 0–0.28 mm | `tools/kicad/drc_summary.py` |
| 8 | SW4 貼近 USB 定位孔 | 0.11 mm | 同上 |
| 9 | 文件不一致 | hardware-design.md 第 5 節、requirements.md 仍寫 PCB 倒 F 天線、35 × 45 mm | — |

## 3. 下一步

1. 決定機構：板徑（26 或 27 mm）、USB 位置（或改測試點）、電池座方向與位置。
2. 依 [antenna-layout-guide.html](antenna-layout-guide.html) 重擺天線區：換封裝、旋轉 AE1、雙層禁布區、匹配元件集中。
3. 背面零件移到正面，修板邊間隙。
4. 佈線：先射頻饋線（GCPW 0.60 / 0.20 mm）、晶振、DC-DC，再其餘訊號；鋪雙面 GND，依指南打地孔。
5. DRC 清到 0 錯誤；補 JLC 封裝的 courtyard。
6. 修正 BOM 料號；執行 `export_jlc.py`，上傳嘉立創預覽並核對零件方向。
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
| `../hardware/kicad/scripts/export_jlc.py` | 一鍵產生嘉立創下單檔 |

## 5. 環境

- KiCad 10.0.8（`kicad-cli` 用於 DRC 與匯出）。
- Python 工具：見 [tools/README.md](../tools/README.md)，用 uv 建立 `.venv`。
- 修改 `.kicad_pro` 規則前先關閉 KiCad，否則會被 KiCad 存檔蓋回。
