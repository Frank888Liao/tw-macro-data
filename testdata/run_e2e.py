#!/usr/bin/env python3
"""小型行情資料的端到端測試（給獨立審查用，不需要完整歷史）
資料：testdata/ 底下的真實資料切片
  tw/taiex.csv         加權指數 2024-01 起
  tw/prices、revenue   16 檔個股期標的日 K 與月營收（2024-01 起）
  raw_daily/           期交所大台 TX 日資料 2025-01～2026-12（只留 TX）
流程：
  1. 單元測試：research/sf/tests（29 個）、core/tests（16 個，含和每日紙上交易的等價測試）、research/tests（4 個，資金移轉）、dashboard/tests/test_engine_switch.py（3 個，新舊引擎並跑）
  2. v1：共用核心 core/v1acct.py 跑 2025-03～2026-12（代理行情 TX×10），印出每月底權益與全部成交
  3. 個股期：2根漲停＋營收（2 檔）在 16 檔小股票池、20 萬整數口
  4. 把結果寫成 testdata/e2e_result.json（審查者重跑後應得到完全相同的檔案）
用法（repo 根目錄）：python3 testdata/run_e2e.py"""
import os, sys, json, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); TD = os.path.join(ROOT, "testdata")
os.environ.update(V1_RAW=os.path.join(TD, "raw_daily"), V1_TAIEX=os.path.join(TD, "tw", "taiex.csv"), SF_DATA=os.path.join(TD, "tw"))

print("== 1. 單元測試")
try:
    import pytest  # noqa
    HAVE_PYTEST = True
except ImportError:
    HAVE_PYTEST = False
    print("  ⚠️ 沒有安裝 pytest（pip install pytest）：改用內建方式逐一執行 test_ 開頭的函式（需要 pytest.raises 的測試會標示略過）")


def run_plain(d):
    """沒有 pytest 時：載入測試檔，逐一呼叫 test_ 函式；回傳 (通過, 失敗, 略過)"""
    import importlib.util, glob, traceback
    ok = bad = skip = 0
    files = [os.path.join(ROOT, d)] if d.endswith(".py") else sorted(glob.glob(os.path.join(ROOT, d, "test_*.py")))
    for f in files:
        spec = importlib.util.spec_from_file_location(os.path.basename(f)[:-3], f); m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        for name in sorted(n for n in dir(m) if n.startswith("test_")):
            try: getattr(m, name)(); ok += 1
            except ModuleNotFoundError as e:
                if "pytest" in str(e): skip += 1; print(f"    略過 {name}（需要 pytest）")
                else: raise
            except Exception:
                bad += 1; print(f"    ❌ {name}"); traceback.print_exc()
    return ok, bad, skip


for d in ("research/sf/tests", "core/tests", "research/tests", "dashboard/tests/test_engine_switch.py"):
    if HAVE_PYTEST:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", d], cwd=ROOT, capture_output=True, text=True)
        lines = (r.stdout + r.stderr).strip().splitlines()
        print(f"  {d}: {lines[-1] if lines else '（沒有輸出，請直接執行 pytest 查看）'}")
        if r.returncode: print(r.stdout, r.stderr); sys.exit(1)
    else:
        ok, bad, skip = run_plain(d)
        print(f"  {d}: 通過 {ok}、失敗 {bad}、略過 {skip}")
        if bad: sys.exit(1)

sys.path[:0] = [os.path.join(ROOT, p) for p in ("research/v1", "research/sf", "core", "dashboard")]
import v1core_bt as VB, v1acct as A, strategy as St
print("== 2. v1（共用核心，代理行情）")
r = A.run(VB.bars("2025-03-01", "2026-12-31"), cap=200_000, kind="PROXY_TX", why_text=St.WHY_TEXT)
month_end = {}
for d, eq, n, c in r["equity"]: month_end[d[:7]] = [d, eq, n, c]
for m, v in month_end.items(): print(f"  {v[0]} 權益 {v[1]:>9,} 持有 {v[2]} 口 收盤 {v[3]:,}")
print(f"  成交 {len(r['trades'])} 筆；期末 {r['now']['equity']:,}（{r['now']['ret']*100:+.1f}%）")

import sfeng as E, space as SP, ideas as ID
print("== 3. 個股期 2根漲停＋營收（16 檔小股票池）")
S = E.prep(E.load(os.path.join(TD, "universe.csv")), 150); SP.init(S)
W = SP.build(dict(fam="event", sig="limitup_2", rk="mom120", ex="tr15", stop=0, tp=0, n=2, mkt="none", topk=150, wt="eq", frev=0.0))
lots = E.run_lots(S, W, cap=200_000, d0="2025-01-02", mini=set(), log_trades=True)
new_in = int(((W[1:] > 0) & (W[:-1] <= 0)).sum() + (W[0] > 0).sum())      # 目標持倉從 0 變成 >0 的次數（GPT 第四輪算的 10 次）
print(f"  目標持倉「檔日」{int((W > 0).sum())}（不是交易筆數）；目標進場事件 {new_in} 次；"
      f"20 萬整數口實際完成交易 {len(lots['trades'])} 筆、未平倉 {len(lots['open_trades'])} 筆；期末 {lots['eq'][-1]:,.0f}；買到 {lots['fill']*100:.0f}%")

out = {"v1": {"kind": r["kind"], "month_end": month_end, "trades": r["trades"], "now": r["now"]},
       "sf": {"entries": int((W > 0).sum()), "target_entry_events": new_in, "trades_closed": len(lots["trades"]), "trades_open": len(lots["open_trades"]), "end": round(float(lots["eq"][-1]), 2), "fill": round(float(lots["fill"]), 4)}}
json.dump(out, open(os.path.join(TD, "e2e_result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
print("== 4. 已寫入 testdata/e2e_result.json")
