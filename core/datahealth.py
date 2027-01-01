#!/usr/bin/env python3
"""資料品質與時效檢查（2027-01-01，GPT 第四輪開發順序第 3 步；ARCHITECTURE.md 第 0 節「無人值守」）

每個資料來源給一個狀態：
  最新      ＝ 已經有「應該要有的最後一個交易日」的資料
  尚未公布  ＝ 少最新一天，但還沒到截止時間（正常，等排程再抓）
  過期      ＝ 過了截止時間還是少資料（排程失敗、來源被擋、格式改變…）
  失敗      ＝ 檔案不存在、讀不出來、或品質檢查沒過（日期重複、順序錯、價格不合理…）
另外有「提醒」：不影響交易的小問題（例如期交所法人欄位空白、單日漲跌超過 10%）。

新倉閘門（gate）：每套策略列出必要資料，任何一項「過期」或「失敗」→ 禁止新倉（只允許減倉、平倉）；
「尚未公布」→ 等待（排程時間到再算）。這樣使用者沒看手機時，系統也不會用過期資料加碼。

交易日怎麼判斷：週一～週五視為交易日，扣掉 data/holidays.json 的休市日（GitHub 排程每天從證交所休市日程更新，
也可以手動加，例如颱風假）。**不會自己推定休市**：清單沒有的平日缺資料一律算「過期」——
排程整個壞掉時所有來源都會缺資料，如果那時推定成休市，等於出錯時放行，違反「無法確認安全就停止新增風險」。
時間一律用台北時間。"""
import csv, datetime as dt, json, math, os

TPE = dt.timezone(dt.timedelta(hours=8))
STATUS_ORDER = {"最新": 0, "尚未公布": 1, "過期": 2, "失敗": 3}

# 每日來源：publish＝最早可能公布（台北時間），deadline＝當天這個時間還沒有就算過期
# critical_for：哪些策略需要它（gate 用）；market＝True 的三個主要來源：同一天全部缺資料時提醒「是否休市未登記」
SOURCES = {
    "加權指數": dict(kind="daily", path="data/tw/taiex.csv", reader="csv_date", date_col="Date", price_cols=["Open", "High", "Low", "Close"],
                  publish="14:00", deadline="18:00", market=True, critical_for=["tx.v1", "tx.v1.buf2"]),
    "台指期日K（日盤）": dict(kind="daily", path="data/fut/tx_daily.csv", reader="csv_date", date_col="date", filter=("session", "day"),
                     price_cols=["open", "high", "low", "close"], publish="14:00", deadline="18:00", market=True, critical_for=["tx.v1", "tx.v1.buf2"]),
    "P/C 未平倉比": dict(kind="daily", path="data/fut/chips_daily.csv", reader="csv_date", date_col="日期", need_cols=["PC未平倉比(%)"],
                    warn_cols=["外資台指期淨未平倉"], publish="15:00", deadline="18:00", critical_for=["tx.v1"]),
    "期現貨價差": dict(kind="daily", path="data/fut/basis_daily.csv", reader="csv_date", date_col="日期", need_cols=["近月收盤"],
                  publish="14:00", deadline="18:00", critical_for=["tx.v1", "tx.v1.buf2"]),
    "個股行情": dict(kind="daily", path="data/tw/days", reader="dir_dates", publish="14:30", deadline="18:00", market=True,
                 critical_for=["sf.lu2rev", "sf.combo3", "sf.b10"]),
    "三大法人（現股）": dict(kind="daily", path="data/insti/latest.json", reader="json_date", publish="15:30", deadline="18:00", critical_for=[]),
    "月營收": dict(kind="monthly", path="data/tw/revenue/2330.csv", reader="revenue", due_day=10, critical_for=["sf.lu2rev", "sf.combo3"]),
    "總經": dict(kind="stamp", path="data/macro/latest.json", reader="json_updated", max_age_h=36, critical_for=[]),
}
STRATEGIES = ["tx.v1", "tx.v1.buf2", "sf.lu2rev", "sf.combo3", "sf.b10"]


def _hm(s):
    h, m = s.split(":"); return dt.time(int(h), int(m))


def _d(s):
    return dt.date.fromisoformat(s[:10])


# ───────── 讀取：回傳 {"dates": [...], "rows": {date: row}} 或丟出例外 ─────────

def read_source(root, spec):
    p = os.path.join(root, spec["path"]); r = spec["reader"]
    if r == "dir_dates":
        ds = sorted(f[:-5] for f in os.listdir(p) if f.endswith(".json") and f[:4].isdigit())
        return {"dates": ds, "rows": {}}
    if r == "json_date":
        return {"dates": [json.load(open(p, encoding="utf-8"))["date"]], "rows": {}}
    if r == "json_updated":
        return {"updated": json.load(open(p, encoding="utf-8"))["updated"]}
    if r == "revenue":
        rows = list(csv.DictReader(open(p, encoding="utf-8-sig")))
        return {"months": sorted((int(x["revenue_year"]), int(x["revenue_month"])) for x in rows)}
    rows = list(csv.DictReader(open(p, encoding="utf-8-sig")))
    if spec.get("filter"):
        k, v = spec["filter"]; rows = [x for x in rows if x.get(k) == v]
    dates = [x[spec["date_col"]].strip().replace("/", "-") for x in rows]
    return {"dates": dates, "rows": dict(zip(dates, rows))}


