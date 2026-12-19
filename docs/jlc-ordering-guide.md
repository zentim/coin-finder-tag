# 嘉立創（JLCPCB）打樣與 SMT 組裝指南（KiCad 10）

本專案的電路板與零件都在嘉立創下單：PCB 打樣＋ PCBA（SMT 貼片），零件直接用嘉立創／立創商城（LCSC）庫存。

## 0. 結論：下單前必須先處理

| # | 問題 | 影響 | 處理 |
| --- | --- | --- | --- |
| 1 | 背面有 7 顆零件：BT3、USB2、Q1、U1、C6、C7、R3 | 經濟型 PCBA 只能單面貼片 | 見第 2 節：改成全部正面，或改標準型 PCBA |
| 2 | D3（BAT54C）沒有 LCSC 料號 | BOM 比對不到，不會貼 | 在原理圖補 LCSC 欄位 |
| 3 | 11 顆被動元件的「Manufacturer Part」欄位仍是舊的 0603 型號 | 不影響貼片（嘉立創依 LCSC 號備料，LCSC 號已是 0402），但 BOM 文件不一致 | 見第 4.3 節，更新型號欄位 |
| 4 | 未完成佈線（2026-12-19：DRC 0 錯誤、77 條未佈線），新增之 Q1、D4、R3、R10、R11 尚未放上 PCB | 無法下單 | 從原理圖更新 PCB、完成佈線。原理圖審查見 [schematic-review.md](schematic-review.md) |
| 5 | USB 座與電池重疊、天線淨空 | 機構與射頻問題 | 見 [antenna-layout.md](antenna-layout.md) |

## 1. 服務選擇

### 1.1 PCB 打樣

| 參數 | 本專案 |
| --- | --- |
| 層數 | 4（ADR 0014） |
| 疊構 | JLC04101H-7628（免費，成品 1.02 mm）；內層銅厚 0.5 oz；阻抗管控 ±20%（免費） |
| 層序 | L1 `F_Cu.gtl`、L2 `In1_Cu.g1`、L3 `In2_Cu.g2`、L4 `B_Cu.gbl` |
| 板厚 | 1.0 mm（FR-4 可選 0.4–2.0 mm） |
| 尺寸 | Ø27 mm 圓板（最小 3 × 3 mm） |
| 銅厚 | 1 oz |
| 表面處理 | 無鉛噴錫或沉金；QFN 0.4 mm 腳距建議沉金（ENIG），焊墊較平 |
| 阻焊 | 綠色（阻焊橋最小 0.10 mm；黑、白色為 0.13 mm） |

### 1.2 PCBA：經濟型 vs 標準型

