"""資料時效檢查（core/datahealth.py）的測試（2027-01-01）。用暫存資料夾建立假資料，不碰真實 data/。"""
import os, sys, json, tempfile, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import datahealth as H


def make_root(last="2027-01-05", days=None, pc="100", revenue_month=(2026, 12), macro="2027-01-05 18:00",
              holidays=(), dup=False, bad_hl=False, drop=()):
    days = days or ["2027-01-04", last] if last != "2027-01-04" else ["2027-01-04"]
    root = tempfile.mkdtemp()
    j = lambda *p: os.path.join(root, *p)
    for d in ("data/tw/days", "data/tw/revenue", "data/fut", "data/insti", "data/macro"): os.makedirs(j(d), exist_ok=True)
    ds = list(days) + ([days[-1]] if dup else [])
    with open(j("data/tw/taiex.csv"), "w") as f:
        f.write("Date,Open,High,Low,Close\n")
        for k, d in enumerate(ds):
            h = 99 if (bad_hl and k == len(ds) - 1) else 101
            f.write(f"{d},100,{h},99,100\n")
    with open(j("data/fut/tx_daily.csv"), "w") as f:
        f.write("date,session,contract,open,high,low,close,volume,settle,oi\n")
        for d in days: f.write(f"{d},day,202701,100,101,99,100,1,100,1\n{d},night,202701,100,101,99,100,1,,\n")
    with open(j("data/fut/chips_daily.csv"), "w") as f:
        f.write("日期,外資台指期淨未平倉,PC未平倉比(%)\n")
        for d in days: f.write(f"{d},,{pc}\n")
    with open(j("data/fut/basis_daily.csv"), "w") as f:
        f.write("日期,近月收盤\n")
        for d in days: f.write(f"{d},100\n")
    for d in days:
        if d not in drop: json.dump({}, open(j("data/tw/days", d + ".json"), "w"))
    json.dump({"date": days[-1]}, open(j("data/insti/latest.json"), "w"))
    y, m = revenue_month
    open(j("data/tw/revenue/2330.csv"), "w").write(f"date,revenue_year,revenue_month,revenue\n2026-11-01,{y},{m},1\n")
    json.dump({"updated": macro}, open(j("data/macro/latest.json"), "w"))
    json.dump(list(holidays), open(j("data/holidays.json"), "w"))
    return root


T = lambda s: dt.datetime.fromisoformat(s)


def test_all_fresh_gate_open():
    r = H.check(make_root(), now=T("2027-01-05 19:00"))
    assert all(v["status"] == "最新" for v in r["sources"].values()), {k: v["why"] for k, v in r["sources"].items()}
    assert all(g["new_positions"] for g in r["gate"].values())


def test_before_deadline_is_not_yet_published_and_waits():
    """1/6 16:00：還沒有 1/6 的資料 → 尚未公布；v1 等待（不是禁止）"""
    r = H.check(make_root(), now=T("2027-01-06 16:00"))
    assert r["sources"]["加權指數"]["status"] == "尚未公布"
    assert r["gate"]["tx.v1"]["state"] == "等待資料" and not r["gate"]["tx.v1"]["new_positions"]


def test_after_deadline_missing_is_stale_and_blocks():
    r = H.check(make_root(), now=T("2027-01-06 19:00"))
    assert r["sources"]["加權指數"]["status"] == "過期"
    assert r["gate"]["tx.v1"]["state"] == "禁止新倉" and r["level"] == "🔴"
    assert r["hint"] and "holidays.json" in r["hint"]            # 三個主要來源都缺同一天 → 提醒確認是否休市


def test_missing_all_market_data_is_never_assumed_holiday():
    """無人值守原則：排程整個壞掉時不能推定休市而放行；隔天早上也還是禁止新倉"""
    r = H.check(make_root(), now=T("2027-01-07 08:30"))           # 少了 1/6
    assert r["gate"]["tx.v1"]["new_positions"] is False and r["gate"]["sf.lu2rev"]["new_positions"] is False


def test_known_holiday_is_skipped():
    r = H.check(make_root(holidays=["2027-01-06"]), now=T("2027-01-06 19:00"))
    assert r["sources"]["加權指數"]["status"] == "最新" and r["gate"]["tx.v1"]["new_positions"]