# ───────── 品質檢查 ─────────

def quality(spec, data, lookback=60):
    """回傳 (錯誤清單, 提醒清單)。只檢查最近 lookback 筆，避免舊資料的歷史問題一直干擾。"""
    err, warn = [], []
    ds = data.get("dates")
    if ds is not None:
        if not ds: return ["沒有任何資料"], warn
        tail = ds[-lookback:]
        if len(set(tail)) != len(tail): err.append("日期重複")
        if tail != sorted(tail): err.append("日期順序錯誤")
    rows = data.get("rows") or {}
    if rows and ds:
        last = rows[ds[-1]]
        for c in spec.get("need_cols", []):
            v = (last.get(c) or "").strip()
            try: ok = v != "" and math.isfinite(float(v.replace(",", "")))
            except ValueError: ok = False
            if not ok: err.append(f"最新一天缺「{c}」")
        for c in spec.get("warn_cols", []):
            if not (last.get(c) or "").strip(): warn.append(f"最新一天「{c}」空白（不影響交易）")
        pc = spec.get("price_cols")
        if pc:
            prev = None
            for d in ds[-lookback:]:
                try: o, h, l, c = (float(rows[d][k]) for k in pc)
                except (ValueError, TypeError, KeyError): err.append(f"{d} 價格讀不出來"); continue
                if min(o, h, l, c) <= 0 or any(math.isnan(x) for x in (o, h, l, c)): err.append(f"{d} 價格不是正數")
                elif h < max(o, c) - 1e-9 or l > min(o, c) + 1e-9: err.append(f"{d} 高低價和開收盤矛盾")
                if prev and abs(c / prev - 1) > 0.10: warn.append(f"{d} 單日漲跌 {c / prev - 1:+.1%}（請確認是否正確）")
                prev = c
    return err, warn


# ───────── 交易日與時效 ─────────

def weekdays_back(d, n=10):
    out = []
    while len(out) < n:
        if d.weekday() < 5: out.append(d)
        d -= dt.timedelta(days=1)
    return out


def expected_date(now, publish, holidays):
    """應該要有資料的最後一個交易日：今天（過了公布時間）或之前最近的交易日；只跳過 holidays 清單裡的休市日"""
    today = now.date()
    for d in weekdays_back(today, 30):
        if d == today and now.time() < publish: continue
        if d.isoformat() in holidays: continue
        return d
    return today


