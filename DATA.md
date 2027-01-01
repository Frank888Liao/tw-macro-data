# 資料目錄與欄位說明（給獨立審查者／研究者，2027-01-01）

本 repo 是**公開**的，不需要帳號、金鑰或密碼就能取得所有資料與程式。所有資料都來自官方免費來源（證交所、櫃買中心、期交所、公開資訊觀測站、FRED、國發會）。

## 1. 取得方式（三選一）

| 方式 | 指令／網址 | 適合 |
|---|---|---|
| 整包下載（不用 git） | `https://github.com/Frank888Liao/tw-macro-data/archive/refs/heads/main.zip` | 最簡單 |
| git 複製 | `git clone https://github.com/Frank888Liao/tw-macro-data.git` | 之後可以 `git pull` 更新 |
| 單一檔案 | `https://raw.githubusercontent.com/Frank888Liao/tw-macro-data/main/<路徑>`，例如 `.../main/data/tw/taiex.csv` | 只要某個檔 |

需要的軟體：Python 3.10 以上＋`numpy`（`pip install numpy`；測試另外可裝 `pytest`，沒有也能跑）。

**一鍵驗證**：`python3 testdata/run_e2e.py` → 跑全部單元測試＋小樣本端到端，輸出 `testdata/e2e_result.json`（每次應該完全相同）。

## 2. 資料總表

