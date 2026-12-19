# 電路板佈局進度與交接

> **B 版（27 mm，保留 USB-C）進行中，分支 `layout-b-usb-tag`。** 本節為最新狀態；下方「舊版內容」為 `wip-layout` 26 mm 版的紀錄，僅供參考。

## B 版目前進度（最後更新：2026-12-19 17:00 台北時間）

| 步驟 | 狀態 |
| --- | --- |
| 原理圖 B 版 | 完成（commit `759fb0c`） |
| 電路板同步原理圖 | 完成，原理圖一致性 0 差異 |
| 27 mm 擺件 | 完成（中間版，可依佈線需要微調）：所有零件無重疊 |
| 天線段佈線 | **完成**：見下方說明 |
| 設計規則檢查 | 0 錯誤；警告為絲印與未接地之過孔（待鋪地後消失）；77 條未連線留給佈線 |
| 擺件微調、絲印整理 | 未開始 |
| 文件（規格、下單指南） | 未開始 |

圖：[正面](img/layout-b/placement-top.png)、[背面](img/layout-b/placement-bottom.png)、[天線段放大](img/layout-b/antenna-section.png)（黃框為天線禁布區，藍圈為背面 CR2032 範圍）。

### LED 與漏電現況（2026-12-19）

- LED：三顆獨立 LED 已集中於 U2 右下方（D1 紅、D2 綠、D3 藍由上而下排列）；為騰出位置，C4（100 µF）移至左下、R7 移至 USB 旁。R8／R9 改 100 Ω（ADR 0010）。
- 漏電：原電池切換電路 Q1、D3（BAT54C）、R3 已移除，BAT54C 之反向漏電不再存在。只裝電池時之靜態電流估算：CH592 睡眠約 1–2 µA；XC6206 輸出端被電池拉高，電流可能經其內部經 VBUS 側流入穩壓器本身（規格書靜態電流典型 1 µA、最大 3 µA），估計增加約 1–3 µA；LED、蜂鳴器腳位於關閉狀態時無電流。**須以實板量測睡眠電流確認**；若明顯偏高，可評估於 U1 輸出串接低漏電蕭特基二極體。

### 天線段（已完成）

- 天線 AE1（Johanson 2450AT18A100E）於上方板邊，饋入端（第 1 腳）朝右；第 2 腳為固定用，不接任何網路但須焊接。焊墊距板邊 0.33 mm，距電池 4.1 mm。
- 禁布區 `ANT_KEEPOUT`：正反兩面，x −4.6 至 2.6 mm、y 至 −7.25 mm（相對板心），禁止鋪銅與過孔；允許饋線通過。
- 饋線 `RF_FEED`：0.6 mm，天線第 1 腳 → R2 第 1 腳；C14（並聯，不焊）接於 R2 第 1 腳側。
- `RF_ANT`：0.6 mm，R2 第 2 腳 → 往下至 U2 上方，最後 0.9 mm 收窄為 0.25 mm 接 U2 第 21 腳；C15（並聯，不焊）接於 R2 第 2 腳側。
- 匹配初值：R2 串聯 0 Ω，C14、C15 不焊；打樣後以網路分析儀調整。
- VINTA 去耦 C13 置於射頻線右側，以 0.2 mm 接 U2 第 20 腳，避免與射頻線交叉。
- 接地過孔（0.6／0.3 mm）：C14、C15、C13 接地端各一顆，射頻線兩側另加三顆。過孔目前顯示「未連接」，鋪地後即接上。
- **2026-12-19：改為 4 層板（ADR 0014）**。L2 為完整地平面、L3 走電源；射頻饋線改為線寬 0.26 mm、地縫 0.20 mm；天線下方內層由 ANT_KEEPOUT_INNER 禁止所有銅。
- **佈線者請注意**：射頻線兩側需有正面接地銅（共面波導，間隙約 0.2 mm）與下方完整接地，射頻線旁接地過孔約每 1 mm 一顆；禁布區內不得鋪銅或打孔。

### 已定決策

詳細理由見 [設計決策紀錄](decisions/README.md)（ADR 0001–0009）。


