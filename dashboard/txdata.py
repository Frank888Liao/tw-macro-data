#!/usr/bin/env python3
"""把期交所 fut_tx.csv（台指期每日行情）整理成近月連續價格。
- 只用一般交易時段（日盤）、單一月份合約（排除價差與週契約）。
- 每天選「最後交易日 > 今天」的最近月份，也就是結算日前一天收盤轉倉到下個月。
- 回傳每日：日期、合約、開高低收、是否轉倉日（今天持有的合約和昨天不同）、前一日同合約收盤（算報酬用）。
"""
import csv, sys, collections


def num(x):
    try:
        return float(x.replace(",", ""))
    except (ValueError, AttributeError):
        return None


def load_tx(path):
    rows = collections.defaultdict(dict)   # date -> contract -> (o,h,l,c,vol)
    last_day = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("交易時段", "一般").strip() not in ("一般", ""):
                continue
            m = (r.get("到期月份(週別)") or "").strip()
            if not (len(m) == 6 and m.isdigit()):
                continue
            o, h, l, c = (num(r[k]) for k in ("開盤價", "最高價", "最低價", "收盤價"))
            if not all(v and v > 0 for v in (o, h, l, c)):
                continue
            d = r["交易日期"].strip().replace("/", "-")
            rows[d][m] = (o, max(h, o, c), min(l, o, c), c, num(r["成交量"]) or 0)
            last_day[m] = max(last_day.get(m, d), d)
    dates = sorted(rows)
    # 仍在交易中的合約（資料最後一天還有報價）：用交割月第三個星期三當最後交易日
    import datetime as _dt
    end = dates[-1]
    for m, ld in list(last_day.items()):
        if ld == end:
            y, mo = int(m[:4]), int(m[4:])
            first = _dt.date(y, mo, 1)
            wed3 = first + _dt.timedelta(days=(2 - first.weekday()) % 7 + 14)
            last_day[m] = max(ld, wed3.isoformat())
    out, prev_ct = [], None
    for d in dates:
        cands = sorted(m for m in rows[d] if last_day[m] > d)
        if not cands:
            continue
        ct = cands[0]
        o, h, l, c, v = rows[d][ct]
        roll = prev_ct is not None and ct != prev_ct
        # 同一合約的前一日收盤（轉倉日用新合約的前一日收盤，代表昨天收盤就換倉）
        out.append({"date": d, "ct": ct, "o": o, "h": h, "l": l, "c": c, "vol": v, "roll": roll})
        prev_ct = ct
    # 前一日同合約收盤
    by_date = {d: rows[d] for d in dates}
    for i, r in enumerate(out):
        if i == 0:
            r["pc"] = r["o"]; continue
        pd = out[i - 1]["date"]
        r["pc"] = by_date[pd].get(r["ct"], (None,) * 4)[3] or out[i - 1]["c"]
    return out


if __name__ == "__main__":
    s = load_tx(sys.argv[1])
    print(len(s), s[0]["date"], s[-1]["date"], "轉倉次數", sum(r["roll"] for r in s))
    for r in s[-3:]:
        print(r)