依嘉立創 [PCBA 能力頁](https://jlcpcb.com/capabilities/pcb-assembly-capabilities)：

| 項目 | 經濟型 Economic | 標準型 Standard | 本專案 |
| --- | --- | --- | --- |
| 貼片面 | **只能單面** | 單面或雙面 | 目前雙面 → 不符經濟型 |
| 板厚 | 0.8–1.6 mm | 不限 | 1.0 mm 皆可 |
| 單板尺寸 | 10 × 10 – 470 × 500 mm | 70 × 70 – 460 × 500 mm | Ø26 mm 只能經濟型，或標準型拼板 |
| 數量 | 2–50 片 | 2–80000 片 | 打樣 2–5 片 |
| 工藝邊、Mark 點 | 不需要 | 需要 | — |
| 最小封裝 | 0402 | 01005 | 0402 可 |
| IC 最小腳距 | 0.4 mm | 0.35 mm | CH592F QFN 0.4 mm，剛好符合 |
| 交期 | 1–3 天 | ≥ 4 天 | — |

費用（[PCBA 價格頁](https://jlcpcb.com/help/article/pcb-assembly-price)，美元，2026-10 更新，隨匯率變動）：

| 費用 | 經濟型 | 標準型 |
| --- | --- | --- |
| 開機費 | 8.18 | 單面 25.56／雙面 51.12 |
| 鋼網 | 1.53 | 單面 8.21／雙面 16.42 |
| 上料費 | 擴展料每種 3.07 | 基礎與擴展料每種 1.53 |
| 確認貼片位置 | 0.45 | 0.45 |
| 手焊工時 | 3.58／單 | 3.58／單 |

**建議走經濟型**：便宜、快、不用拼板。前提是把所有 SMT 零件移到正面。

## 2. 背面零件怎麼處理

**B 版（27 mm，分支 `layout-b-usb-tag`）之做法已定**（見 [ADR 0008](decisions/0008-assembly-single-side.md)）：

- 除電池座外，所有零件（含 USB-C）都在正面，下單選經濟型單面組裝。
- 背面只有電池座 BT3（MY-2032-08，LCSC C964831）。**BT3 不交給嘉立創貼裝**：在 BOM 與座標檔中排除（設為不貼），收板後由負責佈線之協作者手焊。BOM／CPL 只列正面零件。
- USB-C 為首韓 TYPE-C 16P QTWT（C5187472），外殼四腳全貼片，嘉立創可一併貼裝。
- 測試點 TP1–TP7 位於背面，只是裸銅焊墊，不需貼裝，也不列入 BOM。
- 裝著電池可接 USB：Q1 於 VBUS 有電時切斷電池（見 [ADR 0013](decisions/0013-usb-battery-cutoff.md)，取代 ADR 0004）。R10 為不貼零件（DNP），BOM 與座標檔會自動排除。

以下為 26 mm 版（`wip-layout`）時之選項，保留供參考：經濟型只貼單面；可將背面零件全部移到正面、電池座自行手焊，或改標準型雙面（Ø26 mm 小於 70 × 70 mm，須拼板並加工藝邊與 Mark 點，雙面開機費約為經濟型的 6 倍、鋼網約 11 倍）。

## 3. KiCad 準備工作

### 3.1 原理圖欄位

- 每個要貼的零件填 LCSC 料號（Cxxxx）。本專案用的欄位名是 `LCSC`；匯出腳本會在 BOM 中改名為嘉立創要求的 `LCSC Part #`。
- 不焊的零件（C14、C15、Y2）在符號屬性勾選「不焊接（DNP）」。目前已設定，匯出時會自動排除。
- 料號查詢：[嘉立創零件庫](https://jlcpcb.com/parts)。注意看是「基礎料 Basic」還是「擴展料 Extended」，以及庫存是否足夠。經濟型每多一種擴展料多 3.07 美元。

### 3.2 PCB

- DRC 規則已依嘉立創製程能力設定（見 [antenna-layout-guide.html](antenna-layout-guide.html) 的規則對照表）。
- 下單前 DRC 必須 0 錯誤。
- 鋪銅後執行一次「填充所有區域」（匯出腳本會用 `--check-zones` 自動檢查）。
- JLC 匯入的封裝（JLCImport）大多缺 courtyard，DRC 無法檢查零件重疊；建議補上，或至少目視檢查 3D 檢視。

## 4. 產生下單檔案

### 4.1 一鍵打包（建議）

```powershell
.venv\Scripts\python.exe hardware\kicad\scripts\export_jlc.py
```

只需要 kicad-cli 與 Python 標準函式庫。嘉立創中國版（jlc.com）與國際版（jlcpcb.com）之檔案格式相同，同一個壓縮檔兩邊都能用。

輸出 `hardware/kicad/production/coin-finder-tag_<日期時間>_<commit>.zip`（不進 git），內容：

| 檔案 | 用途 |
| --- | --- |
| `coin-finder-tag-gerber.zip` | PCB 下單時上傳。Gerber（Protel 副檔名、X2、網路屬性、絲印扣除阻焊、自動檢查鋪銅）＋ Excellon 鑽孔（mm、十進位、絕對原點、PTH／NPTH 分檔） |
| `coin-finder-tag-bom.csv` | SMT 下單上傳。`Comment, Designator, Footprint, LCSC Part #`，同值同料號合併，排除 DNP、手焊件與測試點 |
| `coin-finder-tag-cpl.csv` | SMT 下單上傳之座標檔。`Designator, Mid X, Mid Y, Layer, Rotation`，單位 mm |
| `coin-finder-tag-schematic.pdf`、`coin-finder-tag-assembly.pdf` | 核對極性與方向（組裝圖：正面 Fab＋絲印＋板框，DNP 打叉） |
| `erc.json`、`drc.json` | 完整報告 |
| `README-order.txt` | 檢查結果、下單參數、DNP 與手焊清單、下單步驟 |

腳本會檢查下列項目，任一項不通過時壓縮檔名加 `-DRAFT`（加 `--strict` 時並以結束碼 1 結束）：

- DRC 錯誤、未佈線、PCB 與原理圖不一致
- BOM 缺 LCSC 料號
- BOM 與座標檔之位號不一致（例如原理圖新增零件後尚未更新 PCB）
- 背面有 SMT 零件

僅提示、不擋下：ERC error、KiCad 設計檔有未 commit 之修改、絲印上沒有客編位置文字「JLCJLCJLCJLC」。

其他選項：`--render` 另輸出正面 3D 圖；若貼片預覽發現某零件方向錯，把修正角度填進腳本之 `ROT_FIX`（例如 `{"U1": 180}`），之後每次匯出都會套用。

### 4.2 手動匯出（GUI，對照嘉立創官方教學）

依嘉立創 [KiCad 9 Gerber 教學](https://jlcpcb.com/help/article/how-to-generate-gerber-and-drill-files-in-kicad-9)（KiCad 10 介面相同）：

- **檔案 → 製造輸出 → Gerber**
  - 圖層：F.Cu、B.Cu、F.Mask、B.Mask、F.Silkscreen、B.Silkscreen、Edge.Cuts；要 SMT 時加 F.Paste、B.Paste
  - 勾選：繪圖前檢查區域填充、使用 Protel 副檔名、使用 X2 延伸格式、包含網路屬性
  - 鑽孔標記：無；比例 1:1；繪圖模式：填滿
  - 座標格式：4.6，單位 mm
- **產生鑽孔檔**
  - Excellon、mm、十進位格式
  - 橢圓孔：使用替代鑽孔模式
  - 原點：絕對
  - 不勾「PTH 與 NPTH 合併成單一檔案」
- **BOM／CPL**：依 [嘉立創 KiCad BOM 教學](https://jlcpcb.com/help/article/how-to-generate-the-bom-and-centroid-file-from-kicad)。KiCad 預設的位置檔欄位 `Ref, PosX, PosY, Rot, Side` 要改名為 `Designator, Mid X, Mid Y, Rotation, Layer`。

### 4.3 目前 BOM 檢查結果（2026-12-19 匯出）

缺料號：

- D3 BAT54C（SOT-23）

「Manufacturer Part」欄位與 LCSC 號不一致的零件。LCSC 號已以嘉立創零件庫查證，都是 0402，所以貼片不受影響；只有型號欄位是改封裝前留下的 0603 型號：

| 位號 | LCSC 號 | 嘉立創實際型號（0402） | 原理圖型號欄位（舊） |
| --- | --- | --- | --- |
| C9、C11 | C12530 | CL05A225MQ5NSNC | CL10A225KO8NNNC |
| C10 | C23733 | CL05A475MP5NRNC | CL10A475KO8NNNC |
| C13 | C47339 | CL05A474KP5NNNC | CC0603KRX7R9BB474 |
| R1、R8、R9 | C25076 | 0402WGF1000TCE | RCA03100RJLF |
| R3 | C25741 | 0402WGF1003TCE | 0603WAF1003T5E |
| R4 | C25104 | 0402WGF3300TCE | RC0603FR-07330RL |
| R6、R7 | C25905 | 0402WGF5101TCE | 0603WAF5101T5E |

> 本表前一版依型號欄位判斷，誤寫成「料號是 0603」，已更正（2026-12-19，以嘉立創零件庫查證）。

改法：把原理圖的 Manufacturer Part（與 Manufacturer）欄位改成上表的實際型號。可用 MCP 工具 `sch(what='issues')` 重新檢查。

## 5. 下單流程

1. 打開 [jlcpcb.com](https://jlcpcb.com) → Order now → 上傳 `coin-finder-tag-gerbers.zip`。
2. 檢查自動帶入的尺寸（2.7 × 2.7 cm）、層數 4，選疊構 JLC04101H-7628、板厚 1.0 mm、表面處理、數量。
3. 打開 **PCB Assembly**：選 Economic、Top Side、組裝數量（最少 2 片）。
4. 上傳 BOM 與 CPL。
5. 零件比對頁：確認每一列都比對到、庫存足夠；沒比對到的用 Search Parts 選料，不貼的勾掉。
6. **貼片預覽**：逐顆檢查方向，特別是 U2（QFN 第 1 腳）、Q1、U1、D3、LED1、USB2、X1。方向錯的直接在預覽中旋轉修正。JLCImport 封裝來自立創，方向通常正確；KiCad 內建封裝（如 SOT-23）較常需要修正。
7. 建議勾選「確認貼片位置」（0.45 美元），工程師會在生產前再確認一次。
8. 結帳。

## 6. 常見錯誤

- Gerber 壓縮檔缺 Edge.Cuts 或鑽孔檔 → 板形或孔錯誤。
- 鑽孔檔與 Gerber 原點不一致 → 孔位偏移（腳本統一用絕對原點）。
- BOM 料號留空 → 該零件不貼。
- DNP 零件沒標 → 被當成要貼。
- 只看 BOM 沒看貼片預覽 → 極性零件反向。
- 小型零件（0402）在經濟型可貼，0201 以下不行。

## 7. 未查證事項

- 「基礎料／擴展料」的詳細規則頁在本次查詢時無法開啟（404），費用以 PCBA 價格頁為準。
- 庫存不足時的「預訂料」或「全球代購」流程未查到官方頁面，需在嘉立創後台確認。
- 各料號目前是基礎料或擴展料、庫存數量，需在零件庫逐一確認；本指南未列出。
