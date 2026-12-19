# KiCad 協作 MCP 設計

> 狀態：第一階段（唯讀）已實作於 `tools/kicad_mcp/`；第二階段之 `place`、`keepout`、`rules` 與 `undo` 已實作於 `kicadmcp-b` 分支（讀檔模式已實測，即時模式待圖形介面實測，`suggest` 尚未實作）；第三階段尚未開始。進度見 [kicad-mcp-progress.md](kicad-mcp-progress.md)。

目標：KiCad 開著，AI 透過 MCP 讀取並修改設計，使用者在 KiCad 畫面上即時看到每一步。AI 負責**選料、區塊電路、區塊佈局建議、修 DRC、出圖**，**禁止拉線**。

## 1. 設計原則

| 原則 | 做法 |
| --- | --- |
| 即時可見 | 電路板操作走 KiCad IPC API，直接改開著的編輯器，每次呼叫一個復原步驟 |
| 禁止拉線 | 不提供任何建立走線、過孔的工具；所有寫入都經過白名單，並在寫入前後比對走線與過孔數量，數量增加就自動撤銷 |
| 省 token | 工具少（12 個）、說明短；回傳精簡文字表格而非 JSON 全量；先摘要、再按需深入；修改後只回傳差異 |
| 使用者掌控 | 不自動存檔；批次修改預設先預覽；規則與原理圖變更可回溯；所有 AI 動作記錄在日誌 |
| 隨 KiCad 升級 | 後端分層：KiCad 10 用「檔案＋kicad-cli」補足 API 缺口，KiCad 11 開放更多 API 後只換後端 |

## 2. KiCad 10.0.8 實測結果（2026-12-19）

在本機以 kicad-python 0.9.3 連線開著的 PCB 編輯器：

| 能力 | 結果 | 耗時 |
| --- | --- | --- |
| 版本、開啟文件 | 可用 | < 20 ms |
| 讀零件 37、焊墊 125、網路 42、走線、鋪銅、疊構、選取 | 可用 | 1–31 ms |
| 讀零件座標與角度 | 可用（單位 nm） | < 1 ms |
| **移動零件** | 可用，畫面即時更新；已移回原位 | — |
| 整板快照 `get_as_string()` | 可用，18 萬字元 | 17 ms |
| 快照存檔後以 kicad-cli 跑 DRC | 可用 | 數秒 |
| 原理圖 API | **不可用**（無對應處理程式；第三方回報 10.0.x 原理圖 API 只註冊了極少指令） | — |
| 設計規則讀寫、DRC 執行與標記 | **API 未開放**（kicad-python 有定義，但 KiCad 10 的 Board 物件沒有對應方法；第三方回報需 KiCad 11） | — |
| kicad-python 0.9.3 的 `board_rules`、`board_jobs` 模組 | 匯入失敗（protobuf 定義衝突） | — |

其他觀察：

- **開檔即標為已修改**：PCB 編輯器一開檔，標題就出現「*」。之前看到的「未存檔」應該就是這個原因，不代表使用者真的改過。
- **KiCad 設定**：`kicad_common.json` 已啟用 API 伺服器（`api.enable_server: true`）。

## 3. 架構

```
Claude（MCP client）
   │ stdio
kicad-collab MCP server（Python）
   ├─ live 後端：kicad-python → KiCad IPC API（開著的 PCB 編輯器）
   │     讀板子、移動／旋轉／翻面零件、禁布區、註記圖形、絲印、鋪銅重填
   ├─ file 後端：sexpdata 讀 .kicad_sch／.kicad_pcb；JSON 讀寫 .kicad_pro；文字讀寫 .kicad_dru
   ├─ cli 後端：kicad-cli → DRC、ERC、網表、BOM、Gerber、位置檔、算圖
   ├─ parts：嘉立創零件資料庫（jlcparts 離線 SQLite，本機快取）
   └─ guard：白名單、走線／過孔不變檢查、修改日誌、預覽模式
```

DRC 流程（KiCad 10 沒有 DRC API 的替代做法）：

1. 用 `get_as_string()` 取記憶體中的板子，未存檔的修改也包含在內。
2. 連同 `.kicad_pro`、`.kicad_dru` 寫到暫存資料夾。
3. 用 `kicad-cli pcb drc` 檢查，結果與上次比對，只回傳新增和消失的違規。

## 4. 工具清單（12 個）

工具定義每一輪對話都會佔用上下文，所以工具數量少、參數用 `what`／`action` 切換、說明一行。

