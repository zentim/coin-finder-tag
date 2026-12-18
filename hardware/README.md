# hardware

| 路徑 | 內容 |
|---|---|
| [bom-v1.md](bom-v1.md) | v1 料表與嘉立創零件編號 |
| [kicad/coin-finder-tag.kicad_sch](kicad/coin-finder-tag.kicad_sch) | 電路圖（KiCad 7 格式，可由較新版本開啟並轉存） |
| [kicad/coin-finder-tag.pdf](kicad/coin-finder-tag.pdf) | 電路圖 PDF |

## 專案庫

| 檔案 | 內容 |
|---|---|
| `kicad/cft.kicad_sym`（`sym-lib-table`，庫名 `cft`） | 電路圖所用之全部符號 |
| `kicad/coin-finder-tag.pretty`（`fp-lib-table`，庫名 `coin-finder-tag`） | 電路板所用之全部封裝 |

封裝中，電池座（BatteryHolder_LianXin_CR2032-BS-6）與蜂鳴器（Buzzer_8.5x8.5mm_SMD_4Pad）為本專案自製；其餘複製自 KiCad 7 內建庫，以免不同版本之庫名稱或內容變動導致「從電路圖更新電路板」找不到封裝。蜂鳴器之兩個固定焊盤無編號，不對應符號接腳。3D 模型仍引用 KiCad 內建之 3D 模型庫，缺少時僅影響 3D 檢視，不影響生產檔。

設計規則（線寬與間距 0.15 mm、導通孔 0.6／0.3 mm、銅與板邊 0.3 mm）存於 `coin-finder-tag.kicad_pro`。電路板佈局於 `wip-layout` 分支，進度見 [佈局進度](../docs/layout-status.md)（該分支）。
