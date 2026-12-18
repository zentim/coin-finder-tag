# 開發環境

## 必要工具

| 工具 | 版本 | 用途 |
|---|---|---|
| KiCad | 10.0 以上 | 電路圖、電路板設計、設計規則檢查、Gerber 與組裝檔輸出 |
| SWD 燒錄器 | — | 燒錄 nRF52840 韌體 |

## 選用工具：KiCad MCP 伺服器

本專案電路設計過程可搭配 [blwfish/kicad-mcp](https://github.com/blwfish/kicad-mcp)（MIT 授權），讓支援 Model Context Protocol 之 AI 助理操作 KiCad 專案、查詢零件庫與執行設計規則檢查。

專案所使用之版本固定為 commit `699ecced566e81065a850f89d9f26ca0969b4aba`（2026 年 12 月 16 日）。採用前已對該版本原始碼進行唯讀審查，摘要如下：

- 對外連線僅用於查詢嘉立創零件資料（jlcparts 資料集與嘉立創零件 API），以及選用之自動佈線工具下載。
- 使用紀錄僅儲存於本機 SQLite 資料庫，可設定環境變數 `KICAD_MCP_NO_TELEMETRY=1` 關閉。
- 外部程式呼叫皆以參數清單執行，未使用 shell 字串。

安裝步驟（macOS）：

```bash
git clone -b main https://github.com/blwfish/kicad-mcp.git ~/Projects/kicad-mcp
cd ~/Projects/kicad-mcp
git checkout 699ecced566e81065a850f89d9f26ca0969b4aba
python3 -m venv .venv            # 需 Python 3.11 以上
.venv/bin/pip install -e .
claude mcp add -e KICAD_MCP_NO_TELEMETRY=1 kicad -- "$HOME/Projects/kicad-mcp/.venv/bin/kicad-mcp"
```

自動佈線功能另需 Java 17 以上與 FreeRouting v2.6.0，v1 不使用。