| 路徑 | 內容 | 期間 | 更新 | 來源（抓取程式） |
|---|---|---|---|---|
| `data/tw/taiex.csv` | 加權指數日 K | 2003-12～今 | 每個交易日 | 證交所（scripts/fetch_tw.py） |
| `data/tw/prices/{代號}.csv` | 個股／ETF 日 K（**未還原權息**） | 2015～今，272 檔（`data/tw/codes.txt`） | 每個交易日 | 證交所、櫃買（fetch_tw.py） |
| `data/tw/days/YYYY-MM-DD.json` | 全市場每日檔（上市＋上櫃所有股票） | 最近約 60 個交易日（滾動） | 每個交易日 | 證交所、櫃買（fetch_tw.py） |
| `data/tw/margin.csv` | 上市融資融券、維持率 | 2015～今 | 每個交易日（晚上） | 證交所（fetch_tw.py） |
| `data/tw/revenue/{代號}.csv` | 月營收 | 2015～今，258 檔 | 每月 10 日前 | 公開資訊觀測站（scripts/fetch_extra.py） |
| `data/tw/industry.json` | {代號: 產業別} | 最新 | 每月 | 公開資訊觀測站（fetch_extra.py） |
| `data/tw/ann.json` | 重大訊息 {發言日: {代號: [主旨…]}} | 最近 10 天 | 每天 | 公開資訊觀測站（fetch_extra.py） |
| `data/tw/market.json` | 全市場快照（類股漲跌、法人、漲跌家數） | 最新一天 | 每天 | fetch_extra.py |
| `data/tw/latest.csv` | 自選股快照 | 最新一天 | 每天 | fetch_tw.py |
| `data/insti/YYYY-MM-DD.json`、`latest.json`、`twse_flows.csv` | 三大法人現股買賣超 | 2026-11-24～今 | 每天 | 證交所（scripts/fetch_insti.py） |
| `data/fut/raw_daily/YYYYMM.csv` | **期交所台指期 TX 每日行情原始檔**（所有月份、一般＋盤後時段） | **2004-01～2026-12** | 使用者電腦下載（期交所擋雲端與 GitHub） | 期交所 futDataDown（tools/kelly/download_kelly.py，在 Project） |
| `data/fut/tx_daily_hist.csv` | 台指期近月連續日 K（由 raw_daily 整理） | 2004-01-02～2026-12-30 | 同上 | 同上 |
| `data/fut/tx_daily.csv` | 台指期近月日 K（排程每天抓） | 2026-10～今 | 每個交易日（期交所擋時會停） | 期交所（scripts/fetch_futdaily.py） |
| `data/fut/chips_daily.csv` | 台指期籌碼＋**P/C 未平倉比** | 2026-07～今 | 每個交易日 | 期交所（scripts/fetch_fut.py） |
| `data/fut/basis_daily.csv` | 期現貨價差 | 2026-07～今 | 每個交易日 | 期交所（fetch_fut.py） |
| `data/tick/TX_1m/YYYY-MM-DD.csv` | 台指期 1 分 K | 2026-11-16 起（期交所只留 30 天，每天累積） | 每個交易日 | 期交所（scripts/fetch_tick.py） |
| `data/macro/latest.json` | 美國與台灣總經（FRED 25 項、國發會景氣燈號與 PMI） | 最新值與近期序列 | 每天 2 次 | FRED、data.gov.tw（scripts/fetch_macro.py） |
| `data/tw/market_daily/YYYY-MM.csv.gz` | **全市場每日行情**（上市＋上櫃所有股票、ETF，含日後下市股） | 上市 2004-02-11～今、上櫃 2008～今（275 個月，838 萬列） | 每個交易日 | 證交所 MI_INDEX、櫃買 dailyQuotes（scripts/fetch_market.py） |
| `data/fin/income/YYYYQn.csv.gz`、`data/fin/balance/YYYYQn.csv.gz` | **財報彙總**：綜合損益表、資產負債表（上市＋上櫃全體公司） | 2013Q1～2026Q3（55 季） | 每週（公布季會更新） | 公開資訊觀測站彙總報表（scripts/fetch_fin.py） |
| `data/fut/pcr_daily.csv` | P/C 未平倉比（date,pcr_oi,source） | 2025-03-19～今（2004 起待使用者下載） | 併入排程 | 使用者下載檔＋chips_daily |
| `data/archive/company/YYYY-MM.csv.gz` | 上市櫃公司基本資料快照（上市日期、產業、股本…；上市 1,101＋上櫃 906 家） | 2027-01 起每月 | 每天覆蓋當月 | 證交所／櫃買 OpenAPI（scripts/fetch_archive.py） |
| `data/archive/industry/YYYY-MM.json` | 產業分類快照 | 2027-01 起每月 | 每天覆蓋當月 | fetch_archive.py |
| `data/archive/ann/YYYY-MM.json` | 重大訊息永久保存 | 2026-12-22 起 | 每天 | fetch_archive.py |
| `data/archive/revenue_first_seen.csv` | 月營收第一次出現在資料裡的日期（2027 前的標 before-2027-01-01） | 2027-01 起累積 | 每天 | fetch_archive.py |
| `data/macro/fred/{序列}.csv` | FRED 30 項完整歷史（利率、VIX、信用利差、S&P 500、那斯達克、道瓊…） | 各序列最早～今（例：聯邦基金利率 1954 起、10 年公債 1962 起、VIX 1990 起、那斯達克 1971 起；高收益債利差只有近 3 年、S&P 500／道瓊只有近 10 年，FRED 授權限制） | 每週 | FRED（fetch_archive.py fred） |
| `data/corp/delisted_twse.csv` | 終止上市公司（date,code,name） | 2001～今，268 家 | 每天 | 證交所（scripts/fetch_corp.py） |
| `data/corp/exdiv_twse.csv` | 上市除權除息計算結果（還原權息用） | 2003-06～今，18,845 筆 | 每天 | 證交所 TWT49U（fetch_corp.py） |
| `data/corp/tdcc/YYYY-MM-DD.csv` | 集保戶股權分散表（全市場 15 級距） | **2026-12-31 起每週累積**（官方只留最新一週） | 每週 | 集保結算所開放資料（fetch_corp.py） |
| `data/holidays.json` | 台股休市日 | 證交所公布的年度日程＋手動 | 每天 | 證交所 OpenAPI（scripts/fetch_holidays.py） |
| `data/health.json` | **資料品質與時效檢查報告**（每個來源的狀態、新倉閘門） | 最新 | 每天排程跑完後 | core/datahealth.py |

排程在 `.github/workflows/`：`tw-daily.yml`（台北 16:40、22:15、隔天 06:50）、`corp.yml`（台北 17:30）、`macro.yml`、`tick.yml` 等。資料庫擴充計畫見 `DATA_PLAN.md`。

## 3. 欄位說明

### data/tw/taiex.csv
`Date,Open,High,Low,Close`：日期（YYYY-MM-DD）、加權指數開高低收（點）。注意：加權指數的「開盤」≈ 前一天收盤，不能當成可成交價；回測成交一律用期貨開盤。

### data/tw/prices/{代號}.csv
`date,open,high,low,close,volume`：元、股數。**未還原權息**（除權息日會有跳空；研究程式把單日 > 10.5% 的跳空視為公司行動、不算漲停）。停牌日沒有資料列。

