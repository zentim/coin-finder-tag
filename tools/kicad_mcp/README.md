# kicad MCP server（第一階段：唯讀）

讓 Claude 等 AI 助理透過 MCP 讀取這個 KiCad 專案。PCB 編輯器開著時，讀的是**編輯器裡的即時板子**，包含還沒存檔的修改；沒開 KiCad 時，改讀磁碟上的檔案。設計理念與後續階段見 [docs/kicad-mcp-design.md](../../docs/kicad-mcp-design.md)。

第一階段只有讀取工具，不會修改任何設計檔，也沒有、以後也不會有佈線工具。

## 安裝

1. 依 [tools/README.md](../README.md) 建立 `.venv` 並安裝 `tools/requirements.txt`（包含 `mcp` 與 `kicad-python`）。
2. KiCad：偏好設定 → 外掛程式 → 勾選「啟用 IPC API 伺服器」（本機已啟用）。
3. 專案根目錄的 `.mcp.json` 已設定好。在專案資料夾開啟 Claude Code，第一次會詢問是否信任這個 MCP server，同意即可。啟動指令是：

   ```powershell
   uv run --no-project --python .venv tools/kicad_mcp/server.py
   ```

4. 其他 MCP client 用同一個指令（stdio）。環境變數：
   - `KICAD_PROJECT`：指定 `.kicad_pro`，預設是 `hardware/kicad/` 裡的第一個專案。
   - `KICAD_CLI`：指定 kicad-cli 路徑，預設會自動尋找。

## 工具

| 工具 | 用途 | 主要參數 |
| --- | --- | --- |
| `status` | 連線狀態、板子摘要、使用者在 KiCad 選取的零件、**使用者自上次查看後移動了哪些零件**、尚未存檔的變更、上次 DRC 結果 | — |
| `board` | 電路板查詢 | `what`：summary、parts、part、pads、nets、net、near、edge（焊墊到板邊距離）、overlap（同面零件重疊）、zones |
| `sch` | 原理圖查詢 | `what`：parts、part（含每支腳接的網路）、nets、net、labels、notes、issues（缺料號、封裝尺寸與 LCSC 料不符、型號欄位不一致、缺貨、擴展庫清單） |
| `drc` | 用專案規則對即時板子跑 DRC，包含未存檔的修改 | `mode`：summary（含與上次比較）、list、new（只列新增的違規）；`types`、`refs`、`severity` |
| `parts` | 嘉立創 SMT 零件搜尋：LCSC 號、基礎／擴展庫、庫存、單價、封裝 | `query`、`package`、`basic_only`、`min_stock` |

座標單位是 mm，使用 KiCad 電路板座標（y 向下）。零件以位號識別（例如 U2）。

## 省 token 的做法

- **工具定義小**：5 個工具的定義合計約 700 tokens。
- **回傳精簡**：結果是一行一筆的純文字，不附 JSON 結構化輸出；預設筆數有上限，超過時會提示下一頁的 offset。
- **伺服器端計算**：焊墊到板邊距離、零件重疊、料號比對都在伺服器端算好再回傳。
- **短標籤**：DRC 違規標成 `U2.21`、`Edge` 這類短標籤，不轉送 KiCad 的完整（中文）描述。
- **快取**：嘉立創料號查詢快取 7 天，存在 `.cache/`，不進 git。

## 運作方式

- **即時板子**：透過 kicad-python 呼叫 `get_as_string()` 取得編輯器中的整塊板子，約 20 ms，再用與讀檔相同的解析器處理，所以兩種模式的結果一致。
- **DRC**：KiCad 10 的 API 不提供 DRC，所以把即時板子連同 `.kicad_pro`、`.kicad_dru`、原理圖複製到暫存資料夾，再用 `kicad-cli pcb drc` 檢查，一次約 3 秒。
- **原理圖**：KiCad 10 沒有原理圖 API，所以讀的是磁碟上的檔案；在原理圖編輯器的修改要先存檔才讀得到。網路連接取自 `kicad-cli sch export netlist`。
- **零件搜尋**：送到嘉立創公開零件搜尋的只有搜尋關鍵字。

## 已知限制

- **kicad-python 0.9.3**：`board_rules`、`board_jobs` 模組在這個版本無法匯入（protobuf 定義衝突），本工具沒有使用這兩個模組。
- **零件庫存與價格**：以嘉立創網站當下的資料為準，快取最多 7 天。
- **重疊檢查**：沒有 courtyard 的封裝改用焊墊外框加 0.25 mm 估算，結果會標註 `[pad bbox]`。
