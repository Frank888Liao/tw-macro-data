const LAB=JSON.parse(document.getElementById('labdata').textContent),SP=LAB.spec,TX=LAB.tx;
// 個股資料解壓（格式見 build_lab.py 的 pack）
(function unpack(){const cal=LAB.cal,N=cal.length,hl0=N-LAB.hl;for(const k in LAB.stk){const z=LAB.stk[k],skip=new Set(z.x),d=[],o=[],h=[],l=[],c=[],t20=[];let p=0,j=0,q=0;
  for(let i=z.s;i<N;i++){if(skip.has(i))continue;p+=z.c[j];const ci=p/100,oi=(p+z.o[j])/100;d.push(cal[i]);c.push(ci);o.push(oi);
    if(i>=hl0){h.push(Math.max(oi,ci)+z.hl[q]/100);l.push(Math.min(oi,ci)-z.hl[q+1]/100);q+=2;}else{h.push(null);l.push(null);}
    t20.push(z.t[Math.floor((i-z.s)/5)]/10);j++;}
  LAB.stk[k]={d,o,h,l,c,t20};}})();
const $=id=>document.getElementById(id);
const pc=(v,d=1)=>v==null||!isFinite(v)?'—':(v*100).toFixed(d)+'%';
const sgn=v=>v>0?'up':v<0?'dn':'';
const P=v=>`<span class="${sgn(v)}">${v>0?'+':''}${pc(v)}</span>`;
const fmtM=v=>v>=1e8?(v/1e8).toFixed(2)+' 億':v>=1e4?(v/1e4).toFixed(v>=1e6?0:1)+' 萬':Math.round(v).toLocaleString()+' 元';
$('sub').textContent=`資料：加權指數 ${TX.d[0]}～${TX.d[TX.d.length-1]}｜個股 ${Object.keys(LAB.stk).length}／${LAB.pool_total} 檔｜頁面更新 ${LAB.generated.replace('T',' ').slice(0,16)} UTC｜每天盤後自動更新資料`;
$('pcrfrom').textContent=LAB.pcr_from;if($('poolinfo'))$('poolinfo').textContent=`共 ${LAB.pool_total} 檔，目前資料庫有 ${Object.keys(LAB.stk).length} 檔`;

// ---------- 參數定義 ----------
const TXDEF=[
 ['sec','主策略'],['mmode','做多條件','ma','sel',[['ma','收盤 > 趨勢均線'],['none','不看趨勢均線（只看下方指標）']]],['ma','趨勢均線（天）',60,'num'],['lev','做多倍數',3,'num'],
 ['bin','　進場緩衝：高於均線幾 %',0,'num'],['bout','　出場緩衝：低於均線幾 %',0,'num'],['conf','　確認天數：連續幾天站上',1,'num'],
 ['sec','移動停利／停損（趨勢做多）'],['trail','移動停利：從高點回落幾 %（0＝不用）',0,'num'],['lstop','停損：從進場價下跌幾 %（0＝不用）',0,'num'],['tp','停利：從進場價上漲幾 % 就出場（0＝不用）',0,'num'],
 ['sec','依波動調整倍數'],['vt','啟用',0,'bool'],['vtg','　目標年化波動（%）',18,'num'],['vn','　計算波動天數',20,'num'],['vmax','　最多放大到幾倍',1.5,'num'],
 ['sec','技術指標（做多要同時符合）'],
 ['fx','均線交叉',0,'bool'],['xs','　短均線（天）',20,'num'],['xl','　長均線（天）',60,'num'],
 ['fm','MACD','0','sel',[['0','關'],['1','DIF > 訊號線（柱狀體為正）'],['2','DIF > 0（零軸之上）'],['3','兩者都要']]],['mf','　快線 EMA',12,'num'],['msl','　慢線 EMA',26,'num'],['mg','　訊號線 EMA',9,'num'],
 ['fr','RSI 範圍',0,'bool'],['rn','　RSI 天數',14,'num'],['rlo2','　RSI 至少',50,'num'],['rhi','　RSI 最多',80,'num'],
 ['ft','自動趨勢線','0','sel',[['0','關'],['1','收盤在上升支撐線之上'],['2','收盤突破壓力線'],['3','兩者任一']]],['tw','　轉折點：前後各幾天',10,'num'],
 ['fg','迴歸斜率',0,'bool'],['gn','　迴歸天數',60,'num'],['gmin','　年化斜率至少（%）',0,'num'],
 ['sec','放空'],['short','啟用放空',0,'bool'],['slev','　放空倍數',2,'num'],
 ['sma_','　收盤 < 趨勢均線',1,'bool'],['sx','　短均線 < 長均線',0,'bool'],
 ['sm','　MACD','0','sel',[['0','不看'],['1','DIF < 訊號線（柱狀體為負）'],['2','DIF < 0（零軸之下）'],['3','兩者都要']]],
 ['stl','　跌破支撐線',0,'bool'],['sg','　迴歸斜率向下',0,'bool'],['sr','　RSI 範圍',0,'bool'],['srlo','　　RSI 至少',20,'num'],['srhi','　　RSI 最多',50,'num'],['sstop','　空單停損：反彈幾 %（0＝不設）',8,'num'],
 ['sec','P/C 加碼'],['boost','啟用',1,'bool'],['bz','加碼門檻（z 分數 >）',1,'num'],['bzx','取消門檻（z 分數 <）',0,'num'],['blev','加碼後倍數',4,'num'],
 ['sec','大跌搶反彈'],['dip','啟用',1,'bool'],['dtype','觸發方式','drop','sel',[['drop','單日大跌'],['rsi','RSI 超賣'],['either','兩者任一'],['both','兩者同時']]],['dd','單日跌幅 ≥（%）',4,'num'],['rlo','RSI 低於（超賣）',25,'num'],['dlev','搶反彈倍數',2,'num'],['dma','站回幾日線出場',20,'num'],['dhold','最長持有（天）',20,'num'],['dstop','再跌幾 % 停損',8,'num'],
 ['sec','獲利保留'],['lock','啟用',1,'bool'],['lmul','交易帳戶翻幾倍時',2,'num'],['lfrac','鎖住獲利的比例（%）',50,'num'],
 ['sec','資金與成本'],['cap','起始資金（元）',200000,'num'],['fee','單邊手續費（元／口）',SP.fee,'num'],['slip','單邊滑價（點）',SP.slip,'num'],['imr','原始保證金占名目（%）',SP.imr*100,'num'],
 ['sec','回測期間'],['y0','起始年',2004,'num'],['y1','結束年',+TX.d[TX.d.length-1].slice(0,4),'num']];
