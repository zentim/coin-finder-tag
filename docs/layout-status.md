# 電路板佈局進度與下一步

最後更新：2026-12-18（分支 `wip-layout`）

## 目前狀態

- 電路板 35 × 45 mm，雙層、板厚 1.0 mm，零件全部置於正面（單面組裝）。
- 擺件完成：天線置於左上角並設禁布區，按鍵置於右上角，電池座置於下緣，燒錄測試點 TP1 置於電池座上方。
- 射頻路徑（U1 第 21 腳 → R2 → AE1，含 C7、C8 匹配）以腳本手動佈線。
- 其餘 34 條連線以 Freerouting 2.6.0 自動佈線，全部完成。
- 設計規則檢查（KiCad 7）：無間距、未連線、線寬或絲印錯誤；僅剩「目前設定未包含零件庫」之提示，為以腳本離線執行檢查所致。
- 擁擠區之 0402 被動元件參考標號已於絲印隱藏（C2、C3、C5、C6、R2、R3、Q1、AE1、L1），仍保留於組裝圖層。

## 檔案

| 檔案 | 用途 |
|---|---|
| `hardware/kicad/coin-finder-tag.kicad_pcb` | 已佈線之電路板 |
| `hardware/kicad/scripts/gen_sch.py` | 產生電路圖 |
| `hardware/kicad/scripts/gen_pcb.py`、`pcb_route.py` | 依網表擺件、射頻手動佈線、鋪銅 |
| `hardware/kicad/scripts/freerouting-input.dsn`、`freerouting-output.ses` | 自動佈線之輸入與結果 |
| `hardware/kicad/scripts/import_ses.py` | 將自動佈線結果匯回電路板 |
| `hardware/kicad/scripts/fixup.py` | 補兩處接地導通孔、隱藏擁擠之參考標號 |

腳本內含工作環境之絕對路徑，於其他電腦執行前需調整。

## 下一步

1. 於 KiCad 開啟電路板，以圖形介面目視檢查走線，特別是 U1 周邊、DC-DC 電感 L1 與 32 MHz 晶振 Y1 之走線長度。
2. 匯出 Gerber、鑽孔檔、料表與座標檔，上傳嘉立創檢查並預覽零件擺放；同時核對蜂鳴器焊墊（設計檢討 R14）。
3. 檢查完成後併入 `main`，更新硬體設計說明之佈局章節。
