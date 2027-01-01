"""期交所 raw_daily → 連續近月（日盤＋夜盤），轉倉在到期日前一天收盤。"""
import csv, glob, datetime as dt, re
def third_wed(y, m):
    d = dt.date(y, m, 15)
    while d.weekday() != 2: d += dt.timedelta(days=1)
    return d
def load(folder):
    P = {}   # (date, sess) -> {month: (o,h,l,c)}
    for fn in sorted(glob.glob(folder + "/*.csv")):
        rd = csv.reader(open(fn, encoding="utf-8"))
        next(rd, None)
        for r in rd:
            if len(r) < 18 or r[1].strip() != "TX": continue
            ct = r[2].strip()
            if not re.fullmatch(r"\d{6}", ct): continue
            try: o, h, l, c = (float(r[i]) for i in (3, 4, 5, 6))
            except ValueError: continue
            if not (o and c): continue
            y, m, d = r[0].strip().split("/")
            sess = "night" if "盤後" in r[17] else "day"
            P.setdefault((f"{int(y):04d}-{int(m):02d}-{int(d):02d}", sess), {})[ct] = (o, h, l, c)
    return P
def held(date, months):
    t = dt.date.fromisoformat(date)
    ok = [m for m in months if third_wed(int(m[:4]), int(m[4:])) > t]
    return min(ok) if ok else None