const ROTDEF=[
 ['sec','選股'],['pool','股票池','all','sel',[['all','所有個股期標的'],['core','30 檔熱門股（紙上追蹤 E）']]],['liq','　只選近 20 日平均成交值 ≥（億元）',2,'num'],['lb','排名：過去幾天漲幅',120,'num'],['n','持有幾檔',3,'num'],['freq','換股頻率','M','sel',[['W','每週'],['M','每月'],['Q','每季']]],
 ['sec','選股濾網'],['sma','只選站上幾日均線（0＝不限）',0,'num'],['rsimax','只選 RSI(14) 低於（100＝不限）',100,'num'],['macd','只選 MACD 柱狀體為正',0,'bool'],
 ['sec','部位'],['lev','槓桿（名目 ÷ 權益）',1,'num'],['mf','大盤濾網（加權跌破季線 → 空手）',0,'bool'],
 ['sec','成本與期間'],['cost','來回成本（%）',0.3,'num'],['cap','起始資金（元）',200000,'num'],['y0','起始年',2015,'num'],['y1','結束年',+TX.d[TX.d.length-1].slice(0,4),'num']];
const HINT={
 bin:'收盤要比均線高出這麼多 % 才進場。0＝站上就進。拉開一點可以少被假突破騙。',bout:'收盤要比均線低這麼多 % 才出場。0＝一跌破就出。拉開一點可以少被洗出場。',
 conf:'要連續幾天站上（含緩衝）才進場。1＝當天站上就進。',
 trail:'做多後記住期間最高收盤，跌回這麼多 % 就先出場，要等做多條件先消失、再重新成立才會再進。0＝不用。',tp:'指數從進場那天收盤漲了這麼多 % 就獲利了結（帳戶賺的約是這個數字 × 倍數）。之後要等做多條件先消失、再重新成立才會再進。0＝不用。',lstop:'從進場那天收盤算起，下跌這麼多 % 就停損出場（之後同樣要等條件重新成立）。0＝不用。',
 vt:'市場波動大時自動降倍數、波動小時加倍數，讓帳戶起伏比較穩定。',vtg:'加權指數長期年化波動約 18%。設 18 時，平常倍數不太變；波動 36% 時倍數減半。',vn:'用過去幾天的漲跌算波動。',vmax:'波動很小時最多把倍數放大到原本的幾倍（避免太激進）。',
 mmode:'什麼情況下做多。預設：指數收盤在趨勢均線之上。',ma:'指數在「過去幾天平均價」之上才做多。60 天＝季線；數字越小，進出越頻繁。做多條件選「不看趨勢均線」時，這條線只畫在圖上（虛線）並給放空用。',
 lev:'做多時部位是帳戶的幾倍。3 倍＝帳戶 20 萬時持有約 60 萬的部位。倍數越高，賺賠都越大。',
 fx:'短天期均線在長天期均線之上＝趨勢向上（黃金交叉）。',fm:'MACD 是動能指標。柱狀體為正＝上漲力道在增強；零軸之上＝中期偏多。',
 fr:'RSI 介於 0～100，越高代表最近漲得越多。例如 50～80＝有動能但還沒過熱。',rn:'計算 RSI 用的天數，常用 14。',
 short:'跌勢時做空。台股長期向上，放空常常不划算，主要用來避開大跌。',slev:'放空時部位是帳戶的幾倍。',sma_:'指數在趨勢均線之下才放空。',
 sm:'MACD 柱狀體為負＝下跌力道增強。',sr:'RSI 在這個範圍內才放空（例如 20～50：偏弱但還沒跌過頭）。',sstop:'空單被反彈軋超過這個 % 就回補，等下次訊號重新成立。',
 boost:'選擇權 P/C 比偏高（市場偏悲觀）時加碼。目前只有 2025/3 以後的資料，之前不會觸發。',bz:'z 分數＝跟過去一年比有多極端；1＝偏高。',blev:'加碼時的倍數。',
 dip:'不符合做多時，遇到急跌就短線搶反彈。',dtype:'用什麼判斷「跌夠了」：單日大跌、RSI 超賣，或兩者。',dd:'指數一天跌超過這個 % 就搶反彈。',rlo:'RSI 低於這個數字視為超賣。',
 dlev:'搶反彈的倍數。',dma:'指數站回這條均線就賣出。',dhold:'最多抱幾天，時間到就賣。',dstop:'買進後再跌這麼多就停損。',
 lock:'帳戶翻倍時把一部分獲利移到預備金，不再冒險。',lmul:'交易帳戶漲到起點的幾倍時鎖利。',lfrac:'鎖住獲利的幾成。',
 cap:'起始資金。',fee:'每口單邊手續費。',slip:'每次成交比預期差幾點。',imr:'期交所原始保證金約為名目的 8.5%。',y0:'回測從哪一年開始。',y1:'回測到哪一年。',
 pool:'從哪些股票裡挑。所有個股期標的＝期交所有開股票期貨的股票（資料庫有的才算）；30 檔＝看板上紙上追蹤 E 用的名單。',liq:'太冷門的股票實際買賣會有滑價，這裡先排除。0＝不限。',lb:'用「過去幾天漲幅」排名。120 天約半年。',n:'每次持有前幾名。檔數越少，波動越大。',freq:'多久重新排名、換股一次。',
 sma:'只選股價在這條均線之上的股票。',rsimax:'只選 RSI 低於此值的股票，避開過熱。',macd:'只選 MACD 柱狀體為正的股票。',
 mf:'加權指數跌破季線時全部空手。',
 ft:'電腦自動找最近兩個轉折低點連成「支撐線」、兩個轉折高點連成「壓力線」（像手畫的趨勢線）。支撐線向上且收盤在線上＝多頭；收盤站上壓力線＝突破。',
 tw:'某天的低點比前後各 N 天都低，才算轉折低點（要等 N 天後才確認，不偷看未來）。N 越大，線越長、越少變動。',
 fg:'用過去 N 天收盤價算一條最貼合的直線，看它的斜率。斜率朝上才做多。',gn:'算迴歸用的天數。60 天約一季。',gmin:'斜率換算成「一年漲幾 %」，至少要多少才做多。0＝只要朝上。',
 stl:'收盤跌破最近兩個轉折低點連成的支撐線才放空。',sg:'迴歸斜率朝下才放空。',cost:'買賣一趟的手續費＋稅＋滑價。'};
