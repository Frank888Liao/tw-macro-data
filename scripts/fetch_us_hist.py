"""美股長期歷史（FRED，免金鑰）→ data/macro/hist/{id}.csv（date,value）。v1 改良研究用（美股濾網）。
NASDAQCOM 那斯達克綜合指數（1971 起）、VIXCLS 美股 VIX（1990 起）、DGS10 美債 10 年、BAMLH0A0HYM2 高收益債利差（1996 起）。"""
import os, time, urllib.request
UA = {"User-Agent": "Mozilla/5.0"}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "macro", "hist")
os.makedirs(OUT, exist_ok=True)
for sid in ("NASDAQCOM", "VIXCLS", "DGS10", "BAMLH0A0HYM2"):
    for k in range(3):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=1990-01-01", headers=UA), timeout=120).read().decode("utf-8-sig")
            lines = raw.strip().splitlines()
            rows = [l for l in lines[1:] if l.split(",")[1] not in (".", "")]
            open(os.path.join(OUT, sid + ".csv"), "w").write("date,value\n" + "\n".join(rows) + "\n")
            print(sid, len(rows), rows[0][:10], rows[-1][:10]); break
        except Exception as e:  # noqa
            print("!", sid, e); time.sleep(10)
