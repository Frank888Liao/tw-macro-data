# 後端除錯測試：在 bt/ 底下執行 python3 tests/test_backend.py（需要網路讀 GitHub；會建立 out_* 暫存資料夾）
import json, os, sys, subprocess, importlib, io, contextlib, csv, datetime as dt
R = []
FIN = set('2801 2834 2880 2881 2882 2883 2884 2885 2886 2887 2890 2891 2892 5876 5880 6005'.split())
def check(name, cond, info=""):
    R.append((name, bool(cond), info)); print(("✅" if cond else "❌"), name, info)

def run(cmd, env=None):
    e = dict(os.environ); e.update(env or {})
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, env=e, timeout=600)
    return p.returncode, p.stdout + p.stderr

# 1. 正常跑
rc, o = run("python3 rotation.py out && python3 stock_info.py out && python3 nd.py out")
check("正常：三支程式都成功", rc == 0, o.strip().splitlines()[-1][:120] if o else "")
rot = json.load(open("out/rot.json")); stk = json.load(open("out/stk.json")); nd = json.load(open("out/nd.json"))
check("rot：股票池 150 檔", len(rot["names"]) == 150)
check("rot：B10 預覽口數 ≥1 且名目 ≤ 權益/3", all(x["lots"] >= 1 and x["notional"] * x["lots"] <= rot["b10_equity"] / 3 + 1 for x in rot["b10_preview"]), str(rot["b10_preview"]))
check("rot：預覽標的都在前 10 名（流動性過濾後）", all(x["code"] in [y["code"] for y in rot["live"]] for x in rot["b10_preview"]))
check("stk：150 檔、沒有金融股、有排名的都 liquid", len(stk["stocks"]) == 150 and not any(s["code"] in FIN for s in stk["stocks"]) and all(s["liquid"] for s in stk["stocks"] if s["rank"]))
ranks = [s["rank"] for s in stk["stocks"] if s["rank"]]
check("stk：排名連續 1..n", ranks == list(range(1, len(ranks) + 1)), f"n={len(ranks)}")
check("stk：rot 與 stk 前 3 名一致", [x["code"] for x in rot["live"][:3]] == [s["code"] for s in stk["stocks"][:3]],
      f'{[x["code"] for x in rot["live"][:3]]} vs {[s["code"] for s in stk["stocks"][:3]]}')
check("stk：每檔都有保證金與合約", all(s["im"] and s["mm"] and s["mult"] in (100, 2000) for s in stk["stocks"]))
check("stk：持有標記為空（紙上 12 月才開始）", not any(s["hold"] for s in stk["stocks"]))
check("stk：融資有維持率", stk["margin"]["ratio"] is not None, str(stk["margin"]["ratio"]))
check("stk：研究結果都帶進去", all(k in stk for k in ("research", "esmall", "ewide")))
check("nd：機率表 5 組、加總天數＝n", len(nd["prob"]["rows"]) == 5 and sum(r["n"] for r in nd["prob"]["rows"]) == nd["prob"]["n"])
check("nd：tx_day 與 taiex 同一天", nd["tx_day"]["date"] == nd["taiex"]["date"], f'{nd["tx_day"]["date"]} {nd["taiex"]["date"]}')
nan = [f for f in ("rot.json", "stk.json", "nd.json") if "NaN" in open("out/" + f).read() or "Infinity" in open("out/" + f).read()]
check("JSON 裡沒有 NaN／Infinity", not nan, str(nan))