const DEP={bin:p=>p.mmode==='ma',bout:p=>p.mmode==='ma',conf:p=>p.mmode==='ma',vtg:p=>p.vt,vn:p=>p.vt,vmax:p=>p.vt,xs:p=>p.fx,xl:p=>p.fx,mf:p=>+p.fm,msl:p=>+p.fm,mg:p=>+p.fm,
 rn:p=>p.fr||(p.dip&&p.dtype!=='drop')||(p.short&&p.sr),rlo2:p=>p.fr,rhi:p=>p.fr,
 slev:p=>p.short,sma_:p=>p.short,sx:p=>p.short,sm:p=>p.short,sr:p=>p.short,srlo:p=>p.short&&p.sr,srhi:p=>p.short&&p.sr,sstop:p=>p.short,
 bz:p=>p.boost,bzx:p=>p.boost,blev:p=>p.boost,dtype:p=>p.dip,dd:p=>p.dip&&p.dtype!=='rsi',rlo:p=>p.dip&&p.dtype!=='drop',dlev:p=>p.dip,dma:p=>p.dip,dhold:p=>p.dip,dstop:p=>p.dip,
 lmul:p=>p.lock,lfrac:p=>p.lock,tw:p=>+p.ft||(p.short&&p.stl),gn:p=>p.fg||(p.short&&p.sg),gmin:p=>p.fg,stl:p=>p.short,sg:p=>p.short};
const MAC=[['週線',5],['月線',20],['季線',60],['半年線',120],['年線',240]],MACHIP={ma:MAC,xs:MAC,xl:MAC,dma:MAC,sma:MAC};
const OPEN={'技術指標（做多要同時符合）':1,'主策略':1,'移動停利／停損（趨勢做多）':0,'選股':1,'回測期間':1,'成本與期間':0};
function form(id,def,vals){const tx=id==='ftx',D0=dflt(def);let h='',inG=false;
  for(const x of def){if(x[0]==='sec'){if(inG)h+='</div></details>';h+=`<details class="grp"${OPEN[x[1]]?' open':''}><summary>${x[1]}<span class="badge" style="display:none"></span><span class="st"></span></summary><div class="f">`;inG=true;continue;}
    const k=x[0],v=vals[k]??x[2];let inp;
    if(x[3]==='bool')inp=`<select data-k="${k}"><option value="1"${v?' selected':''}>開</option><option value="0"${!v?' selected':''}>關</option></select>`;
    else if(x[3]==='sel')inp=`<select data-k="${k}">${x[4].map(o=>`<option value="${o[0]}"${o[0]==v?' selected':''}>${o[1]}</option>`).join('')}</select>`;
    else inp=`<input type="number" step="any" data-k="${k}" value="${v}">`;
    const hk=tx&&k==='mf'?null:HINT[k];
    const ch=MACHIP[k]?`<div class="chips">${MACHIP[k].map(c=>`<button type="button" data-set="${k}" data-v="${c[1]}" class="${+v===c[1]?'on':''}">${c[0]} ${c[1]}</button>`).join('')}</div>`:'';
    h+=`<div class="fr" data-row="${k}"><label>${x[1]}</label>${inp}${ch}${hk?`<div class="h">${hk}</div>`:''}</div>`;}
  h+='</div></details>';$(id).innerHTML=h;
  const upd=()=>{const p=read(id,def);
    if(tx)$(id).querySelectorAll('.fr').forEach(r=>{const f=DEP[r.dataset.row];r.style.display=(f&&!f(p))?'none':'';});
    const ch=[];$(id).querySelectorAll('[data-k]').forEach(el=>{const k=el.dataset.k,d=def.find(x=>x[0]===k),c=String(p[k])!==String(D0[k]);el.classList.toggle('chg',c);
      const row=el.closest('.fr');if(c&&row.style.display!=='none')ch.push(d[1].trim());});
    $(id).querySelectorAll('details.grp').forEach(g=>{const n=[...g.querySelectorAll('[data-k].chg')].filter(e=>e.closest('.fr').style.display!=='none').length,b=g.querySelector('.badge');b.style.display=n?'':'none';b.textContent=`改了 ${n} 項`;
      const t=g.querySelector('select[data-k]');const st=g.querySelector('.st');const tog=t&&['short','boost','dip','lock'].includes(t.dataset.k)?(t.value==='1'?'開':'關'):'';st.textContent=tog;});
    $('chg'+(tx?'tx':'rot')).innerHTML=ch.length?`和${tx?' v1 ':'預設'}不同：<b>${ch.join('、')}</b>`:`目前是${tx?' v1 ':''}預設值`;};
  let tm=null;$(id).querySelectorAll('[data-k]').forEach(el=>el.addEventListener('change',()=>{upd();clearTimeout(tm);tm=setTimeout(()=>(tx?runTXPage:runROTPage)(),350);}));
  $(id).querySelectorAll('[data-set]').forEach(b=>b.onclick=()=>{const el=$(id).querySelector(`[data-k="${b.dataset.set}"]`);el.value=b.dataset.v;b.parentNode.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));el.dispatchEvent(new Event('change'));});
  $(id).querySelectorAll('input[data-k]').forEach(el=>{const cp=el.parentNode.querySelector('.chips');if(cp)el.addEventListener('input',()=>cp.querySelectorAll('button').forEach(x=>x.classList.toggle('on',+x.dataset.v===+el.value)));});
  upd();}