def test_weekend_uses_friday():
    r = H.check(make_root(last="2027-01-08", days=["2027-01-07", "2027-01-08"]), now=T("2027-01-10 12:00"))
    assert r["sources"]["加權指數"]["status"] == "最新" and r["sources"]["加權指數"]["expected"] == "2027-01-08"


def test_duplicate_date_fails():
    r = H.check(make_root(dup=True), now=T("2027-01-05 19:00"))
    assert r["sources"]["加權指數"]["status"] == "失敗" and "重複" in r["sources"]["加權指數"]["why"]
    assert r["gate"]["tx.v1"]["state"] == "禁止新倉"


def test_high_below_open_fails():
    r = H.check(make_root(bad_hl=True), now=T("2027-01-05 19:00"))
    assert r["sources"]["加權指數"]["status"] == "失敗" and "矛盾" in r["sources"]["加權指數"]["why"]


def test_missing_pc_value_fails_only_v1():
    """P/C 空白：v1（用 P/C 加碼）禁止新倉；v1＋緩衝（不用 P/C）和個股期不受影響"""
    r = H.check(make_root(pc=""), now=T("2027-01-05 19:00"))
    assert r["sources"]["P/C 未平倉比"]["status"] == "失敗"
    assert not r["gate"]["tx.v1"]["new_positions"] and r["gate"]["tx.v1.buf2"]["new_positions"] and r["gate"]["sf.lu2rev"]["new_positions"]


def test_empty_foreign_column_is_only_a_warning():
    r = H.check(make_root(), now=T("2027-01-05 19:00"))
    assert r["sources"]["P/C 未平倉比"]["status"] == "最新" and any("外資" in w for w in r["sources"]["P/C 未平倉比"]["warnings"])


def test_missing_file_fails():
    root = make_root(); os.remove(os.path.join(root, "data/fut/basis_daily.csv"))
    r = H.check(root, now=T("2027-01-05 19:00"))
    assert r["sources"]["期現貨價差"]["status"] == "失敗" and not r["gate"]["tx.v1"]["new_positions"]


def test_stock_data_missing_blocks_only_stock_strategies():
    r = H.check(make_root(drop=("2027-01-05",)), now=T("2027-01-05 19:00"))
    assert r["sources"]["個股行情"]["status"] == "過期"
    assert not r["gate"]["sf.lu2rev"]["new_positions"] and r["gate"]["tx.v1"]["new_positions"]


def test_revenue_due_dates():
    """每月 10 日前公布上個月營收：1/5 只有 11 月 → 最新；1/12 還只有 11 月 → 過期"""
    assert H.check(make_root(revenue_month=(2026, 11)), now=T("2027-01-05 19:00"))["sources"]["月營收"]["status"] == "最新"
    r = H.check(make_root(revenue_month=(2026, 11), last="2027-01-12", days=["2027-01-11", "2027-01-12"]), now=T("2027-01-12 19:00"))
    assert r["sources"]["月營收"]["status"] == "過期" and not r["gate"]["sf.lu2rev"]["new_positions"]
    assert r["gate"]["sf.b10"]["new_positions"]                      # 強勢輪動不用營收


def test_stale_macro_does_not_block_trading():
    r = H.check(make_root(macro="2027-01-01 08:00"), now=T("2027-01-05 19:00"))
    assert r["sources"]["總經"]["status"] == "過期" and all(g["new_positions"] for g in r["gate"].values())


def test_apply_gate():
    r = H.check(make_root(), now=T("2027-01-06 19:00"))                  # 過期 → 禁止新倉
    assert H.apply_gate(r, "tx.v1", 1, 3)[0] == 1                           # 想加倉：維持
    assert H.apply_gate(r, "tx.v1", 3, 1)[0] == 1                           # 減倉：照常
    ok = H.check(make_root(), now=T("2027-01-05 19:00"))
    assert H.apply_gate(ok, "tx.v1", 1, 3) == (3, "")
    assert H.apply_gate(None, "tx.v1", 0, 2)[0] == 0                        # 讀不到報告：擋下