def check(root, now=None, holidays=None, sources=None):
    """回傳 {"checked_at", "sources": {名稱: {...}}, "gate": {策略: {...}}, "overall"}"""
    now = now or dt.datetime.now(TPE)
    if now.tzinfo is None: now = now.replace(tzinfo=TPE)
    now = now.astimezone(TPE)
    sources = sources or SOURCES
    if holidays is None:
        hp = os.path.join(root, "data", "holidays.json")
        holidays = set(json.load(open(hp, encoding="utf-8"))) if os.path.exists(hp) else set()
    loaded = {}
    for name, spec in sources.items():
        try: loaded[name] = read_source(root, spec)
        except Exception as e: loaded[name] = e                      # noqa
    all_missing = []                                  # 主要市場來源全部缺同一天：多半是休市日沒登記，或排程整個壞掉 → 提醒
    out = {}
    for name, spec in sources.items():
        v = loaded[name]; rec = {"path": spec["path"], "critical_for": spec["critical_for"], "warnings": []}
        if isinstance(v, Exception):
            rec.update(status="失敗", why=f"讀不出來：{type(v).__name__}: {v}"); out[name] = rec; continue
        if spec["kind"] == "stamp":
            up = dt.datetime.strptime(v["updated"], "%Y-%m-%d %H:%M").replace(tzinfo=TPE)
            age = (now - up).total_seconds() / 3600
            rec.update(last=v["updated"], status="最新" if age <= spec["max_age_h"] else "過期",
                       why=f"{age:.0f} 小時前更新（上限 {spec['max_age_h']} 小時）")
            out[name] = rec; continue
        if spec["kind"] == "monthly":
            y, m = v["months"][-1]
            today = now.date(); need = (today.year, today.month - 1) if today.day > spec["due_day"] else (today.year, today.month - 2)
            need = (need[0] - 1, need[1] + 12) if need[1] <= 0 else need
            rec.update(last=f"{y}-{m:02d}", need=f"{need[0]}-{need[1]:02d}")
            if (y, m) >= need: rec.update(status="最新", why=f"已有 {y} 年 {m} 月營收")
            else:
                prev = (need[0], need[1] - 1) if need[1] > 1 else (need[0] - 1, 12)
                late = (y, m) < prev
                rec.update(status="過期" if late or today.day > spec["due_day"] + 1 else "尚未公布",
                           why=f"最新只有 {y} 年 {m} 月，應有 {need[0]} 年 {need[1]} 月（每月 {spec['due_day']} 日前公布）")
            out[name] = rec; continue
        err, warn = quality(spec, v)
        rec["warnings"] = warn
        last = v["dates"][-1] if v["dates"] else None
        exp = expected_date(now, _hm(spec["publish"]), holidays)
        rec.update(last=last, expected=exp.isoformat())
        if err:
            rec.update(status="失敗", why="；".join(dict.fromkeys(err)))
        elif last and _d(last) >= exp:
            rec.update(status="最新", why=f"已有 {exp.isoformat()} 的資料")
        else:
            missing_today = exp == now.date()
            before_deadline = missing_today and now.time() < _hm(spec["deadline"])
            if not before_deadline and spec.get("market"): all_missing.append((name, exp.isoformat()))
            rec.update(status="尚未公布" if before_deadline else "過期",
                       why=(f"還沒有 {exp.isoformat()} 的資料（{spec['deadline']} 前算正常）" if before_deadline
                            else f"最新只到 {last}，應有 {exp.isoformat()}（截止 {spec['deadline']}）"))
        out[name] = rec
    n_market = sum(1 for sp in sources.values() if sp.get("market"))
    hint = None
    if n_market and len(all_missing) == n_market and len({d for _, d in all_missing}) == 1:
        hint = (f"加權指數、台指期、個股行情都缺 {all_missing[0][1]}：如果那天休市（颱風假等），請把日期加進 data/holidays.json；"
                "否則是排程或資料來源出問題。確認前維持禁止新倉。")
    gate = {}
    for s in STRATEGIES:
        need = {k: out[k] for k in out if s in out[k]["critical_for"]}
        bad = [k for k, r in need.items() if r["status"] in ("過期", "失敗")]
        wait = [k for k, r in need.items() if r["status"] == "尚未公布"]
        if bad:
            g = dict(new_positions=False, state="禁止新倉", why="、".join(f"{k}{need[k]['status']}" for k in bad) + " → 只允許減倉或平倉")
        elif wait:
            g = dict(new_positions=False, state="等待資料", why="、".join(wait) + " 尚未公布 → 排程時間到再算")
        else:
            g = dict(new_positions=True, state="正常", why="必要資料都是最新")
        g["needs"] = list(need)
        gate[s] = g
    worst = max((STATUS_ORDER[r["status"]] for r in out.values()), default=0)
    level = "🔴" if any(not g["new_positions"] and g["state"] == "禁止新倉" for g in gate.values()) else ("🟡" if worst >= 1 or any(r["warnings"] for r in out.values()) else "🟢")
    return {"checked_at": now.strftime("%Y-%m-%d %H:%M"), "level": level, "sources": out, "gate": gate, "hint": hint,
            "holidays_known": len(holidays)}


def apply_gate(rep, strategy, lots_now, lots_want):
    """把閘門套到明天的下單計畫：能加倉就照訊號；被擋下（禁止新倉／等待資料／沒有檢查報告）時只允許維持或減少口數。
    rep＝None（讀不到 health.json）視同失敗 → 擋下。回傳 (允許口數, 說明)"""
    if rep is None:
        g = {"new_positions": False, "state": "禁止新倉", "why": "讀不到資料檢查報告（health.json）"}
    else:
        g = rep.get("gate", {}).get(strategy) or {"new_positions": False, "state": "禁止新倉", "why": f"報告裡沒有 {strategy}"}
    if g["new_positions"] or lots_want <= lots_now:
        return lots_want, ("" if g["new_positions"] else f"{g['state']}（{g['why']}），但這次是減倉或不變，照常執行")
    return lots_now, f"{g['state']}：{g['why']}。訊號想加到 {lots_want} 口，維持 {lots_now} 口"


def summary_text(rep):
    lines = [f"{rep['level']} 資料檢查 {rep['checked_at']}（台北）"]
    for k, r in rep["sources"].items():
        lines.append(f"  {r['status']:4s} {k}：{r['why']}" + ("" if not r["warnings"] else "｜提醒：" + "；".join(r["warnings"][:2])))
    if rep.get("hint"): lines.append("  ⚠️ " + rep["hint"])
    lines.append("新倉閘門：")
    for s, g in rep["gate"].items():
        lines.append(f"  {g['state']:4s} {s}：{g['why']}")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    rep = check(root)
    print(summary_text(rep))
    if len(sys.argv) > 2:
        json.dump(rep, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