function read(id,def){const o={};$(id).querySelectorAll('[data-k]').forEach(el=>{const d=def.find(x=>x[0]===el.dataset.k);o[el.dataset.k]=d[3]==='sel'?el.value:+el.value;});return o;}
const dflt=def=>Object.fromEntries(def.filter(x=>x[0]!=='sec').map(x=>[x[0],x[2]]));

// ---------- 共用 ----------
function sma(x,n){const o=new Array(x.length).fill(null);let s=0;for(let i=0;i<x.length;i++){s+=x[i];if(i>=n)s-=x[i-n];if(i>=n-1)o[i]=s/n;}return o;}
function ema(x,n){const o=new Array(x.length).fill(null),k=2/(n+1);let e=null,c=0,s=0;for(let i=0;i<x.length;i++){const v=x[i];if(v==null)continue;if(e==null){s+=v;c++;if(c===n){e=s/n;o[i]=e;}continue;}e=v*k+e*(1-k);o[i]=e;}return o;}
function macd(c,f,sl,g){const a=ema(c,f),b=ema(c,sl),dif=c.map((_,i)=>a[i]!=null&&b[i]!=null?a[i]-b[i]:null),sig=ema(dif,g);return {dif,sig};}
function rsi(c,n){const o=new Array(c.length).fill(null);let ag=0,al=0;for(let i=1;i<c.length;i++){const d=c[i]-c[i-1],g=Math.max(d,0),l=Math.max(-d,0);
  if(i<=n){ag+=g/n;al+=l/n;if(i===n)o[i]=al===0?100:100-100/(1+ag/al);}else{ag=(ag*(n-1)+g)/n;al=(al*(n-1)+l)/n;o[i]=al===0?100:100-100/(1+ag/al);}}return o;}
// 自動趨勢線：轉折點確認後（j+w 天）才可用
function tlines(D,w){const n=D.c.length,H=D.h||D.c,L=D.l||D.c,sup=new Array(n).fill(null),res=new Array(n).fill(null),sUp=new Array(n).fill(false),rDn=new Array(n).fill(false);
  const lows=[],highs=[];
  for(let i=0;i<n;i++){const j=i-w;if(j>=w){let isL=true,isH=true;for(let k=j-w;k<=j+w;k++){if(k===j)continue;if(L[k]<=L[j])isL=false;if(H[k]>=H[j])isH=false;if(!isL&&!isH)break;}
      if(isL)lows.push([j,L[j]]);if(isH)highs.push([j,H[j]]);}
    if(lows.length>=2){const [a,b]=[lows[lows.length-2],lows[lows.length-1]],m=(b[1]-a[1])/(b[0]-a[0]);sup[i]=b[1]+m*(i-b[0]);sUp[i]=m>0;}
    if(highs.length>=2){const [a,b]=[highs[highs.length-2],highs[highs.length-1]],m=(b[1]-a[1])/(b[0]-a[0]);res[i]=b[1]+m*(i-b[0]);rDn[i]=m<0;}}
  return {sup,res,sUp,rDn,lows,highs};}
// 迴歸斜率（對數價格，年化）
function regr(c,N){const n=c.length,sl=new Array(n).fill(null);const xm=(N-1)/2;let sxx=0;for(let k=0;k<N;k++)sxx+=(k-xm)*(k-xm);
  for(let i=N-1;i<n;i++){let ym=0;for(let k=0;k<N;k++)ym+=Math.log(c[i-N+1+k]);ym/=N;let sxy=0;for(let k=0;k<N;k++)sxy+=(k-xm)*(Math.log(c[i-N+1+k])-ym);sl[i]=Math.exp(sxy/sxx*252)-1;}
  return sl;}
