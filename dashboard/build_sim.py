#!/usr/bin/env python3
"""微台交易紀錄頁（自動模擬＋實盤對帳單）：把最新台指期近月收盤（近 250 日）、v1 訊號、v1 紙上交易（自動模擬：每日權益、口數、收盤、成交明細）
嵌入 sim_template.html → out/sim.html。
用法：python3 build_sim.py out（需先跑 v1_daily.py out）"""
import sys, os, json, datetime as dt
import v1_daily as V
out = sys.argv[1] if len(sys.argv) > 1 else "out"
here = os.path.dirname(os.path.abspath(__file__))
basis = V.load_basis()
days = sorted(basis)[-250:]
v1 = json.load(open(os.path.join(out, "v1.json"), encoding="utf-8"))
tw = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
def wed3(y, m):
    first = dt.date(y, m, 1)
    return first + dt.timedelta(days=(2 - first.weekday()) % 7 + 14)
t = tw.date(); s = wed3(t.year, t.month)
if s < t:
    s = wed3(t.year + (t.month == 12), t.month % 12 + 1)
pp = v1["paper"]
data = {
    "generated": tw.strftime("%Y-%m-%d %H:%M"),
    "hist": [[d, basis[d]["fut"], basis[d]["ct"]] for d in days],
    "settle": s.isoformat(),
    "v1": {k: v1.get(k) for k in ("date", "lev", "why", "why_text", "close", "ma20", "ma60", "fut_px")},
    "paper": {"start": pp["start"], "status": pp["status"],
              # [日期, 權益, 收盤持有口數, 近月收盤]
              "equity": [[e[0], e[1], e[2], (e[3] if len(e) > 3 else None)] for e in pp.get("equity", [])],
              "trades": [{k: tr.get(k) for k in ("date", "act", "lots", "hold", "px", "note")} for tr in pp.get("trades", [])],
              "now": pp.get("now")},
    "defaults": {"cap": V.CAP, "fee": V.FEE, "tax": V.TAX, "imr": V.IMR, "pv": V.PV},
}
tpl = open(os.path.join(here, "sim_template.html"), encoding="utf-8").read()
html = tpl.replace("__SIM__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
open(os.path.join(out, "sim.html"), "w", encoding="utf-8").write(html)
print("built", os.path.join(out, "sim.html"), len(html), "bytes；最新近月", days[-1], basis[days[-1]], "；自動模擬成交", len(data["paper"]["trades"]), "筆")
