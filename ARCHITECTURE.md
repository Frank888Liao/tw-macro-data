# 系統架構與未來部署（2027-01-01 預留，尚未實作券商串接）

## 最終目標
Windows 專用電腦上獨立運作的量化投資平台：**Python 後端（常駐）＋網頁前端（五大中心）＋本機資料庫**。
後端必須能脫離 Claude、GPT、GitHub Actions 與瀏覽器獨立運作；AI 當天無法使用時，訊號、風控、警報照常。

| 元件 | 負責 | 不負責 |
|---|---|---|
| GitHub | 版本管理、自動測試、資料蒐集、研究掃描 | 正式下單 |
| Claude／GPT（聊天或 API） | 開發、研究、新聞解讀、獨立審查 | 正式下單、修改正式策略（需使用者批准） |
| 本機主程式（未來） | 行情、策略、共同資金、風控、下單、對帳、警報 | — |
| 網頁前端 | 顯示與操作（電腦、手機遠端） | 任何金融計算（一律讀後端結果） |

## 分層（目前的程式已照這個方向放）
```
data/        行情與基本面（統一格式 Bar）      ← 現在：GitHub Actions 抓；未來：＋券商行情 API
core/        策略訊號、帳戶計算、共同資金、風控  ← 現在：core/v1acct.py；研究與每日共用
broker/      券商轉接（未來）：紙上／半自動／全自動，統一 Order／Fill／Position／Account
app/         常駐主程式、排程、警報、本機資料庫、網頁 API（未來）
dashboard/   現有看板（逐步改成只讀 app 的結果）
research/    回測與參數研究（只用 core，不自己算帳）
```

## 四種運作模式（共用同一套 core，只換行情來源與下單方式）
| 模式 | 行情 | 下單 | 真實資金 |
|---|---|---|---|
| backtest 歷史回測 | 歷史 Bar | 模擬成交 | 否 |
| paper 即時模擬（預設） | 即時 Bar | 模擬成交 | 否 |
| semi 半自動 | 即時 | 系統備單 → 使用者確認 → 券商 | 是 |
| auto 全自動 | 即時 | 系統依已批准規則 → 券商 | 是 |
**預設永遠是 paper。semi／auto 需要使用者在本機明確授權（設定檔＋確認），GitHub 與網頁都不能切換。**

## 統一資料格式（草案，之後寫成 core/types.py）
- Bar：symbol、date（或 datetime）、open、high、low、close、volume、session（day／night）、kind（PROXY_TX／REAL_TMF／EST_INDEX／BROKER…）
- Order：id（訊號日＋策略版本＋商品，防重複下單）、strategy@version、symbol、side、qty、type（市價／限價）、limit、tif、mode
- Fill：order_id、qty、price、fee、tax、time、status（全部／部分成交、拒單、取消）
- Position：symbol、qty、avg_price、margin_used
- Account：equity、available、margin_used、reserve、risk_ratio、broker_time
- Reject：order_id、reason（額度不足、超過曝險、賣不掉、資料過期、被動超限…）→ 顯示在「交易被拒絕原因」

## 安全機制（semi／auto 之前必須完成並測試）
防重複下單（Order.id 冪等）、單筆與每日最大口數、合計最大曝險（共同資金中心）、異常價格保護、
斷線保護（失聯即停止新增、恢復後先對帳）、自動對帳（券商庫存 vs 系統）、部分成交與拒單處理、
每日損失上限、獨立監控程式（主程式當機就通知）、緊急停止分三個獨立按鈕：停止下單／取消委託／全部平倉。

## 券商（待查證後決定）
- 元大期貨：目前行情 API 為 Windows COM 元件（需系統管理員安裝），交易與行情需申請核准。→ 主程式需 Windows。
- 其他選項：永豐 Shioaji（Python、跨平台、網頁自助申請金鑰）等。broker/ 轉接層讓未來換券商只改這一層。

## 秘密資料
帳號、密碼、API 金鑰、憑證只放本機（環境變數或加密設定檔），**永遠不進 GitHub、不進網頁、不進 Claude／GPT 對話**。