function rz(v,n=250,mn=60){const z=new Array(v.length).fill(null),b=[];let s=0,s2=0,last=null;
  for(let i=0;i<v.length;i++){let x=v[i];if(x==null)x=last;if(x==null)continue;last=x;b.push(x);s+=x;s2+=x*x;if(b.length>n){const o=b.shift();s-=o;s2-=o*o;}
    const k=b.length;if(k>=mn){const m=s/k,va=Math.max(s2/k-m*m,0);z[i]=va>0?(x-m)/Math.sqrt(va):0;}}return z;}
function stat(eq,cap){const n=eq.length;if(n<2)return{};const yrs=n/252,f=eq[n-1];let pk=cap,mdd=0,sr=0,ss=0,k=0;
  for(let i=0;i<n;i++){pk=Math.max(pk,eq[i]);if(pk>0)mdd=Math.min(mdd,eq[i]/pk-1);if(i&&eq[i-1]>0){const r=eq[i]/eq[i-1]-1;sr+=r;ss+=r*r;k++;}}
  const m=sr/k,sd=Math.sqrt(Math.max(ss/k-m*m,0));return{final:f,mult:f/cap,cagr:f>0?Math.pow(f/cap,1/yrs)-1:-1,mdd,sharpe:sd>0?m/sd*Math.sqrt(252):0};}
function idxRange(dates,y0,y1){let a=dates.findIndex(d=>+d.slice(0,4)>=y0);if(a<0)a=dates.length-1;let b=dates.length;for(let i=dates.length-1;i>=0;i--){if(+dates[i].slice(0,4)<=y1){b=i+1;break;}}return [Math.max(1,a),b];}

// ---------- 台指期引擎 ----------
function sigTX(p,D){const c=D.c,pcr=D.pcr,n=c.length,R_=v=>Math.max(2,Math.round(v)),mA=sma(c,R_(p.ma)),mE=sma(c,R_(p.dma)),z=p.boost?rz(pcr):null;
  const xs=p.fx?sma(c,R_(p.xs)):null,xl=p.fx?sma(c,R_(p.xl)):null,M=+p.fm?macd(c,R_(p.mf),R_(p.msl),R_(p.mg)):null;
  const needR=p.fr||(p.dip&&p.dtype!=='drop')||(p.short&&p.sr),rs=needR?rsi(c,R_(p.rn)):null;
  const TL=(+p.ft||(p.short&&p.stl))?tlines(D,R_(p.tw)):null,RG=(p.fg||(p.short&&p.sg))?regr(c,R_(p.gn)):null;
  const SXs=p.short&&p.sx?(xs||sma(c,R_(p.xs))):null,SXl=p.short&&p.sx?(xl||sma(c,R_(p.xl))):null,SM=p.short&&+p.sm?(M||macd(c,R_(p.mf),R_(p.msl),R_(p.mg))):null;
  const sok=i=>{if(!p.short)return false;if(p.sma_&&!(c[i]<mA[i]))return false;
    if(p.sx&&!(SXs[i]!=null&&SXl[i]!=null&&SXs[i]<SXl[i]))return false;
    if(SM){const d=SM.dif[i],g=SM.sig[i];if(d==null||g==null)return false;if((p.sm==='1'||p.sm==='3')&&!(d<g))return false;if((p.sm==='2'||p.sm==='3')&&!(d<0))return false;}
    if(p.stl&&!(TL.sup[i]!=null&&c[i]<TL.sup[i]))return false;
    if(p.sg&&!(RG[i]!=null&&RG[i]<0))return false;
    if(p.sr&&!(rs[i]!=null&&rs[i]>=p.srlo&&rs[i]<=p.srhi))return false;return true;};
  const maOK=new Array(n).fill(false);{let inT=false,cnt=0;const bi=(p.bin||0)/100,bo=(p.bout||0)/100,cf=Math.max(1,Math.round(p.conf||1));
    for(let i=0;i<n;i++){if(mA[i]==null)continue;cnt=c[i]>mA[i]*(1+bi)?cnt+1:0;if(!inT){if(cnt>=cf)inT=true;}else if(c[i]<=mA[i]*(1-bo))inT=false;maOK[i]=inT;}}
  const ok=i=>{if(p.mmode==='ma'&&!maOK[i])return false;
    if(p.fx&&!(xs[i]!=null&&xl[i]!=null&&xs[i]>xl[i]))return false;
    if(M){const d=M.dif[i],g=M.sig[i];if(d==null||g==null)return false;if((p.fm==='1'||p.fm==='3')&&!(d>g))return false;if((p.fm==='2'||p.fm==='3')&&!(d>0))return false;}
    if(p.fr&&!(rs[i]!=null&&rs[i]>=p.rlo2&&rs[i]<=p.rhi))return false;
    if(+p.ft){const a=TL.sup[i]!=null&&TL.sUp[i]&&c[i]>TL.sup[i],b=TL.res[i]!=null&&c[i]>TL.res[i];if(p.ft==='1'&&!a)return false;if(p.ft==='2'&&!b)return false;if(p.ft==='3'&&!(a||b))return false;}
    if(p.fg&&!(RG[i]!=null&&RG[i]>p.gmin/100))return false;return true;};
  const trig=i=>{const a=i>0&&c[i]/c[i-1]-1<=-p.dd/100,b=rs&&rs[i]!=null&&rs[i]<p.rlo;return p.dtype==='drop'?a:p.dtype==='rsi'?b:p.dtype==='either'?(a||b):(a&&b);};
  const lev=new Array(n).fill(0),why=new Array(n).fill('');let dip=false,ent=0,days=0,boost=false,shorting=false,sent=0,sblock=false,inL=false,lent=0,lpk=0,lblock=false;
  const below=i=>{const so=sok(i);if(!so){shorting=false;sblock=false;return [p.below||0,'不符合做多條件'];}
    if(sblock)return [0,'空單停損後觀望'];
    if(!shorting){shorting=true;sent=c[i];return [-p.slev,'放空進場'];}
    if(p.sstop>0&&c[i]>sent*(1+p.sstop/100)){shorting=false;sblock=true;return [0,'空單停損'];}
    return [-p.slev,'放空持有'];};
  for(let i=0;i<n;i++){if(mA[i]==null||mE[i]==null)continue;const x=c[i];
    const okk=ok(i);if(!okk){inL=false;lblock=false;}
    if(okk&&!lblock&&(p.trail>0||p.lstop>0||p.tp>0)){if(!inL){inL=true;lent=x;lpk=x;}else lpk=Math.max(lpk,x);
      const tr=p.trail>0&&x<lpk*(1-p.trail/100),ls=p.lstop>0&&x<lent*(1-p.lstop/100),tk=p.tp>0&&x>=lent*(1+p.tp/100);if(tr||ls||tk){lblock=true;inL=false;boost=false;lev[i]=0;why[i]=tk?'停利出場':tr?'移動停利出場':'停損出場';continue;}}
    if(okk&&!lblock){dip=false;if(p.boost){const zz=z[i];if(zz!=null&&zz>p.bz)boost=true;else if(zz==null||zz<p.bzx)boost=false;}
      lev[i]=boost?p.blev:p.lev;why[i]=boost?'符合做多＋P/C 加碼':'符合做多條件';shorting=false;sblock=false;continue;}
    boost=false;
    if(dip){days++;if(mE[i]!=null&&x>mE[i]){dip=false;why[i]='反彈出場：站回均線';}else if(days>=p.dhold){dip=false;why[i]='反彈出場：滿天數';}
      else if(x<ent*(1-p.dstop/100)){dip=false;why[i]='反彈出場：停損';}else{lev[i]=p.dlev;why[i]='搶反彈持有';continue;}
      continue;}
    if(p.dip&&trig(i)){dip=true;ent=x;days=0;shorting=false;lev[i]=p.dlev;why[i]='搶反彈進場';continue;}
    [lev[i],why[i]]=below(i);}
  if(p.vt){const N=Math.max(2,Math.round(p.vn)),tg=p.vtg/100,mx=Math.max(0.1,p.vmax);let s1=0,s2=0;const r=new Array(n).fill(0);for(let i=1;i<n;i++)r[i]=Math.log(c[i]/c[i-1]);
    for(let i=1;i<n;i++){s1+=r[i];s2+=r[i]*r[i];if(i>N){s1-=r[i-N];s2-=r[i-N]*r[i-N];}if(i>=N){const m=s1/N,v=Math.sqrt(Math.max(s2/N-m*m,1e-12)*252);lev[i]*=Math.min(mx,tg/v);}else lev[i]=0;}}
  return {lev,why,mA};}
