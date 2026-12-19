# 開發環境

## 必要工具

| 工具 | 版本 | 用途 |
|---|---|---|
| KiCad | 10.0 以上 | 電路圖、電路板設計、設計規則檢查、Gerber 與組裝檔輸出 |
| WCH-LinkE 燒錄器 | — | 經 SWD 燒錄與除錯 CH592F（須為 LinkE 型號，舊款 WCH-Link 不支援 CH59x）；其序列埠亦可供首次 UART 系統引導程序燒錄 |

## 設計檢查工具（Python）

| 工具 | 用途 |
|---|---|
| Python 3.10 以上、[uv](https://docs.astral.sh/uv/) | 建立 `.venv`，安裝 `tools/requirements.txt` |
| `tools/` | 不開 KiCad 讀原理圖與電路板、命令列 DRC、射頻計算、規格書搜尋，用法見 [tools/README.md](../tools/README.md) |
| `hardware/kicad/scripts/export_jlc.py` | 以 kicad-cli 一鍵產生嘉立創 Gerber、鑽孔、BOM、CPL，見 [打樣指南](jlc-ordering-guide.md) |

## 韌體開發工具

| 工具 | 用途 |
|---|---|
| [openwch/ch592](https://github.com/openwch/ch592) | 沁恆官方 SDK 與 EVT 例程，含 BLE 協定堆疊函式庫 |
| MounRiver Studio | 沁恆官方整合開發環境，支援 macOS、Windows、Linux |
| wlink／wchisp（[ch32-rs](https://github.com/ch32-rs)） | 命令列燒錄工具，可於 macOS 使用。wlink 搭配 WCH-LinkE 經 SWD 燒錄；wchisp 支援 CH592 之 USB 與 UART 系統引導程序燒錄（UART 以 `-s -p <序列埠>` 指定），出廠首次燒錄使用 wchisp |

BLE 協定堆疊以沁恆提供之預編譯函式庫形式發布，原始碼不公開；本專案韌體以 MIT 授權公開，連結該函式庫時依沁恆之授權條款辦理。

## 選用工具：KiCad MCP 伺服器

> 本專案已有自製的 MCP server `tools/kicad_mcp/`（已寫入專案的 `.mcp.json`，Claude Code 開啟專案時自動載入），可即時讀取開著的 PCB 編輯器，且不提供佈線工具，見 [tools/kicad_mcp/README.md](../tools/kicad_mcp/README.md)。以下 blwfish/kicad-mcp 為先前評估的第三方替代方案。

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
