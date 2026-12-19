# KiCad MCP 開發進度與接手說明

本文件記錄 `tools/kicad_mcp/` 之開發進度，供在不同電腦上接續開發。設計見 [kicad-mcp-design.md](kicad-mcp-design.md)，使用方式見 [tools/kicad_mcp/README.md](../tools/kicad_mcp/README.md)。

## 分支

| 分支 | 內容 |
| --- | --- |
| `kicadmcp` | 第一階段（唯讀）原始版本，由負責佈線之協作者提交，保持不動 |
| `kicadmcp-b` | 以 `layout-b-usb-tag`（27 mm B 版電路板）為基礎合入 `kicadmcp` 後繼續開發，本文件之進度以此分支為準 |

## 目前進度（最後更新：2026-12-19 16:57 台北時間）

| 步驟 | 狀態 |
| --- | --- |
| 合入 B 版（文件無衝突，已合併） | 完成 |
| 雲端（Linux）以讀檔模式實測 B 版板子 | 完成：status、board、sch、drc 正常 |
| 修正：網路不可用時 `sch issues` 誤報「查無此料」 | 完成：改為標明查詢不可用並略過比對 |
| 修正：圓形焊墊到板邊距離以外框角點計算而低估 | 完成：圓形焊墊改用圓心距離減半徑 |
| 新增：`sch issues` 檢查背面零件是否排除於 BOM／座標檔 | 完成 |
| 新增：`KICAD_MCP_OFFLINE`、`KICAD_MCP_NO_LIVE` 環境變數 | 完成 |
| 跨平台安裝說明（Windows、macOS、Linux） | 完成 |
| 第二階段：`place`（移動、旋轉、翻面、鎖定；預覽與套用） | 完成（讀檔模式實測）；即時模式已實作，待圖形介面實測 |
| 第二階段：`keepout`（新增、刪除禁布區） | 完成（讀檔模式）；KiCad 開著時拒絕寫檔 |
| 第二階段：`rules`（`.kicad_dru` 之 `ai-managed` 區塊） | 完成；寫入前確認 KiCad 能載入整份規則檔 |
| 第二階段：銅箔不變量（走線、圓弧、過孔雜湊）與 `undo`、修改日誌 | 完成，見 ADR 0011 |
| 自動測試 | 完成，共 21 項通過（讀取 10 項、寫入 11 項） |
| 第二階段：`suggest`（在註記層畫區塊建議） | 未開始 |

## 在另一台電腦接手

1. `git fetch origin` 後切換到 `kicadmcp-b`。
2. 依 README 建立 `.venv` 並安裝 `tools/requirements.txt`。
3. 執行自動測試，確認環境正常。
4. 查看本文件「下一步」，完成一步就更新本文件並推送。

## 下一步

1. 在裝有 KiCad 圖形介面之電腦實測即時模式：開著板子執行 `place(..., mode="apply")`，確認零件在畫面上移動、翻面正確、Ctrl+Z 一步還原；結果記入本文件。
2. 即時模式之 `keepout`：以 IPC API 建立 Rule Area（目前 KiCad 開著時拒絕寫檔）。
3. `suggest`：在 `User.Comments` 等註記層畫區塊佈局建議，提供一鍵清除。
4. 第三階段：`block`、`sch_fields`、`output`（見設計文件）。