function runTX(p,D,lev,i0,i1,keepLog){const PV=SP.pv,IM=p.imr/100,FEE=p.fee,TAX=SP.tax,SL=p.slip;let E=p.cap,n=0,R=0,base=p.cap,tr=0,liq=0,ruin=null;
  const eq=[],log=[];
  for(let t=i0;t<i1;t++){const o=D.o[t],h=D.h[t],l=D.l[t],cl=D.c[t],pc_=D.c[t-1];E+=n*PV*(o-pc_);
    if(p.lock&&E>=p.lmul*base){const mv=(E-base)*p.lfrac/100;E-=mv;R+=mv;base=E;}
    const L=lev[t-1],im=o*PV*IM;
    if(E<im&&n===0&&L!==0){if(R>=o*PV*IM*2){const add=Math.min(R,o*PV*IM*2-E);E+=add;R-=add;}else{ruin=D.d[t];eq.push(E+R);break;}}
    let want=Math.trunc(Math.abs(L)*E/(o*PV))*(L>=0?1:-1);const cn=Math.floor(Math.max(E,0)/im);want=Math.max(-cn,Math.min(cn,want));
    if(want!==n){const dn=Math.abs(want-n);E-=dn*(FEE+o*PV*TAX+SL*PV);tr+=dn;if(keepLog)log.push([D.d[t],n,want,o]);n=want;}
    if(n!==0){const w=n>0?l:h,ew=E+n*PV*(w-o);if(ew<0.25*Math.abs(n)*w*PV*IM){const px=n>0?w-2:w+2;E+=n*PV*(px-o)-Math.abs(n)*(FEE+px*PV*TAX);if(keepLog)log.push([D.d[t],n,0,px,'斷頭']);n=0;liq++;/* 帳務 1.0.1：不壓到 0 */eq.push(E+R);continue;}}
    E+=n*PV*(cl-o);eq.push(E+R);if(E<=0&&R<=0){ruin=D.d[t];break;}}
  return {eq,tr,liq,ruin,locked:R,log};}
