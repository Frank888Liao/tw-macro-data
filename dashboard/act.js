
// ---- ⭐ 策略：明天該做什麼（台指期帳戶＋個股期帳戶）----
// 台指期：研究室「設為正式」的候選（cands.json 的 official.tx）；沒有設定就用 v1（v1.json，真實期貨價紙上交易）。
// 個股期：official.rot 的候選；沒有設定就用 B10（rot.json）。其他候選並排列出紙上追蹤結果（cands.json，研究室引擎、加權指數代理）。
(function(){
  const g=id=>document.getElementById(id);if(!g('actcard'))return;
  const J=id=>{try{return JSON.parse((g(id)||{}).textContent||'null');}catch(e){return null;}};
  const V=J('v1data'),ROT=J('rotdata'),C=J('candsdata'),STK=J('stkdata');
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
  const pc=(v,d=1)=>v==null||!isFinite(v)?'—':(v>0?'+':'')+(v*100).toFixed(d)+'%';
  const cls=v=>v>0?'up':v<0?'dn':'';
  const M=v=>v==null?'—':v>=1e4?(v/1e4).toFixed(1)+' 萬':Math.round(v).toLocaleString()+' 元';
  const dot={g:'🟢',y:'🟡',r:'🔴'};const lights=a=>(a||[]).map(x=>dot[x]||'⚪').join('');
  const big=(t,c)=>`<div style="font-size:22px;font-weight:700;margin:4px 0" class="${c||''}">${t}</div>`;
  const row=(k,v)=>`<div style="display:flex;gap:8px;font-size:13px;margin:3px 0"><span class="muted" style="min-width:64px;font-size:13px">${k}</span><span>${v}</span></div>`;
  // 口數變化 → 白話動作
  const act=(now,nxt,unit)=>{now=now||0;nxt=nxt||0;const side=n=>n>0?'做多':'放空';
    if(now===nxt)return nxt?[`續抱 ${side(nxt)} ${Math.abs(nxt)} ${unit}`,'']:['空手（不下單）',''];
    if(now===0)return [`開盤${nxt>0?'買進':'賣出（放空）'} ${Math.abs(nxt)} ${unit}`,nxt>0?'up':'dn'];
    if(nxt===0)return [`開盤平倉 ${Math.abs(now)} ${unit}（全部出場）`,''];
    if(Math.sign(now)!==Math.sign(nxt))return [`開盤反手：${side(now)} ${Math.abs(now)} → ${side(nxt)} ${Math.abs(nxt)} ${unit}`,nxt>0?'up':'dn'];
    return [`開盤${Math.abs(nxt)>Math.abs(now)?'加碼':'減碼'}到 ${Math.abs(nxt)} ${unit}（${nxt>now?'+':''}${nxt-now}）`,nxt>now?'up':''];};
  const day=C&&C.date||(V&&V.date)||'';g('actdate').textContent=day?`依 ${day} 收盤，${'下一個交易日'}開盤執行`:'';

  // ---------- 台指期帳戶 ----------
  const offTx=C&&C.official&&C.official.tx,cand=offTx&&(C.tx||[]).find(x=>x.id===offTx);
  let h='<div class="muted">📈 台指期帳戶（微台，20 萬起）</div>';
  if(cand){
    const [t,c]=act(cand.lots_now,cand.lots_next,'口微台');h+=big(t,c);
    h+=row('依據',`<b>${esc(cand.name)}</b> ${lights(cand.lights)}（研究室候選，你設為正式${C.official.tx_set_at?'：'+new Date(C.official.tx_set_at).toLocaleDateString('zh-TW'):''}）`);
    h+=row('原因',`${esc(cand.why)}；目標 ${cand.lev>0?'做多 '+(+cand.lev.toFixed(2))+' 倍':cand.lev<0?'放空 '+(+(-cand.lev).toFixed(2))+' 倍':'空手'}`);
    const P=cand.paper;h+=row('紙上帳戶',`${M(P.equity)}（<span class="${cls(P.ret)}">${pc(P.ret)}</span>，${P.start} 起）持有 ${cand.lots_now} 口`);
    if(V){const v=V.lev>0?`做多 ${V.lots_20w} 口`:'空手';h+=row('對照 v1',`${v}（${esc(V.why_text||'')}）`);}
    h+=`<p class="muted" style="margin:6px 0 0">候選策略的紙上帳戶用研究室引擎、以加權指數代替期貨價計算；口數規則和 v1 相同（四捨五入、受保證金限制）。</p>`;
  }else if(V){
    const P=V.paper||{},now=P.now||{},nowL=P.status==='running'?(now.lots||0):0,nxt=V.lev>0?(V.lots_20w||0):0;
    const [t,c]=act(nowL,nxt,'口微台');h+=big(t,c);
    h+=row('依據','<b>v1 正式版</b> 🟢🟢🟢（季線上 3 倍、P/C 偏高 4 倍、季線下單日跌 ≥4% 搶反彈 2 倍）');
    h+=row('原因',esc(V.why_text||''));
    h+=row('紙上帳戶',P.status==='running'?`${M(now.equity)}（<span class="${cls(now.ret)}">${pc(now.ret)}</span>，${esc(P.start)} 起）持有 ${now.lots||0} 口`+(now.dd_alert?' <b class="dn">⚠️ 回撤達 50% 警示</b>':''):`${esc(P.start||'')} 開盤開始`);
    if(C&&C.official&&C.official.tx_missing)h+=`<p class="muted" style="margin:6px 0 0">⚠️ 你設為正式的候選已被刪除，暫時改回 v1。</p>`;
  }else h+='<p class="muted">v1 資料尚未產生。</p>';
  g('act-tx').innerHTML=h;

  // ---------- 個股期帳戶 ----------
  const offRot=C&&C.official&&C.official.rot,rc=offRot&&(C.rot||[]).find(x=>x.id===offRot);
  let r='<div class="muted">🔄 個股期帳戶（20 萬起，每月換股）</div>';
  const nm=c=>{const n=(ROT&&ROT.names&&ROT.names[c])||'';return `${esc(c)} ${esc(n)}`;};
  if(rc){
    const hold=rc.hold||[];r+=big(hold.length?'續抱 '+hold.map(x=>esc(x.name||x.code)).join('、'):'空手（不下單）');
    r+=row('依據',`<b>${esc(rc.name)}</b> ${lights(rc.lights)}（研究室候選，你設為正式）`);
    r+=row('下次換股',`${{W:'每週',M:'每月',Q:'每季'}[rc.freq]||''}；依目前排名會換成：${rc.preview.length?rc.preview.map(x=>`${esc(x.name||x.code)}（${x.r>0?'+':''}${x.r}%）`).join('、'):'空手'}`);
    if(rc.paper)r+=row('紙上',`<span class="${cls(rc.paper.ret)}">${pc(rc.paper.ret)}</span>（${rc.paper.start} 起；股票池等權 ${pc(rc.paper.bh)}）`);
    r+=`<p class="muted" style="margin:6px 0 0">研究室候選用等權重、可買零股的理想狀況計算，實際個股期口數請另外換算。</p>`;
  }else if(ROT&&ROT.mode==='B10'){
    const cur=ROT.current||{},lots=cur.lots||{},codes=Object.keys(lots);
    if(ROT.rank_today&&ROT.new_lots){const nl=ROT.new_lots,ks=Object.keys(nl);r+=big(ks.length?'明天開盤換股：'+ks.map(c=>`${esc((ROT.names||{})[c]||c)} ${nl[c]} 口`).join('、'):'明天開盤全部出場、放現金',ks.length?'up':'');}
    else r+=big(codes.length?'續抱 '+codes.map(c=>`${esc((ROT.names||{})[c]||c)} ${lots[c]} 口`).join('、'):'空手（放現金）');
    r+=row('依據','<b>B10 強勢輪動</b>（120 日漲幅前 10 名內，挑 20 萬買得起的 3 檔）');
    r+=row('下次換股',`${esc(ROT.next_rank_day||'')} 收盤排名、隔天開盤換股`);
    const P=ROT.paper||{};if(P.eq)r+=row('紙上帳戶',`${M(P.eq)}（<span class="${cls(P.eq/(P.cap||2e5)-1)}">${pc(P.eq/(P.cap||2e5)-1)}</span>，${esc(ROT.paper_start||'')} 起）`);
    if((ROT.variants||[]).length)r+=row('並排追蹤',ROT.variants.map(v=>`${esc(v.name)}：`+(v.started?`${M(v.eq)}（<span class="${cls(v.eq/2e5-1)}">${pc(v.eq/2e5-1)}</span>）`:`${esc(v.start)} 換股起`)).join('；')+'（見下方比較表）');
    if(!codes.length&&!(ROT.rank_today&&ROT.new_lots&&Object.keys(ROT.new_lots).length)){
      // 為什麼空手：前 10 名一口名目都超過 權益 ÷ 3
      const lim=(ROT.b10_equity||2e5)/3,S={};((STK&&STK.stocks)||[]).forEach(s=>S[s.code]=s);
      const top=(ROT.live||[]).slice(0,10).map(x=>{const s=S[x.code];return s?`${esc(x.name)} ${M(s.notional)}${s.mini?'（小型）':''}`:esc(x.name);});
      r+=`<p class="note" style="margin:8px 0 0">為什麼放現金：本月排名前 10 名，每檔<b>一口</b>的金額都超過帳戶的三分之一（${M(lim)}），20 萬買不起，所以這個月不持股。前 10 名一口金額：${top.join('、')}。</p>`;}
  }else r+='<p class="muted">輪動資料尚未產生。</p>';
  g('act-rot').innerHTML=r;

  // ---------- 不限金額（只看條件）----------
  {const I=C&&C.ideal_tx,box=g('act-tx2');
    if(box){let t='<div class="muted">📈 台指期｜不限金額</div>';
      if(I){const L=I.lev,pL=I.prev_lev;
        t+=big(L>0?(pL>0?`條件成立中：做多 ${+L.toFixed(2)} 倍`:`✅ 進場條件出現：明天開盤做多 ${+L.toFixed(2)} 倍`):L<0?`條件成立中：放空 ${+(-L).toFixed(2)} 倍`:(pL!==0?'條件消失：明天開盤出場':'條件未成立（空手）'),L>0&&!(pL>0)?'up':'');
        t+=row('依據',`<b>${esc(I.name)}</b>（目前的正式台指期策略）；${esc(I.why)}`);
        if(L)t+=row('部位',`每 100 萬資金約 ${Math.abs(I.per100)} 口微台（名目 ${+Math.abs(L).toFixed(2)} 倍）`);
        if(I.entry_px&&L<=0){const d=I.entry_px/I.close-1;t+=row('主策略',`收盤站上 <b>${I.entry_px.toLocaleString()}</b>（${I.ma_days} 日線${d>0?`，還差 +${(d*100).toFixed(1)}%`:''}）→ 做多`);}
        if(I.dip_px)t+=row('搶反彈',`明天收盤跌到 <b>${I.dip_px.toLocaleString()}</b> 以下（單日 −${I.dip_pct}%）→ 隔天開盤搶反彈`);
        if((I.extra||[]).length&&L<=0)t+=row('另外要',I.extra.map(esc).join('、'));
        t+=row('理論紙上',`<span class="${cls(I.ret)}">${pc(I.ret)}</span>（${esc(I.start)} 起，不受口數取整影響）`);
      }else t+='<p class="muted">資料尚未產生。</p>';
      box.innerHTML=t;}}
  {const I=ROT&&ROT.ideal,box=g('act-rot2');
    if(box){let t='<div class="muted">🔄 個股期｜不限金額（每月第一個交易日收盤，成交值夠大的標的裡 120 日漲幅前 3 名，等權）</div>';
      if(I){const nm2=x=>`${esc(x.name||x.code)}${x.r120!=null?`（${x.r120>0?'+':''}${(x.r120*100).toFixed(0)}%）`:''}`;
        if(I.new_picks)t+=big('✅ 換股日：明天開盤換成 '+I.new_picks.map(x=>esc(x.name||x.code)).join('、'),'up');
        else t+=big('持有 '+I.picks.map(x=>esc(x.name||x.code)).join('、'));
        const D=I.detail||[];
        if(D.length){
          const px=v=>v==null?'—':(+v).toLocaleString(undefined,{maximumFractionDigits:2});
          const kv=(k,v)=>`<div style="display:flex;gap:6px;font-size:12.5px;margin:2px 0"><span class="muted" style="min-width:56px">${k}</span><span>${v}</span></div>`;
          t+=D.map(x=>`<div style="border:1px solid var(--bd);border-radius:10px;padding:8px 10px;margin:6px 0">`+
            `<div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px"><span><b style="font-size:14.5px">${esc(x.name)}</b> <span class="muted">${esc(x.code)}${x.ind?'｜'+esc(x.ind):''}${x.mini?'｜小型合約 100 股':'｜一般合約 2,000 股'}</span></span><b class="${cls(x.ret)}">${pc(x.ret)}</b></div>`+
            kv('進場條件',`${esc(x.rank_day)} 收盤排名第 ${x.rank}：120 日漲幅 <span class="${cls(x.r120)}">${pc(x.r120,0)}</span>；60 日均成交值 ${x.tv60} 億（門檻 ${I.liq_min} 億 ✓）`)+
            kv('進場',`${esc(x.entry_day||'')} 開盤 ${px(x.entry_px)} → 現價 ${px(x.close)}`)+
            kv('金額',`一口名目 ${M(x.notional)}、保證金約 ${x.margin?M(x.margin)+`（${x.im_pct}%）`:'—'}；每 100 萬（每檔 33.3 萬）約 ${x.per100!=null?x.per100.toFixed(1):'—'} 口`)+
            `</div>`).join('');
          const tot=D.reduce((a,x)=>a+x.notional,0),mg=D.reduce((a,x)=>a+(x.margin||0),0),mx=Math.max(...D.map(x=>x.notional));
          t+=row('金額',`三檔各 1 口：名目 ${M(tot)}、保證金約 ${M(mg)}；要三檔「等權」各至少 1 口，資金至少約 ${M(mx*3)}（以最貴的 ${esc(D.find(x=>x.notional===mx).name)} 為準）`);
          t+=row('出場條件',`下次換股日（${esc(ROT.next_rank_day||'')}）收盤跌出前 ${D.length} 名就隔天開盤賣出；仍在前 ${D.length} 名就續抱。期間不設停損。`);
          t+=row('本月',`<span class="${cls(I.ret_month)}">${pc(I.ret_month)}</span>（三檔等權，含換股成本）`);
        }else t+=row('本月',`${esc(I.month)}：${I.picks.map(nm2).join('、')}；本月 <span class="${cls(I.ret_month)}">${pc(I.ret_month)}</span>`);
        const AL=I.all||[];
        if(AL.length){
          const top10={};AL.slice(0,10).forEach(x=>{const k=x.ind||'未分類';top10[k]=(top10[k]||0)+1;});
          t+=row('前 10 名產業',Object.entries(top10).sort((a,b)=>b[1]-a[1]).map(([k,v])=>`${esc(k)} ${v}`).join('、'));
          t+=`<details style="margin:4px 0"><summary style="cursor:pointer;font-size:13px">所有符合條件的個股（${AL.length} 檔／股票池 ${I.pool||''} 檔，依 ${esc(AL[0].rank_day)} 收盤 120 日漲幅排序）</summary>`+
            `<div class="tw" style="max-height:420px;overflow:auto"><table style="font-size:12.5px"><tr><th>#</th><th style="text-align:left">個股</th><th style="text-align:left">產業</th><th>120 日</th><th>成交值</th><th>一口名目</th><th>保證金</th><th>每 100 萬</th></tr>`+
            AL.map(x=>`<tr${x.rank<=D.length?' style="font-weight:600"':''}><td>${x.rank}</td><td style="text-align:left">${esc(x.name)} <span class="muted">${esc(x.code)}${x.mini?' 小型':''}</span></td><td style="text-align:left">${esc(x.ind||'')}</td><td class="${cls(x.r120)}">${pc(x.r120,0)}</td><td>${x.tv60} 億</td><td>${M(x.notional)}</td><td>${x.margin?M(x.margin):'—'}</td><td>${x.per100!=null?x.per100.toFixed(1):'—'}</td></tr>`).join('')+
            `</table></div><p class="muted" style="margin:4px 0 0">條件：股票池 ${I.pool||''} 檔個股期標的（非金融）中，60 日均成交值 ≥ ${I.liq_min} 億、有 ${I.lb} 日以上資料。粗體＝前 ${D.length} 名（會持有的）；排名到換股日（${esc(ROT.next_rank_day||'')}）收盤才算數。</p></details>`;
        }
        const PD=AL.length?[]:(I.preview_detail||[]);
        if(PD.length)t+=`<details style="margin:4px 0"><summary style="cursor:pointer;font-size:13px">依今天排名，下次換股會是：${PD.map(x=>esc(x.name)).join('、')}</summary><div class="tw"><table style="font-size:12.5px"><tr><th style="text-align:left">個股</th><th>排名</th><th>120 日</th><th>成交值</th><th>一口名目／保證金</th><th>每 100 萬</th></tr>`+
          PD.map(x=>`<tr><td style="text-align:left">${esc(x.name)} ${esc(x.code)}${x.mini?' <span class="muted">小型</span>':''}</td><td>${x.rank}</td><td class="${cls(x.r120)}">${pc(x.r120,0)}</td><td>${x.tv60} 億</td><td>${M(x.notional)}／${x.margin?M(x.margin):'—'}</td><td>${x.per100!=null?x.per100.toFixed(1)+' 口':'—'}</td></tr>`).join('')+`</table></div><p class="muted" style="margin:4px 0 0">排名到換股日收盤才算數，現在只是預覽。</p></details>`;
        else t+=row('下次換股',`${esc(ROT.next_rank_day||'')} 收盤；依目前排名會是 ${I.preview.map(nm2).join('、')}`);
        if(I.ret_since!=null)t+=row('理論紙上',`<span class="${cls(I.ret_since)}">${pc(I.ret_since)}</span>（${esc(I.since)} 起；股票池等權 ${pc(I.bh_since)}）`);
        t+=`<p class="muted" style="margin:6px 0 0">不管一口多少錢、可買零股的理想狀況；20 萬帳戶實際買得到的在上面。</p>`;
      }else t+='<p class="muted">資料尚未產生。</p>';
      box.innerHTML=t;}}

  // ---------- 候選並排 ----------
  const vars=(ROT&&ROT.variants)||[];
  if(ROT&&ROT.mode==='B10'&&(vars.length||(C&&(C.rot||[]).length))){      // 個股期：B10、改良版（rotation.py，整數口）＋研究室候選（等權理想）
    const o=(C&&C.official)||{},nmc=c=>esc((ROT.names||{})[c]||c),lotsTxt=l=>Object.keys(l||{}).map(c=>`${nmc(c)} ${l[c]} 口`).join('、')||'空手',P=ROT.paper||{};
    const b10r=`<tr${!o.rot?' style="font-weight:600"':''}><td>${!o.rot?'⭐ ':''}B10 強勢輪動</td><td>—</td><td style="text-align:left">${lotsTxt((ROT.current||{}).lots)}</td><td style="text-align:left">${lotsTxt(Object.fromEntries((ROT.b10_preview||[]).map(x=>[x.code,x.lots])))}</td><td class="${cls(P.eq/2e5-1)}">${P.eq?pc(P.eq/2e5-1):'—'}</td></tr>`;
    const vr=vars.map(v=>`<tr><td>${esc(v.name)}<div class="muted" style="font-size:11.5px">回測通過（planning/14），${esc(v.start)} 起紙上</div></td><td>—</td><td style="text-align:left">${v.started?lotsTxt(v.lots):'尚未開始'}</td><td style="text-align:left">${lotsTxt(Object.fromEntries((v.preview||[]).map(x=>[x.code,x.lots])))}</td><td class="${cls(v.eq/2e5-1)}">${v.started?pc(v.eq/2e5-1):'—'}</td></tr>`).join('');
    const cr=((C&&C.rot)||[]).map(x=>`<tr${o.rot===x.id?' style="font-weight:600"':''}><td>${o.rot===x.id?'⭐ ':''}${esc(x.name)}<div class="muted" style="font-size:11.5px">研究室候選（等權、可買零股）</div></td><td>${lights(x.lights)}</td><td style="text-align:left">${(x.hold||[]).map(h=>esc(h.name||h.code)).join('、')||'—'}</td><td style="text-align:left">${(x.preview||[]).map(h=>esc(h.name||h.code)).join('、')||'—'}</td><td class="${cls(x.paper&&x.paper.ret)}">${x.paper?pc(x.paper.ret):'—'}</td></tr>`).join('');
    g('actcmp2').innerHTML='<tr><th>個股期策略</th><th>關卡</th><th style="text-align:left">目前持有</th><th style="text-align:left">依目前排名（20 萬）</th><th>紙上</th></tr>'+b10r+vr+cr;
  }
  if(C&&(C.tx||[]).length){
    const o=C.official||{};
    g('actcmp').innerHTML='<tr><th>台指期策略</th><th>關卡</th><th>明天</th><th>目前持有</th><th>紙上帳戶</th><th>報酬</th><th style="text-align:left">今天收盤的判斷</th></tr>'+C.tx.map(x=>{const off=o.tx?x.id===o.tx:x.id==='v1';const [t]=act(x.lots_now,x.lots_next,'口');
      return `<tr${off?' style="font-weight:600"':''}><td>${off?'⭐ ':''}${esc(x.name)}</td><td>${lights(x.lights)}</td><td>${t}</td><td>${x.lots_now} 口</td><td>${M(x.paper.equity)}</td><td class="${cls(x.paper.ret)}">${pc(x.paper.ret)}</td><td style="text-align:left">${esc(x.why)}</td></tr>`;}).join('');
    // 個股期比較表在上面（含 B10 與改良版）
    g('actnote').textContent=`⭐＝正式策略。台指期候選從 ${C.rules.tx_paper} 起、個股期候選從 ${C.rules.rot_paper} 起，用研究室引擎（加權指數代理）做紙上追蹤；「v1（正式版預設）」這一列是同一引擎的結果，和上面 v1 真實期貨價的紙上帳戶會有小差異。燈號：兩段期間／參數敏感度／壓力測試。`;
  }else if(!vars.length){g('actmore').style.display='none';}
})();
