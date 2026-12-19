# coin-finder-tag

硬幣尺寸的尋物標籤。連續點擊專用發送器的按鍵兩下後，附掛在物品上的標籤會發出聲響，協助使用者找到物品位置。

*A coin-sized item finder tag. Pressing the button on a dedicated transmitter makes the tag beep so the item can be located. Open-source hardware and firmware.*

## 專案目標

- 以嘉立創（JLCPCB）SMT 組裝服務完成，組裝過程不需手工焊接。
- 標籤使用單顆 CR2032 鈕扣電池，不需充電。
- 發送器獨立運作，不依賴手機；標籤可附掛於手機上，用於尋找手機本身。
- 完整公開電路、韌體與設計文件，記錄從需求到成品的開發流程。

## 版本規劃

| 版本 | 範圍 |
|---|---|
| v1 | 最小功能：連續點擊發送器按鍵兩下，標籤鳴響。目的為驗證設計、打樣、組裝、燒錄與測試的完整流程。 |
| 後續版本 | 視 v1 結果評估：手機連線、外殼、雙向尋找、低電量提示等。 |

## 系統架構（v1 提議方案）

```
[發送器] --(2.4 GHz BLE)--> [標籤] --> 蜂鳴器
 按鍵 + 電池                  CR2032
```

v1 採用沁恆 CH592F 低功耗藍牙晶片，搭配自行佈局之 PCB 天線（依公開參考設計）與 π 型匹配網路。發送器與標籤共用同一份電路板設計、料表與韌體，角色與組別於燒錄時寫入（硬體同時支援日後之按鍵配對與網頁藍牙設定），以降低打樣與組裝費用。詳見 [需求規格](docs/requirements.md)、[硬體設計說明](docs/hardware-design.md) 、[韌體行為說明](docs/firmware-behavior.md) 與 [設計檢討](docs/design-review-v1.md)。

## 目錄結構

| 路徑 | 內容 |
|---|---|
| `docs/` | 需求規格、設計流程與評估文件 |
| `hardware/` | KiCad 電路與電路板設計、BOM 與嘉立創組裝檔 |
| `firmware/` | 標籤與發送器韌體 |
| `tools/` | 讀原理圖／電路板、DRC、射頻計算、規格書搜尋等 Python 工具（見 [tools/README.md](tools/README.md)） |

重要設計決策見 [設計決策紀錄](docs/decisions/README.md)，開發過程之經驗見 [經驗紀錄](docs/lessons-learned.md)。目前佈局進度、待解決問題與交接說明見 [佈局進度與交接](docs/layout-status.md)；嘉立創下單流程見 [打樣指南](docs/jlc-ordering-guide.md)。

## 開發環境

電路設計建議使用 KiCad 8 以上版本（目前開發使用 KiCad 10）。設計檔以 KiCad 7 格式儲存，KiCad 7 以上皆可開啟；以較新版本存檔後，舊版即無法開啟，協作者請使用相同或較新之版本。專案所用之符號與封裝皆收錄於 `hardware/kicad/` 內之專案庫，不依賴各版本 KiCad 內建庫之名稱。設計輔助工具與設定步驟見 [開發環境](docs/dev-environment.md)。

## 專案狀態

需求定義完成，進入電路設計階段。

## 授權

硬體設計採 CERN-OHL-P-2.0，韌體採 MIT，文件採 CC BY 4.0，詳見 [LICENSE.md](LICENSE.md)。