function btTX(p,y0,y1,keepLog){const s=sigTX(p,TX),[a,b]=idxRange(TX.d,y0,y1),r=runTX(p,TX,s.lev,a,b,keepLog);r.d=TX.d.slice(a,a+r.eq.length);r.why=s.why;r.lev=s.lev;r.mA=s.mA;r.a=a;r.st=stat(r.eq,p.cap);return r;}
const BH=p=>({...dflt(TXDEF),vt:0,trail:0,lstop:0,tp:0,boost:0,dip:0,lock:0,fx:0,fm:'0',fr:0,ft:'0',fg:0,short:0,lev:1,below:1,ma:2,cap:p.cap,fee:p.fee,slip:p.slip,imr:p.imr});

// ---------- 個股輪動引擎 ----------
const SD=TX.d.filter(d=>d>='2015-01-01'),SK=Object.keys(LAB.stk);
const SI={};for(const c of SK){const m={};LAB.stk[c].d.forEach((d,i)=>m[d]=i);SI[c]=m;}
const TXI={};TX.d.forEach((d,i)=>TXI[d]=i);const TMA=sma(TX.c,60);
const IND={};function ind(c,key,f){IND[c]=IND[c]||{};if(!IND[c][key])IND[c][key]=f(LAB.stk[c].c);return IND[c][key];}
const pkey=(d,f)=>{if(f==='M')return d.slice(0,7);if(f==='Q')return d.slice(0,4)+'Q'+Math.floor((+d.slice(5,7)-1)/3);const t=new Date(d+'T00:00:00Z');const day=(t.getUTCDay()+6)%7;t.setUTCDate(t.getUTCDate()-day);return t.toISOString().slice(0,10);};
function btROT(p,y0,y1,keepLog,days){days=days||SD.filter(d=>+d.slice(0,4)>=y0&&+d.slice(0,4)<=y1);const U=p.pool==='core'?LAB.core:SK,LQ=+p.liq||0;const N=Math.max(1,Math.round(p.n)),LB=Math.max(5,Math.round(p.lb)),L=p.lev,COST=p.cost/100;
  let eq=p.cap,bh=p.cap,hold=[],pend=null,prev=null;const E=[],B=[],log=[],trs=[];let ruin=null;const pos={};
  const ret=(c,a,b,oa)=>{const S=LAB.stk[c],ia=SI[c][a],ib=SI[c][b];if(ia==null||ib==null)return 0;const pa=oa?S.o[ia]:S.c[ia],pb=S.c[ib];if(!pa||!pb)return 0;const r=pb/pa-1;return Math.abs(r)>0.105?0:r;};
  const gap=(c,a,b)=>{const S=LAB.stk[c],ia=SI[c][a],ib=SI[c][b];if(ia==null||ib==null)return 0;const r=S.o[ib]/S.c[ia]-1;return Math.abs(r)>0.105?0:r;};
  for(let k=0;k<days.length;k++){const d=days[k];
    if(prev){let g;
      if(pend){if(keepLog){for(const c of hold){pos[c].g*=1+gap(c,prev,d);if(!pend.includes(c)){const t=pos[c];trs.push({code:c,type:'個股',entry:t.d,exit:d,days:t.n,ret:(t.g-1-p.cost/100)});delete pos[c];}}
          for(const c of pend){if(!pos[c])pos[c]={d,g:1+ret(c,d,d,true),n:1};else{pos[c].g*=1+ret(c,d,d,true);pos[c].n++;}}}
        const ro=hold.length?hold.reduce((s,c)=>s+gap(c,prev,d),0)/hold.length:0;const turn=(new Set([...pend].filter(x=>!hold.includes(x))).size+hold.filter(x=>!pend.includes(x)).length)/(2*N);
        const rn=pend.length?pend.reduce((s,c)=>s+ret(c,d,d,true),0)/pend.length:0;g=(1+L*ro)*(1-L*turn*COST)*(1+L*rn);if(keepLog)log.push([d,pend.slice()]);hold=pend;pend=null;}
      else{g=1+(hold.length?L*hold.reduce((s,c)=>s+ret(c,prev,d),0)/hold.length:0);if(keepLog)for(const c of hold){pos[c].g*=1+ret(c,prev,d);pos[c].n++;}}
      eq*=g;let rs=0,k2=0;for(const c of U){if(SI[c][d]!=null&&SI[c][prev]!=null){rs+=ret(c,prev,d);k2++;}}bh*=1+(k2?rs/k2:0);}
    if(eq<=0){eq=0;ruin=d;E.push(0);B.push(bh);break;}
    E.push(eq);B.push(bh);
    if(k===0||pkey(d,p.freq)!==pkey(days[k-1],p.freq)){let pick=[];const ti=TXI[d];
      if(!p.mf||(ti!=null&&TMA[ti]!=null&&TX.c[ti]>TMA[ti])){const sc=[];for(const c of U){const i=SI[c][d];if(i==null||i<LB||!LAB.stk[c].c[i-LB])continue;if(LQ>0&&!(LAB.stk[c].t20[i]>=LQ))continue;
          if(p.sma>0){const m=ind(c,'sma'+Math.round(p.sma),x=>sma(x,Math.round(p.sma)))[i];if(m==null||!(LAB.stk[c].c[i]>m))continue;}
          if(p.rsimax<100){const r=ind(c,'rsi14',x=>rsi(x,14))[i];if(r==null||r>=p.rsimax)continue;}
          if(p.macd){const M=ind(c,'macd',x=>macd(x,12,26,9));if(M.dif[i]==null||M.sig[i]==null||!(M.dif[i]>M.sig[i]))continue;}
          sc.push([LAB.stk[c].c[i]/LAB.stk[c].c[i-LB]-1,c]);}
        sc.sort((a,b)=>b[0]-a[0]);pick=sc.slice(0,N).map(x=>x[1]);}
      pend=pick;}
    prev=d;}
  if(keepLog)for(const c in pos)trs.push({code:c,type:'個股',entry:pos[c].d,exit:'持有中',days:pos[c].n,ret:pos[c].g-1,open:true});
  return {eq:E,bh:B,d:days.slice(0,E.length),log,trs,ruin,st:stat(E,p.cap),bst:stat(B,p.cap)};}

