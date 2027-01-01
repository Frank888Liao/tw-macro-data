#!/usr/bin/env python3
"""把 backtest.json、v1.json、v1_static.json 、market.json、ai.json、rot.json、macro.json、stk.json、nd.json、cands.json 嵌入 template.html（＋template.js、macro_tab.html、macro.js、stk_tab.html、stk.js、nd_card.html、nd.js、act_card.html、act.js），輸出 index.html。用法：python3 build_page.py out"""
import sys, os, json, re
out = sys.argv[1] if len(sys.argv) > 1 else "out"
here = os.path.dirname(os.path.abspath(__file__))
def rd(p):
    t = open(p, encoding="utf-8").read(); json.loads(t); return t.replace("</", "<\\/")
def opt(name):
    p = os.path.join(out, name)
    return rd(p) if os.path.exists(p) else "null"
def must_replace(s, old, new):
    if old not in s:
        raise SystemExit(f"template 找不到插入點：{old[:40]}")
    return s.replace(old, new, 1)
def src(name):
    return open(os.path.join(here, name), encoding="utf-8").read()
tpl = src("template.html")
# 頁面程式放在 template.js（檔案拆開，方便維護）；總經分頁放在 macro_tab.html／macro.js；融資・個股期分頁放在 stk_tab.html／stk.js
js = src("template.js")
# 輪動卡片的舊文字（股票池已改 104 檔＋成交值門檻，規則文字由 rot.json 的 rule 提供）
for a, b in (("<br>股票池：個股期流動性前 30 檔。", "<br>"), ("回測（2015–2026，30 檔）：", "回測："), ("30 檔等權", "等權持有")):
    js = js.replace(a, b)
    tpl = tpl.replace(a, b)
# 融資・個股期分頁的檔案若沒複製到，就不放這個分頁（其他照常建置）
has_stk = all(os.path.exists(os.path.join(here, f)) for f in ("stk_tab.html", "stk.js"))
js = must_replace(js, "const tabs=['today','strategy','trades','research','learn'];",
                  "const tabs=['today','macro'," + ("'stk'," if has_stk else "") + "'strategy','trades','research','learn'];")
js += src("macro.js") + (src("stk.js") if has_stk else "")
tpl = must_replace(tpl, '<a href="#strategy" data-t="strategy">',
                   '<a href="#macro" data-t="macro">🌍 總經</a>' + ('<a href="#stk" data-t="stk">💳 融資・個股期</a>' if has_stk else "") + '<a href="#strategy" data-t="strategy">')
tpl = must_replace(tpl, '<section class="tab" id="tab-strategy">',
                   src("macro_tab.html") + "\n" + (src("stk_tab.html") + "\n" if has_stk else "") + '<section class="tab" id="tab-strategy">')
tpl = must_replace(tpl, '<script id="rotdata" type="application/json">__ROT__</script>',
                   '<script id="rotdata" type="application/json">__ROT__</script>\n<script id="macrodata" type="application/json">__MACRO__</script>\n<script id="stkdata" type="application/json">__STK__</script>')
# 明日開盤預估卡（今天分頁最上面）
has_nd = all(os.path.exists(os.path.join(here, f)) for f in ("nd_card.html", "nd.js"))
if has_nd:
    js += src("nd.js")
    tpl = must_replace(tpl, '<div class="card ai" id="aicard">', src("nd_card.html") + '\n<div class="card ai" id="aicard">')
    tpl = must_replace(tpl, '<script id="rotdata" type="application/json">__ROT__</script>',
                       '<script id="rotdata" type="application/json">__ROT__</script>\n<script id="nddata" type="application/json">__ND__</script>')
# ⭐ 策略分頁最上面「明天該做什麼」（台指期＋個股期兩個帳戶；2026-12-05）：今天分頁的「明天開盤要做的事」「紙上帳戶」移到這裡
has_act = all(os.path.exists(os.path.join(here, f)) for f in ("act_card.html", "act.js"))
if has_act:
    js, k = re.subn(r"  if\(V\)\{\s*const act=V\.lev>0\?.*?hero\.push\(\['紙上帳戶',.*?\]\);\s*\}\n", "  // 明天開盤要做的事、紙上帳戶已移到 ⭐ 策略分頁（act.js）\n", js, count=1, flags=re.S)
    if k != 1:
        raise SystemExit("template.js 找不到今天分頁的「明天開盤要做的事／紙上帳戶」區塊")
    js += src("act.js")
    tpl = must_replace(tpl, '<section class="tab" id="tab-strategy">', '<section class="tab" id="tab-strategy">\n' + src("act_card.html"))
    tpl = must_replace(tpl, '<script id="rotdata" type="application/json">__ROT__</script>',
                       '<script id="rotdata" type="application/json">__ROT__</script>\n<script id="candsdata" type="application/json">__CANDS__</script>')
tpl = tpl.replace("__JS__", js)
v1 = os.path.join(out, "v1.json")
html = (tpl.replace("__DATA__", rd(os.path.join(out, "backtest.json")))
           .replace("__V1__", rd(v1) if os.path.exists(v1) else "null")
           .replace("__V1S__", rd(os.path.join(here, "v1_static.json")))
           .replace("__MKT__", opt("market.json"))
           .replace("__AI__", opt("ai.json"))
           .replace("__ROT__", opt("rot.json"))
           .replace("__MACRO__", opt("macro.json"))
           .replace("__STK__", opt("stk.json"))
           .replace("__ND__", opt("nd.json"))
           .replace("__CANDS__", opt("cands.json")))
open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(html)
print("built", os.path.join(out, "index.html"), len(html), "bytes")
