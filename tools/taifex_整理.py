#!/usr/bin/env python3
"""
整理從「期交所資料下載面板」手動下載的 CSV（不連任何網站）

用法：把下載的 CSV 和這個檔案放在同一個資料夾 → 在資料夾網址列輸入 cmd → py taifex_整理.py
會自動分辨：
  P/C 比檔案（有「買賣權未平倉量比率%」欄位）→ 合併成 pcr.csv
  期貨每日行情檔案（有「契約」「到期月份(週別)」欄位）→ 只留個股期／ETF 期貨、一般時段、每個標的最近 2 個到期月份
                                                      → sf/YYYYMM.csv.gz
  其他檔案（例如被驗證頁擋下的 HTML）→ 列在 problems.txt
完成後產生 taifex_manual.zip → 上傳給 Claude
"""
import csv, glob, gzip, io, os, sys, zipfile
from collections import defaultdict

INDEX_FUT = {"TX", "MTX", "TMF", "MXF", "TXF"}


def _pause():
    if os.name == "nt":
        try: input("\n按 Enter 關閉視窗…")
        except EOFError: pass


def read_text(p):
    b = open(p, "rb").read()
    for enc in ("utf-8-sig", "cp950", "big5"):
        try: return b.decode(enc)
        except UnicodeDecodeError: pass
    return b.decode("cp950", errors="replace")


def main():
    files = [f for f in glob.glob("*.csv") + glob.glob("*.CSV") if f not in ("pcr.csv",)]
    if not files:
        print("這個資料夾裡沒有 CSV。請把期交所下載的檔案搬進來再執行。"); return
    pcr_h, pcr = None, {}
    sf = defaultdict(dict)          # 年月 → {(日期, 契約, 月份): row}
    sf_h = None; problems = []
    for p in sorted(set(files)):
        t = read_text(p)
        if t.lstrip().lower().startswith(("<!doctype", "<html")) or "Just a moment" in t:
            problems.append(f"{p}：是驗證網頁不是資料（請回期交所網頁過驗證後重新下載這個月）"); continue
        rows = list(csv.reader(io.StringIO(t)))
        if not rows: problems.append(f"{p}：空檔"); continue
        h = [c.strip() for c in rows[0]]
        if any("未平倉量比率" in c for c in h):
            pcr_h = pcr_h or h
            for r in rows[1:]:
                if r and r[0].strip(): pcr[r[0].strip()] = [c.strip() for c in r]
            print(f"P/C      {p}：{len(rows) - 1} 列")
        elif "契約" in h and "到期月份(週別)" in h:
            sf_h = sf_h or h
            i_d, i_c, i_m = h.index("交易日期"), h.index("契約"), h.index("到期月份(週別)")
            i_s = h.index("交易時段") if "交易時段" in h else None
            n = 0; names = set()
            for r in rows[1:]:
                if len(r) <= i_m: continue
                c, m = r[i_c].strip(), r[i_m].strip()
                names.add(c)
                if c in INDEX_FUT or "/" in m or not m.isdigit(): continue
                if i_s is not None and r[i_s].strip() not in ("一般", ""): continue
                d = r[i_d].strip(); ym = d.replace("/", "")[:6]
                sf[ym][(d, c, m)] = [x.strip() for x in r]; n += 1
            print(f"期貨行情 {p}：{len(rows) - 1} 列，個股期 {n} 列，契約 {len(names)} 種")
            if names and names <= INDEX_FUT:
                problems.append(f"{p}：只有台指期（{sorted(names)}），沒有個股期 → 下載面板換另一個「所有契約」代號再試")
        else:
            problems.append(f"{p}：看不出是哪種資料，欄位 {h[:6]}")
    os.makedirs("taifex_manual/sf", exist_ok=True)
    if pcr:
        with open("taifex_manual/pcr.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f); w.writerow(pcr_h)
            for k in sorted(pcr, key=lambda s: tuple(int(x) for x in s.replace("-", "/").split("/"))): w.writerow(pcr[k])
        print(f"\npcr.csv：{len(pcr)} 天（{min(pcr)}～{max(pcr)}）")
    for ym, d in sorted(sf.items()):
        by = defaultdict(list)
        for (day, c, m), r in d.items(): by[(day, c)].append(r)
        keep = []
        for k in sorted(by): keep += sorted(by[k], key=lambda r: r[sf_h.index("到期月份(週別)")])[:2]
        with gzip.open(f"taifex_manual/sf/{ym}.csv.gz", "wt", encoding="utf-8", newline="") as f:
            w = csv.writer(f); w.writerow(sf_h); w.writerows(keep)
    if sf: print(f"個股期：{len(sf)} 個月（{min(sf)}～{max(sf)}）")
    if problems:
        open("taifex_manual/problems.txt", "w", encoding="utf-8").write("\n".join(problems))
        print("\n⚠️ 有問題的檔案：\n  " + "\n  ".join(problems))
    with zipfile.ZipFile("taifex_manual.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, fs in os.walk("taifex_manual"):
            for fn in fs:
                p = os.path.join(root, fn); z.write(p, os.path.relpath(p, "taifex_manual"))
    print(f"\n完成！請把 {os.path.abspath('taifex_manual.zip')} 上傳給 Claude。")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    try: main()
    except Exception:
        import traceback; traceback.print_exc(); print("\n發生錯誤，請把上面的訊息複製給 Claude。")
    _pause()
