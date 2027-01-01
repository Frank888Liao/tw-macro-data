// 候選策略的每日訊號：用回測實驗室的引擎（lab.js，和實驗室頁面同一份程式）算每組候選「明天的部位」與紙上追蹤績效。
// 用法：node cands.js out
//   讀 out/lab.html（build_lab.py 產生，內含加權指數、P/C、個股資料）、lab.js、out/lab_db.json（排程從實驗室資料庫讀出的候選與「正式」設定）
//   寫 out/cands.json，給看板「⭐ 策略」分頁的「明天該做什麼」用。
// 口數規則和 v1 正式版相同：隔天開盤成交、四捨五入、不超過原始保證金上限（實驗室頁面的回測是無條件捨去）。
const fs = require('fs'), vm = require('vm'), path = require('path');
const out = process.argv[2] || 'out', here = __dirname;
const TX_PAPER = '2027-01-01', ROT_PAPER = '2027-01-01';   // 和 v1 紙上交易、B10 紙上追蹤同一天起算（2027-01-01 使用者決定；原 2026-11-09、2026-12-01）

const html = fs.readFileSync(path.join(out, 'lab.html'), 'utf8');
const m = html.match(/<script id="labdata" type="application\/json">([\s\S]*?)<\/script>/);
if (!m) throw new Error('lab.html 裡找不到 labdata');
const fake = { textContent: '', innerHTML: '', style: {}, querySelectorAll: () => [], querySelector: () => null, addEventListener() {}, classList: { toggle() {} } };
const ctx = { document: { getElementById: id => id === 'labdata' ? { ...fake, textContent: m[1].replace(/<\\\//g, '</') } : { ...fake }, querySelectorAll: () => [] }, console, Math, JSON, Date };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(here, 'lab.js'), 'utf8') + '\nthis.API={TXDEF,ROTDEF,dflt,sigTX,runTX,btROT,TX,LAB,SP,SD,sma,rsi,macd,ind};', ctx);
// 口數改成和 v1 正式版相同的「四捨五入」（實驗室引擎是無條件捨去：20 萬帳戶在 4 萬點時 2 倍只有 0.96 口，捨去後永遠買不到）
const RT = String(ctx.API.runTX), TRUNC = 'Math.trunc(Math.abs(L)*E/(o*PV))';
if (!RT.includes(TRUNC)) throw new Error('lab.js 的 runTX 口數公式改了，cands.js 要跟著改');
ctx.API.runTX = vm.runInContext('(' + RT.replace(TRUNC, 'Math.round(Math.abs(L)*E/(o*PV))') + ')', ctx);
const A = ctx.API, TX = A.TX, N = TX.d.length, LAST = TX.d[N - 1];
// 紙上起點：TX_PAPER 之後第一個交易日；還沒到（資料最後一天 < TX_PAPER）就是 N＝尚未開始，不能退回資料第一天
const TX_A = (() => { const k = TX.d.findIndex(d => d >= TX_PAPER); return k < 0 ? N : Math.max(1, k); })();

// ---- 實驗室資料庫（排程用 db_list 讀出：cands、official）----
let dbj = { cands: [], official: {} };
const pdb = path.join(out, 'lab_db.json');
if (fs.existsSync(pdb)) dbj = JSON.parse(fs.readFileSync(pdb, 'utf8'));
const cands = (dbj.cands || []).map(x => x.data ? { id: x.id, ...x.data } : x).filter(x => x && x.params && (x.kind === 'tx' || x.kind === 'rot'));
const official = dbj.official || {};
const offId = k => { const o = official[k]; return o && (o.data || o).cand_id || null; };

// ---- 台指期 ----
function txOne(c) {
  const p = { ...A.dflt(A.TXDEF), ...c.params, y0: 2004, y1: 9999 };
  const s = A.sigTX(p, TX);
  const a = TX_A;
  const r = a < N ? A.runTX(p, TX, s.lev, a, N, true) : { eq: [], log: [], locked: 0 };
  let lots = 0;
  for (const x of r.log) lots = x[2];
  const eq = r.eq.length ? r.eq[r.eq.length - 1] : p.cap, E = eq - r.locked;
  const L = s.lev[N - 1], px = TX.c[N - 1], PV = A.SP.pv, im = px * PV * p.imr / 100;
  let want = Math.round(Math.abs(L) * Math.max(E, 0) / (px * PV)) * (L >= 0 ? 1 : -1);
  const cn = Math.floor(Math.max(E, 0) / im); want = Math.max(-cn, Math.min(cn, want));
  const lastTr = r.log.length ? r.log[r.log.length - 1] : null;
  const recent = [];
  for (let i = Math.max(0, N - 10); i < N; i++) recent.push([TX.d[i], s.lev[i], s.why[i]]);
  return {
    id: c.id, name: c.name, kind: 'tx', lights: c.lights || [], cagr: c.cagr ?? null, mdd: c.mdd ?? null, params: c.params,
    lev: L, prev_lev: s.lev[N - 2], why: s.why[N - 1], lots_now: lots, lots_next: want,
    paper: { start: a < N ? TX.d[a] : TX_PAPER, started: a < N, equity: Math.round(eq), ret: eq / p.cap - 1, locked: Math.round(r.locked), trades: r.log.length,
             last_trade: lastTr ? { date: lastTr[0], from: lastTr[1], to: lastTr[2], px: Math.round(lastTr[3]), note: lastTr[4] || '' } : null },
    recent
  };
}

// ---- 個股輪動 ----
function rankROT(p, d) {   // 和 btROT 換股時的排名規則相同（第 d 天收盤）
  const LAB = A.LAB, U = p.pool === 'core' ? LAB.core : Object.keys(LAB.stk), LQ = +p.liq || 0, LB = Math.max(5, Math.round(p.lb)), sc = [];
  for (const c of U) {
    const S = LAB.stk[c], i = S.d.indexOf(d);
    if (i < LB || !S.c[i - LB]) continue;
    if (LQ > 0 && !(S.t20[i] >= LQ)) continue;
    if (p.sma > 0) { const mm = A.ind(c, 'sma' + Math.round(p.sma), x => A.sma(x, Math.round(p.sma)))[i]; if (mm == null || !(S.c[i] > mm)) continue; }
    if (p.rsimax < 100) { const rr = A.ind(c, 'rsi14', x => A.rsi(x, 14))[i]; if (rr == null || rr >= p.rsimax) continue; }
    if (p.macd) { const M = A.ind(c, 'macd', x => A.macd(x, 12, 26, 9)); if (M.dif[i] == null || M.sig[i] == null || !(M.dif[i] > M.sig[i])) continue; }
    sc.push([S.c[i] / S.c[i - LB] - 1, c]);
  }
  return sc.sort((a, b) => b[0] - a[0]);
}
function rotOne(c) {
  const p = { ...A.dflt(A.ROTDEF), ...c.params };
  const days = A.SD.filter(d => d >= ROT_PAPER);
  const nm = x => A.LAB.names[x] || '';
  let paper = null, hold = [];
  if (days.length >= 2) {
    const r = A.btROT(p, 2015, 9999, true, days);
    hold = r.log.length ? r.log[r.log.length - 1][1] : [];
    paper = { start: days[0], ret: r.eq[r.eq.length - 1] / p.cap - 1, bh: r.bh[r.bh.length - 1] / p.cap - 1 };
  }
  const mkt = A.TX.c[N - 1] > (A.sma(A.TX.c, 60)[N - 1] || 0);
  const top = p.mf && !mkt ? [] : rankROT(p, LAST).slice(0, Math.max(1, Math.round(p.n)));
  return {
    id: c.id, name: c.name, kind: 'rot', lights: c.lights || [], cagr: c.cagr ?? null, mdd: c.mdd ?? null, params: c.params,
    hold: hold.map(x => ({ code: x, name: nm(x) })), preview: top.map(([r, x]) => ({ code: x, name: nm(x), r: Math.round(r * 1000) / 10 })),
    freq: p.freq, lev: p.lev, paper
  };
}

// ---- 不限金額（只看條件）：同一套訊號、資金放大到 10 億，口數取整的誤差可忽略，等於「理論上的倍數」----
function idealTx(c) {
  const p = { ...A.dflt(A.TXDEF), ...c.params, y0: 2004, y1: 9999, cap: 1e9 };
  const s = A.sigTX(p, TX);
  const a = TX_A;
  const r = a < N ? A.runTX(p, TX, s.lev, a, N, false) : { eq: [], log: [], locked: 0 };
  const eq = r.eq.length ? r.eq[r.eq.length - 1] : p.cap, px = TX.c[N - 1], L = s.lev[N - 1], ma = s.mA[N - 1];
  const o = { id: c.id, name: c.name, lev: L, prev_lev: s.lev[N - 2], why: s.why[N - 1], ret: eq / p.cap - 1, start: a < N ? TX.d[a] : TX_PAPER,
    close: px, ma_days: Math.round(p.ma), ma: ma, per100: Math.round(Math.abs(L) * 1e6 / (px * A.SP.pv)) * Math.sign(L) };
  if (p.mmode === 'ma' && ma) o.entry_px = Math.round(ma * (1 + (p.bin || 0) / 100));       // 收盤站上這個價位（均線＋進場緩衝）→ 主策略做多
  const ex = [];     // 除了站上均線，還要同時符合的條件
  if (p.fx) ex.push(`${Math.round(p.xs)} 日線 > ${Math.round(p.xl)} 日線`);
  if (+p.fm) ex.push({ 1: 'MACD 柱狀體為正', 2: 'MACD DIF > 0', 3: 'MACD 柱狀體為正且 DIF > 0' }[p.fm]);
  if (p.fr) ex.push(`RSI(${Math.round(p.rn)}) 介於 ${p.rlo2}～${p.rhi}`);
  if (+p.ft) ex.push({ 1: '收盤在上升支撐線之上', 2: '收盤突破壓力線', 3: '支撐線之上或突破壓力線' }[p.ft]);
  if (p.fg) ex.push(`${Math.round(p.gn)} 日迴歸斜率年化 > ${p.gmin}%`);
  if (p.mmode === 'ma' && (p.conf || 1) > 1) ex.push(`連續 ${Math.round(p.conf)} 天站上`);
  o.extra = ex; o.short = !!p.short; o.lev_set = p.lev; o.bout = p.bout || 0;
  if (p.dip && L === 0 && p.dtype !== 'rsi') { o.dip_px = Math.round(px * (1 - p.dd / 100)); o.dip_pct = p.dd; }   // 明天收盤跌到這裡 → 搶反彈
  return o;
}

const V1 = { id: 'v1', name: 'v1（正式版預設）', kind: 'tx', params: {}, lights: ['g', 'g', 'g'] };
const res = {
  generated: new Date().toISOString(), date: LAST, close: TX.c[N - 1],
  official: { tx: offId('tx'), rot: offId('rot'), tx_set_at: (official.tx && (official.tx.data || official.tx).set_at) || null, rot_set_at: (official.rot && (official.rot.data || official.rot).set_at) || null },
  tx: [txOne(V1)].concat(cands.filter(c => c.kind === 'tx').map(txOne)),
  rot: cands.filter(c => c.kind === 'rot').map(rotOne),
  rules: { tx_paper: TX_PAPER, rot_paper: ROT_PAPER, lots: '隔天開盤成交、四捨五入、受原始保證金限制（和 v1 正式版相同）' }
};
{ const oc = res.official.tx && cands.find(c => c.id === res.official.tx && c.kind === 'tx');
  try { res.ideal_tx = idealTx(oc || V1); } catch (e) { console.log('! ideal_tx 失敗：', e.message); res.ideal_tx = null; }
  // 所有台指期策略（v1＋研究室候選）各自的進場條件
  res.ideal_tx_all = [V1].concat(cands.filter(c => c.kind === 'tx')).map(c => { try { return { ...idealTx(c), lights: c.lights || [] }; } catch (e) { return null; } }).filter(Boolean); }
// 正式的候選被刪掉：退回預設
if (res.official.tx && !res.tx.some(x => x.id === res.official.tx)) { res.official.tx_missing = true; res.official.tx = null; }
if (res.official.rot && !res.rot.some(x => x.id === res.official.rot)) { res.official.rot_missing = true; res.official.rot = null; }
fs.writeFileSync(path.join(out, 'cands.json'), JSON.stringify(res));
console.log('cands', LAST, '台指', res.tx.length, '組｜個股', res.rot.length, '組｜正式', JSON.stringify(res.official),
  '|', res.tx.map(x => `${x.name}:${x.lev}倍→${x.lots_next}口`).join('；'));
