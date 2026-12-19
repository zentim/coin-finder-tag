# KiCad MCP 開發進度與接手說明

本文件記錄 `tools/kicad_mcp/` 之開發進度，供在不同電腦上接續開發。設計見 [kicad-mcp-design.md](kicad-mcp-design.md)，使用方式見 [tools/kicad_mcp/README.md](../tools/kicad_mcp/README.md)。

## 分支

| 分支 | 內容 |
| --- | --- |
| `kicadmcp` | 第一階段（唯讀）原始版本，由負責佈線之協作者提交，保持不動 |
| `kicadmcp-b` | 以 `layout-b-usb-tag`（27 mm B 版電路板）為基礎合入 `kicadmcp` 後繼續開發，本文件之進度以此分支為準 |

## 目前進度（最後更新：2026-12-19 17:10 台北時間）

| 步驟 | 狀態 |
| --- | --- |
| 合入 B 版（文件無衝突，已合併） | 完成 |
| 雲端（Linux）以讀檔模式實測 B 版板子 | 完成：status、board、sch、drc 正常 |
| 修正：網路不可用時 `sch issues` 誤報「查無此料」 | 完成：改為標明查詢不可用並略過比對 |
| 修正：圓形焊墊到板邊距離以外框角點計算而低估 | 完成：圓形焊墊改用圓心距離減半徑 |
| 新增：`sch issues` 檢查背面零件是否排除於 BOM／座標檔 | 完成 |
| 新增：`KICAD_MCP_OFFLINE`、`KICAD_MCP_NO_LIVE` 環境變數 | 完成 |
| 新增：讀檔模式自動測試（`tools/kicad_mcp/tests/`） | 完成，10 項通過 |
| 跨平台安裝說明（Windows、macOS、Linux） | 完成 |
| 第二階段寫入工具（擺件、禁布區、規則、禁止拉線檢查） | 未開始 |

## 在另一台電腦接手

1. `git fetch origin` 後切換到 `kicadmcp-b`。
2. 依 README 建立 `.venv` 並安裝 `tools/requirements.txt`。
3. 執行自動測試，確認環境正常。
4. 查看本文件「下一步」，完成一步就更新本文件並推送。

## 下一步

1. 第二階段：讀檔後端之寫入工具 `place`（移動、旋轉、翻面零件）與 `keepout`（禁布區），寫入前後比對走線與過孔數量，增加即拒絕；改寫自 `tools/kicad/layout-b/place.py`、`addzones.py`。
2. 第二階段：即時後端（KiCad 開著時經 IPC API 移動零件），需在裝有 KiCad 圖形介面之電腦實測。
3. 第二階段：`rules`（`.kicad_dru` 內 `ai-managed` 區塊）與修改日誌 `hardware/kicad/ai-journal.md`。