| # | 工具 | 參數重點 | 寫入 | 說明 |
| --- | --- | --- | --- | --- |
| 1 | `status` | — | 否 | 連線狀態、開啟的文件、板子摘要（尺寸、零件數、未佈線數）、上次 DRC 計數、**使用者自上次呼叫後在 GUI 改了哪些零件** |
| 2 | `board` | `what`: parts／part／pads／nets／net／near／region／outline／stackup／zones；`refs`、`net`、`at`、`r`、`fields`、`limit` | 否 | 電路板查詢，預設回傳精簡表格 |
| 3 | `sch` | `what`: parts／part／nets／net／labels／notes／issues | 否 | 原理圖查詢（讀檔）；`issues` 列出缺料號、0402／0603 不符、DNP 狀態 |
| 4 | `drc` | `mode`: summary／list；`types`、`refs`、`since_last` | 否 | 快照 DRC，預設只回傳差異 |
| 5 | `rules` | `action`: show／set／preset／netclass／custom_add／custom_remove | 是 | 規則管理（見第 6 節） |
| 6 | `place` | `moves`: [{ref, x, y, rot, side, lock}]；`mode`: preview／apply | 是 | 移動、旋轉、翻面、鎖定零件；一次呼叫為一個復原步驟；回傳 DRC 差異 |
| 7 | `suggest` | `action`: draw／clear；`items`: 方框、標籤、箭頭、尺寸 | 是 | 在專用註記層畫區塊佈局建議，不動零件；一鍵清除 |
| 8 | `keepout` | `action`: add／remove；多邊形或圓；層；禁止項目 | 是 | 只建立禁布區（Rule Area），例如天線淨空 |
| 9 | `parts` | `query`、`package`、`basic_only`、`min_stock`、`limit` | 否 | 嘉立創選料：LCSC 號、型號、封裝、庫存、基礎／擴展、單價 |
| 10 | `block` | `action`: propose／clipboard；`template` 或描述；參數 | 否 | 區塊電路：產生原理圖片段（含料號欄位），放到剪貼簿讓使用者在原理圖 Ctrl+V 貼上 |
| 11 | `sch_fields` | `changes`: [{ref, value, footprint, LCSC, MPN}] | 是 | 改原理圖欄位；原理圖編輯器開著時拒絕寫入，改為產生欄位表讓使用者貼上 |
| 12 | `output` | `kind`: jlc／drill_map／render；`side`、`region`、`width` | 否 | 出圖：嘉立創下單檔、鑽孔圖、低解析度局部算圖（只在需要時用） |

刻意**不提供**的工具：

- **佈線類**：建立走線、建立過孔、自動佈線、刪除走線。
- **存檔類**：自動存檔。存檔由使用者自己按；`status` 會提醒有未存檔的變更。
- **單筆小工具**：每種物件各一組增刪改。這種設計工具數量會膨脹到數十個，是現有 MCP 浪費 token 的主因。

## 5. 省 token 規則

1. **精簡文字回傳**：一行一筆，例如 `AE1 F 124.53,132.32 45° Johanson_2450AT18A100`。單位固定為 mm、小數 2 位，不輸出 nm 整數和 UUID。
2. **位號當識別碼**：用位號（AE1、U2），不用內部 UUID。
3. **預設筆數上限**：`limit` 預設 30，超過時附「還有 N 筆」與下一頁參數。
4. **先摘要後細節**：例如 `drc summary` → `drc list types=edge_clearance` → `board near`。
5. **修改只回差異**：`place` 回傳「移動了哪些零件＋DRC 新增或消失的違規」，不回傳整板。
6. **計算在伺服器端完成**：距離、到板邊距離、到禁布區距離、重疊檢查、0402／0603 料號比對都由伺服器算好，AI 不拿原始幾何自己算。
7. **變更偵測**：伺服器保存上次快照的雜湊。使用者在 GUI 改了什麼，用一行回報，不必重讀全板。
8. **圖片按需提供**：只在 `output render` 時產生，限定區域與寬度（預設 600 px）。
9. **錯誤短且附修法**：例如 `ERR place U2: locked. Use lock=false or ask user.`

## 6. 規則管理

KiCad 10 的 API 不能讀寫規則，而且 KiCad 存檔時會用記憶體中的設定覆蓋 `.kicad_pro`。對策：

- **用自訂規則檔承載規則**：AI 管理的規則一律寫進 `.kicad_dru`（自訂規則檔）內的獨立區塊，以 `# BEGIN ai-managed` 和 `# END ai-managed` 包住。KiCad 存檔不會覆蓋這個檔案，所以 KiCad 開著也能改。
  - 範例：`(rule jlc_hole_clearance (constraint hole_clearance (min 0.3mm)))`、`(rule rf_feed (condition "A.NetClass == 'RF'") (constraint track_width (min 0.6mm)))`。