# 2. 網路全斷：stock_info、nd 不能當掉
rc, o = run("python3 stock_info.py out_nonet; python3 nd.py out_nonet", {"https_proxy": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9"})
ok = os.path.exists("out_nonet/stk.json") and os.path.exists("out_nonet/nd.json")
check("斷網：stock_info／nd 仍產生 JSON", ok, o.strip().splitlines()[-1][:120] if o else "")
if ok:
    s2 = json.load(open("out_nonet/stk.json")); n2 = json.load(open("out_nonet/nd.json"))
    check("斷網：錯誤有記錄", bool(s2["errors"]) and bool(n2["errors"]), f'{list(s2["errors"])} {list(n2["errors"])}')
rc, o = run("python3 rotation.py out_nonet2", {"https_proxy": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9"})
check("斷網：rotation 失敗時非 0 結束（RUN_GUIDE：略過）", rc != 0)

# 3. 換股日情境：把資料截到 11/03（11 月第一個交易日＝11/02 或 11/03）
import rotation as RT, pxdata
orig_get = RT.get
_ALL, _B = pxdata.load_all(RT.UNIVERSE)
def make_get(cut):
    def g(name):
        return [r for r in orig_get(name) if r["date"] <= cut]
    return g
def make_la(cut):
    return lambda codes, today=None: ({c: [r for r in _ALL[c] if r[0] <= cut] for c in codes}, _B)
for cut, ps, label in (("2026-11-02", "2026-06", "紙上已開始、今天是選股日"), ("2026-11-03", "2026-06", "紙上已開始、今天是換股日"),
                       ("2026-11-02", "2026-12", "紙上還沒開始、今天是選股日"), ("2026-06-01", "2026-06", "紙上第一個選股日")):
    importlib.reload(RT); RT.get = make_get(cut); RT.pxdata.load_all = make_la(cut); RT.PAPER_START = ps
    with contextlib.redirect_stdout(io.StringIO()):
        RT.main("out_s")
    r = json.load(open("out_s/rot.json"))
    info = f'last={r["last_date"]} rank_today={r["rank_today"]} new={r["new_lots"] or r["new_picks"]} eq={r["paper"]["eq"]} cur={r["current"] and r["current"].get("lots")}'
    if "選股日" in label:
        good = r["rank_today"] and r["new_picks"] is not None
        if ps <= cut[:7]:
            good = good and r["new_lots"] is not None and all(q >= 1 for q in r["new_lots"].values())
    else:
        good = (not r["rank_today"]) and r["current"] and r["current"].get("b10")
    check(f"換股：{label}", good, info)
    check(f"換股：{label}：月份表欄位完整", all({"month", "picks", "ret", "bh"} <= set(m) for m in r["months"]))

# 4. 紙上帳戶算術：權益變化 = Σ 口數×乘數×價差（月中有持倉的日子，逐日核對 8 天）
for _cut in ("2026-10-20", "2026-11-18", "2026-09-18", "2026-08-20", "2026-07-20", "2026-06-22"):     # 找一個月中有持倉的日子
    importlib.reload(RT); RT.get = make_get(_cut); RT.pxdata.load_all = make_la(_cut); RT.PAPER_START = "2026-04"
    with contextlib.redirect_stdout(io.StringIO()):
        RT.main("out_p")
    r = json.load(open("out_p/rot.json"))
    if r["current"].get("lots"):
        break
pc = r["paper"]["curve"]; lots = r["current"]["lots"]; mult = RT.mults()
C = {c: {d: cl for d, op, cl, tv in _ALL[c]} for c in lots}
bad = 0
for k in range(len(pc) - 8, len(pc)):
    d1, d0 = pc[k][0], pc[k - 1][0]
    exp = sum(q * mult[c] * (C[c][d1] - C[c][d0]) for c, q in lots.items() if abs(C[c][d1] / C[c][d0] - 1) <= 0.105)
    bad += abs((pc[k][1] - pc[k - 1][1]) - exp) > 2
check("紙上：有持倉時逐日權益變化＝口數×乘數×價差（8 天）", bool(lots) and bad == 0, f"持倉 {lots} 錯 {bad} 天")
check("紙上：權益從 20 萬開始", abs(pc[0][1] - 200000) < 200000 * 0.2)
RT.pxdata.load_all = pxdata.load_all

# 5. margin_hist.csv＋nd_result.json 存在時
with open("margin_hist.csv", "w") as f:
    w = csv.writer(f); w.writerow(["date", "amount_yi", "ratio"])
    d = dt.date(2025, 1, 2)
    for k in range(300):
        if d.weekday() < 5:
            w.writerow([d.isoformat(), 5000 + k, 165 - k * 0.05])
        d += dt.timedelta(days=1)
json.dump({"by": "夜盤", "n": 100, "range": ["2017-05-15", "2026-11-20"], "base_up": 52, "open_err": 0.31, "rows": [{"label": "x", "lo": -1, "hi": 1, "n": 100, "open_up": 50, "up": 52, "oc_up": 49, "avg": 0.1, "big_dn": 3, "big_up": 4}], "note": ""}, open("nd_result.json", "w"))
rc, o = run("python3 stock_info.py out_h && python3 nd.py out_h")
s3 = json.load(open("out_h/stk.json")); n3 = json.load(open("out_h/nd.json"))
check("有歷史：has_hist、百分位", s3["margin"]["has_hist"] and s3["margin"]["ratio_pct"] is not None, f'pct={s3["margin"]["ratio_pct"]} len={s3["margin"]["hist_len"]}')
check("有歷史：序列日期遞增不重複", [x[0] for x in s3["margin"]["series"]] == sorted(set(x[0] for x in s3["margin"]["series"])))
check("有驗證：nd 帶 validated", n3.get("validated", {}).get("open_err") == 0.31)
os.remove("margin_hist.csv"); os.remove("nd_result.json")

# 6. 警示邏輯：維持率跌破 140 只在跨越那天
import stock_info as SI
ser = [["d%d" % i, 5000, 150 - i * 3] for i in range(5)]   # 150,147,144,141,138
m = {"series": ser}
al = []
s = [x for x in m["series"] if x[2] is not None]
if len(s) >= 2 and s[-1][2] < SI.TH_BAD <= s[-2][2]:
    al.append("x")
check("警示：141→138 跨越 140 會觸發", al == ["x"])

print("\n總結：", sum(1 for x in R if x[1]), "/", len(R), "通過")
json.dump([{"name": a, "ok": b, "info": c} for a, b, c in R], open("results.json", "w"), ensure_ascii=False)