### data/tw/days/YYYY-MM-DD.json
| 鍵 | 內容 |
|---|---|
| `ix.taiex` | [收盤, 漲跌點, 漲跌%] |
| `L`／`O` | 上市／上櫃 {代號: [名稱, 收盤, 漲跌, 成交股數, 成交金額(元), 最高, 最低, 開盤]} |
| `mg` | {代號: 融資餘額(張)} |
| `pe` | {代號: [本益比, 殖利率%, 股價淨值比]} |
| `br` | 漲跌家數 {"上漲(漲停)": [家數, 漲停家數], …} |
| `tv`、`amt`、`lots`、`short` | 上市總成交金額(元)、融資金額(仟元)、融資張、融券張 |

### data/tw/margin.csv
`date,amount_k,lots,short,value_k,ratio`：融資金額(仟元)、融資張、融券張、融資部位市值(仟元)、維持率%（本專案自己的算法：Σ每檔融資張×1000×收盤 ÷ 融資金額）。

### data/tw/revenue/{代號}.csv
`date,revenue_year,revenue_month,revenue`：`date`＝營收月份的**次月 1 日**（例如 2026 年 11 月營收記在 2026-12-01），實際公布日是次月 10 日以前；**研究程式一律當作次月 11 日才知道**（保守，避免偷看）。revenue 單位：元。

### data/fut/raw_daily/YYYYMM.csv（期交所原始格式）
`交易日期,契約,到期月份(週別),開盤價,最高價,最低價,收盤價,漲跌價,漲跌%,成交量,結算價,未沖銷契約數,最後最佳買價,最後最佳賣價,歷史最高價,歷史最低價,是否因訊息面暫停交易,交易時段,價差對單式委託成交量`
- 日期格式 YYYY/MM/DD；`交易時段`＝一般／盤後；`到期月份` 含價差單（如 `202702/202703`）與週契約，要過濾。沒有成交時價格欄是 `-`。
- 盤後時段記在**下一個交易日**（期交所的規則）。
- 讀取與連續月建構：`research/v1/fut.py`（結算日前一天收盤轉倉）。

### data/fut/tx_daily_hist.csv、tx_daily.csv
`date,session,contract,open,high,low,close,volume,settle,oi`：session＝day／night；contract＝當天該時段成交量最大的單一月份合約（＝近月）；settle＝結算價；oi＝未平倉口數。

### data/fut/chips_daily.csv
`日期,大台近月,大台近月結算,結算漲跌,大台近月未平倉,外資台指期淨未平倉,投信台指期淨未平倉,自營台指期淨未平倉,外資買權淨未平倉,外資賣權淨未平倉,十大特定法人台指近月淨部位,散戶多空比_小台(%),散戶多空比_微台(%),PC未平倉比(%),月選未平倉最多_買權履約價,月選未平倉最多_賣權履約價`
- **P/C 未平倉比**＝賣權未平倉 ÷ 買權未平倉 × 100（V1 的加碼訊號用）。
- ⚠️ 2026-12-15 起期交所擋雲端，法人相關欄位空白；P/C 與價格欄正常。

### data/fut/basis_daily.csv
`日期,加權指數收盤,近月合約,近月收盤,收盤價差,收盤價差(%),近月13:30價,13:30對齊價差,13:30對齊價差(%),次月合約,次月收盤,次月收盤價差`（13:30 欄位需要逐筆資料，留空）。

### data/tick/TX_1m/YYYY-MM-DD.csv
`session,dt,contract,open,high,low,close,volume`：dt＝該分鐘開始時間（台北）；volume＝口數。

### data/tw/market_daily/YYYY-MM.csv.gz
`date,mkt,code,name,open,high,low,close,volume,value`：mkt＝TWSE／TPEX；volume＝股數；value＝元；未還原權息。包含當天有交易的**所有**證券（不含權證），所以日後下市的股票也在裡面 → 可以重建當時的完整股票池。週六補行交易日不在每日排程內（fetch_tw.py fill 會補 days/）。讀法：`pandas.read_csv(path)`（自動解壓）或 Python `gzip.open(path, "rt")`。

### data/fin/{income|balance}/YYYYQn.csv.gz（長格式）
`year,season,mkt,code,name,table,field,value`：mkt＝sii（上市）／otc（上櫃）；table＝官方彙總表的第幾張（一般業、金融業、保險業…欄位不同）；field＝官方欄位原文（例：「營業收入」「營業毛利（毛損）」「本期淨利（淨損）」「基本每股盈餘（元）」「權益總額」）；value 單位仟元（EPS 為元）。
**研究時的可得日期**：Q1→5/15、Q2→8/14、Q3→11/14、Q4→隔年 3/31（法定期限，保守）。損益表是「累計」數（Q2＝上半年），算單季要相減。