- 方向 B：保留 USB-C 與 XC6206（燒錄、開發供電）；板徑 27 mm。
- 拿掉電池切換電路 Q1（AO3401）、D3（BAT54C）、R3；XC6206 輸出與電池正極直接接到 Vout。
- **規則：裝著電池時禁止接 USB。** 同時接上時，XC6206 的 3.3 V 會直接灌入 CR2032（不可充電鋰電池），可能發熱、漏液甚至爆裂。只裝電池時，XC6206 輸出端被電池拉高，可能有微安級電流倒灌到 VBUS 側，需實測睡眠電流確認。空間允許時把此規則印在絲印上。
  - **2026-12-19 更新**：已改回自動切斷電池（ADR 0013）：Q1 AO3401A、D4 RB751S-40、R3、R11（0 Ω）、R10（0 Ω，不貼），U1 改 3.6 V。此規則不再需要；PCB 須「從原理圖更新 PCB」並擺放上述零件。
- USB-C 改為首韓 TYPE-C 16P QTWT（LCSC C5187472），外殼四腳全貼片。原本的 C393939 有四支穿孔固定腳會穿到背面；電池座在背面且電池負極直接貼板，固定腳必須避開電池範圍。試算 27、27.5、28 mm 都放不下（至少 28.5 mm），USB 凸出板邊 0–3 mm 也放不下（`tools/kicad/layout-b/fit_search.py`）。改全貼片後 27 mm、不凸出即可。
  - 負責佈線之協作者的看法：原本選插件款是為了省面積，穿孔腳只用來固定，雖會違反 DRC，但實際上不影響電池。改用全貼片後此疑慮消失，USB 也由嘉立創一起貼。
- 指示燈改三顆獨立 LED：紅 C2286（R4 330 Ω）、綠 C72043（R8 100 Ω）、藍 C72041（R9 100 Ω，見 ADR 0010）。綠、藍光在電池低於約 2.8 V 時會變暗。R8／R9 為 100 Ω（C25076，基本庫）；47 Ω 會使藍光於 USB 供電時可能超過 10 mA 上限。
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

### 下一步（中斷後接手照做）

1. 擺件微調：LED 三顆集中、U1 與 USB 之 VBUS 距離、去耦電容貼近 U2 腳位；重新跑 DRC。
2. 更新規格（requirements.md、hardware-design.md）與 jlc-ordering-guide.md。
3. 交由負責佈線之協作者完成其餘走線與鋪地。

工具：`tools/kicad/layout-b/` 內 `autoplace.py`（依 `autoplace-config.json` 自動擺放小零件）、`place.py`（套用 `placement.json` 並檢查重疊、板邊、禁布區）、`addzones.py`（禁布區與電池輪廓）、`silk.py`（絲印）、`annot.py`（產生標註圖）、`route_ant.py`（天線段走線與過孔）。座標均相對板心 (130.7249, 141.95) mm。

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
| 6 | BOM 欄位 | D3 無 LCSC 號；11 顆被動元件的型號欄位仍是舊 0603 型號（LCSC 號正確，不影響貼片） | jlc-ordering-guide.md 第 4.3 節 |
| 7 | 板邊間隙 | SW3、SW5、SW6、X1、BT3 接點距板邊 0–0.28 mm | `tools/kicad/drc_summary.py` |
| 8 | SW4 貼近 USB 定位孔 | 0.11 mm | 同上 |
| 9 | 文件不一致 | hardware-design.md 第 5 節、requirements.md 仍寫 PCB 倒 F 天線、35 × 45 mm | — |

## 3. 下一步

1. 決定機構：板徑（26 或 27 mm）、USB 位置（或改測試點）、電池座方向與位置。
2. 依 [antenna-layout-guide.html](antenna-layout-guide.html) 重擺天線區：換封裝、旋轉 AE1、雙層禁布區、匹配元件集中。
3. 背面零件移到正面，修板邊間隙。
4. 佈線：先射頻饋線（GCPW 0.26 / 0.20 mm，4 層）、晶振、DC-DC，再其餘訊號；L2 鋪完整 GND，依指南打地孔。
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