- **`.kicad_pro` 只在 KiCad 關閉時寫入**：基本規則和網路類別存在這裡。偵測到鎖定檔就拒絕，並改成建議 AI 寫進自訂規則。
- **預設組合**：`preset jlc-2layer` 套用嘉立創雙層板製程值。數值低於製程下限時，`set` 直接拒絕並說明原因。
- **每次修改後**：自動跑一次快照 DRC，回報違規數變化。
- **待驗證**：KiCad 開著時改了 `.kicad_dru`，下一次在 GUI 按 DRC 是否會重新讀檔。原型階段要先測。

## 7. 原理圖（選料與區塊電路）

KiCad 10 沒有原理圖 API，所以採用「AI 提案、使用者落地」：

- **讀取**：直接解析 `.kicad_sch` 檔，不需要 API。
- **區塊電路**：`block` 產生 KiCad 原理圖片段（符號、連線、標籤、欄位都含 LCSC 料號），放到剪貼簿；使用者在原理圖編輯器按 Ctrl+V，放到想要的位置。
  - 好處：使用者看得到、決定放哪裡，也可以直接復原。
  - 符號一律引用專案庫（`cft`、`JLCImport`），沒有對應符號時回報，由使用者補庫。
- **欄位修改**（數值、封裝、料號）：原理圖編輯器關閉時，直接寫檔；開著時，產生「位號、欄位、新值」表格，讓使用者用 KiCad 的「編輯符號欄位」貼上。
- **同步**：原理圖改完後，請使用者在 PCB 執行「從原理圖更新 PCB」，MCP 不代為執行。
- **KiCad 11**：開放原理圖 API 後，改為即時寫入。

## 8. 「禁止拉線」的保證

1. **不提供佈線工具**：MCP 沒有任何建立走線、過孔的工具。
2. **寫入白名單**：只允許以下物件類型：
   - 零件的位置、角度、正反面、鎖定
   - 禁布區
   - 註記層與絲印層的圖形和文字
   - 鋪銅重填（不新增鋪銅）
3. **不變量檢查**：每次寫入前後都比對走線、過孔、銅箔鋪銅的數量與總長。任何增加都立即撤銷，並回報錯誤。
4. **鋪銅開關**：新增 GND 鋪銅算不算「拉線」，由設定 `allow_zones` 決定，預設關閉。
5. **修改日誌**：每個寫入動作附時間、工具與參數，記錄在 `hardware/kicad/ai-journal.md`，讓接手的人看得到 AI 改過什麼。

## 9. 與現有 MCP 的差異

| 常見問題 | 本設計 |
| --- | --- |
| 工具數十個，說明冗長，每輪都佔上下文 | 12 個工具，一行說明 |
| 回傳整板 JSON、nm 單位、UUID | 一行一筆、mm、位號 |
| 只能讀寫檔案，KiCad 開著會互相覆蓋 | 電路板走即時 API，畫面同步；檔案寫入前檢查鎖定 |
| AI 自己拿幾何資料計算 | 伺服器算好距離、重疊、板邊間隙 |
| 每次修改都重讀全板 | 只回差異與 DRC 變化 |
| 包含自動佈線 | 刻意不做佈線 |

## 10. 分階段實作

| 階段 | 內容 | 完成條件 |
| --- | --- | --- |
| P1 唯讀 | `status`、`board`、`sch`、`drc`、`parts` | **已完成（2026-12-19）**，見 [tools/kicad_mcp](../tools/kicad_mcp/README.md)。5 個工具定義合計約 700 tokens；即時模式與讀檔模式都已用本專案實測 |
| P2 安全寫入 | `place`、`suggest`、`keepout`、`rules`；白名單與不變量檢查；日誌 | 天線區建議可用 MCP 完成：畫淨空區、移動匹配元件、DRC 差異正確；刻意嘗試佈線會被拒絕 |
| P3 原理圖與出圖 | `block`、`sch_fields`、`output` | 用 MCP 修正 0402 料號、產生一個區塊電路並貼上、匯出嘉立創檔案 |

預估：P1 約 600 行、P2 約 700 行、P3 約 600 行 Python，各需一個工作階段。

## 11. 風險與待確認

- **kicad-python 版本相容**：0.9.3 在 KiCad 10.0.8 上有部分模組無法匯入，需鎖定與 10.0.x 相容的版本，或只使用已驗證可用的部分。
- **自訂規則檔的重載行為**：見第 6 節，原型階段先測。
- **剪貼簿貼上格式**：KiCad 10 原理圖接受的剪貼簿 S-expression 格式，需實測。
- **零件資料庫**：jlcparts 資料集的更新頻率與授權，需確認；庫存與價格以下單當下為準。
- **復原**：每次呼叫為一個 KiCad 復原步驟；跨多次呼叫的「撤銷 AI 上一個動作」靠日誌中的反向操作，需在 P2 實測。