// ---------- 圖 ----------
function hover(box,W,L,R,n,f){const rect=box.querySelector('#hv'),tip=box.querySelector('.tip'),svg=box.querySelector('svg'),xl=box.querySelector('#xl');
  rect.addEventListener('mousemove',e=>{const b=svg.getBoundingClientRect(),sx=(e.clientX-b.left)*W/b.width;let i=Math.round((sx-L)/(W-L-R)*(n-1));i=Math.max(0,Math.min(n-1,i));
    const xx=L+(W-L-R)*i/(n-1);xl.setAttribute('x1',xx);xl.setAttribute('x2',xx);xl.setAttribute('visibility','visible');
    tip.innerHTML=f(i);tip.style.display='block';const bb=box.getBoundingClientRect(),bx=e.clientX-bb.left,tw=tip.offsetWidth;tip.style.left=(bx+14+tw>box.clientWidth?bx-tw-14:bx+14)+'px';tip.style.top=Math.max(0,e.clientY-bb.top-20)+'px';});
  rect.addEventListener('mouseleave',()=>{tip.style.display='none';xl.setAttribute('visibility','hidden');});}
function chart(id,lgid,dates,series){const box=$(id),W=780,H=300,L=60,R=10,T=10,B=24,n=dates.length;
  const all=series.flatMap(s=>s.v.slice(0,n)).filter(v=>v>0);const lo=Math.min(...all)*0.85,hi=Math.max(...all)*1.15;
  const x=i=>L+(W-L-R)*i/(n-1),y=v=>T+(H-T-B)*(1-(Math.log(Math.max(v,lo))-Math.log(lo))/(Math.log(hi)-Math.log(lo)));
  let s=`<svg viewBox="0 0 ${W} ${H}">`;for(let e=Math.floor(Math.log10(lo));e<=Math.log10(hi);e++)for(const m of [1,2,5]){const v=m*10**e;if(v<lo||v>hi)continue;s+=`<line x1="${L}" x2="${W-R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)"/><text x="${L-6}" y="${y(v)+4}" text-anchor="end">${fmtM(v)}</text>`;}
  let ly='';const step=n>2500?4:n>1200?2:1;dates.forEach((d,i)=>{const yy=d.slice(0,4);if(yy!==ly&&+yy%step===0)s+=`<text x="${x(i)}" y="${H-6}" text-anchor="middle">${yy}</text>`;ly=yy;});
  for(const se of series){const v=se.v,st=Math.max(1,Math.floor(n/900));let p='';for(let i=0;i<Math.min(n,v.length);i+=st)p+=(p?'L':'M')+x(i).toFixed(1)+','+y(v[i]).toFixed(1);s+=`<path d="${p}" fill="none" stroke="${se.c}" stroke-width="${se.w||1.6}"${se.dash?' stroke-dasharray="4 3"':''}/>`;}
  s+=`<line id="xl" y1="${T}" y2="${H-B}" stroke="var(--tm)" visibility="hidden"/><rect id="hv" x="${L}" y="${T}" width="${W-L-R}" height="${H-T-B}" fill="transparent"/></svg>`;
  box.innerHTML=s+'<div class="tip"></div>';hover(box,W,L,R,n,i=>`<b>${dates[i]}</b><br>`+series.map(se=>`<span class="sw" style="background:${se.c}"></span>${se.name}：${se.v[i]==null?'—':fmtM(se.v[i])}`).join('<br>'));
  $(lgid).innerHTML=series.map(se=>`<span><span class="sw" style="background:${se.c}"></span>${se.name}</span>`).join('')+'<span class="muted">對數刻度</span>';}
function tiles(id,st,ex){$(id).innerHTML=[['期末資金',fmtM(st.final),`${st.mult.toFixed(2)} 倍`],['年化報酬',P(st.cagr),''],['最大回撤',pc(st.mdd),''],['夏普值',st.sharpe.toFixed(2),'']].concat(ex||[])
  .map(t=>`<div class="tile"><div class="k">${t[0]}</div><div class="v">${t[1]}</div><div class="d">${t[2]}</div></div>`).join('');}
function yearly(id,dates,cols){const ys={};dates.forEach((d,i)=>{const y=d.slice(0,4);if(!ys[y])ys[y]={a:i,b:i};ys[y].b=i;});
  $(id).innerHTML='<tr><th>年</th>'+cols.map(c=>`<th>${c.name}</th>`).join('')+'</tr>'+Object.keys(ys).reverse().map(y=>{const {a,b}=ys[y];return `<tr><td>${y}</td>`+cols.map(c=>{const s=a>0?c.v[a-1]:c.base,e=c.v[b];return `<td>${s>0?P(e/s-1):'—'}</td>`;}).join('')+'</tr>';}).join('');}
const light=(c,t,d)=>`<div><b><span class="light ${c}"></span>${t}</b><div class="muted" style="margin-top:4px">${d}</div></div>`;