### data/corp/exdiv_twse.csv
`date,code,name,close_before,ref_price,value,kind,limit_up,limit_down,open_ref,ex_div_ref`：除權息日、代號、名稱、除權息前收盤、除權息參考價、權值＋息值、權／息／權息、漲停價、跌停價、開盤競價基準、減除股利參考價。**還原係數＝ref_price ÷ close_before**（把除權息日以前的價格乘上它）。不含減資。

### data/corp/tdcc/YYYY-MM-DD.csv（集保原檔格式）
`資料日期,證券代號,持股分級,人數,股數,占集保庫存數比例%`：持股分級 1～15 依集保定義（1＝1～999 股 … 15＝1,000,001 股以上），16＝差異數調整、17＝合計。

### data/health.json
`checked_at`、`level`（🟢／🟡／🔴）、`sources.{來源}.status`（最新／尚未公布／過期／失敗）＋`why`、`warnings`；`gate.{策略}`＝`new_positions`（能不能開新倉）、`state`、`why`。規則見 core/datahealth.py 開頭說明。

## 4. 重要限制（研究時一定要知道）

1. **倖存者偏差**：個股股票池（`research/sf/lab_universe.csv`、`codes.txt`）是「今天」的熱門股與個股期標的，不含下市、被剔除的股票 → 個股策略回測偏樂觀，做「飆股反向研究」時影響最大。
2. **未還原權息**：個股價格沒有還原。
3. **2025～2026 已經看過**：所有研究挑參數時都看過這段，視為樂觀估計；真正的驗證只有 2027 年起的紙上交易。
4. **P/C 歷史不完整**：repo 只有 2026-07 起（chips_daily）；2025-03～2026-06 在 Project 的 pcr_hist.csv；2004 起的完整歷史待使用者重新下載（期交所擋雲端）。
5. **台指期代理**：2024-07 微台上市前，用大台 TX 價格 × 每點 10 元當作微台（代理行情）。
6. **沒有的資料**：個股期契約的歷史成交量與未平倉、各時期實際保證金表、下市股票、券商額外加收的保證金。成交容量研究目前用現股成交量代理。
7. 期交所從 2026-12-27 起擋 GitHub 伺服器（HTTP 403），`tx_daily.csv`、`chips_daily.csv` 的法人欄位可能停更；`data/health.json` 會顯示。

## 5. 重跑研究（都在 repo 根目錄執行；會覆寫 results/ 對應檔）

| 研究 | 指令 | 結果檔 | 說明文件（Project） |
|---|---|---|---|
| 一鍵驗證（測試＋小樣本） | `python3 testdata/run_e2e.py` | testdata/e2e_result.json | — |
| V1 獲利來源拆解 A～J | `python3 research/v1/decompose.py` | results/v1_decompose_2027-01-01.json | planning/23 |
| V1 新舊副本對照 | `python3 research/v1/compare_copies.py` | （印在畫面） | planning/21 |
| V1 壓力測試（1,000 條） | `python3 research/v1/stress_core.py 1000` | results/v1_stress_core_2027-01-01.json | planning/21 |
| 資金模式 A～D（含可移轉資金、每日回撤） | `python3 research/modes3.py` | results/modes3_2027-01-01.json | planning/22 |
| 成交容量 0.1～2% | `python3 research/capacity.py` | results/capacity_v3_2027-01-01.json | planning/22 |
| 2根漲停集中度、進場時點 | `python3 research/sf/concentration.py` | results/sf_concentration_2027-01-01.json | planning/23 |
| 個股期策略大掃描（約 32 萬組，建議用 GitHub Actions） | `.github/workflows/sf-sweep.yml` | results/sf_sweep_*/、sf_overall.md | planning/18 |
| 資料時效檢查 | `python3 core/datahealth.py . data/health.json` | data/health.json | planning/25 |

環境變數（可不設）：`V1_RAW`（預設 data/fut/raw_daily）、`SF_DATA`（預設 data/tw）、`V1_PCR`（額外的 P/C 歷史檔，欄位 `date,pcr_oi`）。

## 6. 程式結構（和資料有關的部分）
- `core/v1acct.py`：台指期 V1 帳戶計算（唯一核心；帳務版本 1.0.1）
- `core/datahealth.py`：資料品質與時效、新倉閘門
- `research/sf/sfeng.py`：個股期成交引擎（整數口、容量、停牌／跌停、成本後曝險）；`space.py`、`ideas.py`：策略家族
- `research/v1/v1r.py`、`fut.py`：期交所原始檔 → 連續月行情
- 規則與版本：`strategies.json`；驗收條件：`ACCEPTANCE.md`；架構與無人值守原則：`ARCHITECTURE.md`
