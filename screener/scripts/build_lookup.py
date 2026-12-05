"""Build lookup.html: a phone-first page to look up any stock's Shariah screen. Data is embedded, nothing loads live.

Published as a private claude.ai Artifact so the owner can open it on his phone. Reads data/screened.json.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LIMITS = {  # (label, [(numerator key, denominator key, limit, text)]) mirrors screen.py
    "AAOIFI": ("AAOIFI", [("debt", "mcap", .30, "Debt / market cap"), ("cash", "mcap", .30, "Cash / market cap")]),
    "MSCI": ("MSCI Islamic", [("debt", "assets", 1 / 3, "Debt / assets"), ("cash", "assets", 1 / 3, "Cash / assets"),
                              ("cashrecv", "assets", 1 / 3, "Cash + receivables / assets")]),
    "FTSE": ("FTSE Shariah", [("debt", "assets", 1 / 3, "Debt / assets"), ("cash", "assets", 1 / 3, "Cash / assets"),
                              ("cashrecv", "assets", .5, "Cash + receivables / assets")]),
    "DJIM": ("Dow Jones Islamic", [("debt", "a24", .33, "Debt / 24-month avg cap")]),
    "SP": ("S&P Shariah", [("debt", "a36", .33, "Debt / 36-month avg cap"), ("cash", "a36", .33, "Cash / 36-month avg cap"),
                           ("recv", "a36", .49, "Receivables / 36-month avg cap")]),
    "SC": ("SC Malaysia", [("debt", "assets", .33, "Debt / assets"), ("cash", "assets", .33, "Cash / assets")]),
    "KMI": ("Pakistan KMI", [("debt", "assets", .33, "Debt / assets")]),
    "DSN": ("Indonesia DSN-MUI", [("debt", "assets", .45, "Debt / assets")]),
}


def r3(v):
    return None if v is None else round(v, 4)


def slim(r):
    vals = {"debt": r["debt"], "cash": r["cash"], "recv": r["recv"], "mcap": r["mcap"], "assets": r["assets"],
            "a24": r["a24"], "a36": r["a36"]}
    vals["cashrecv"] = (r["cash"] + r["recv"]) if r["cash"] is not None and r["recv"] is not None else None
    tests = {}
    for k, (_, parts) in LIMITS.items():
        tests[k] = [[text, r3(vals[n] / vals[d]) if vals[n] is not None and vals[d] else None, round(lim, 4)]
                    for n, d, lim, text in parts]
    why = []
    if not r["biz"]:
        why.append(r["biz_note"] or "Fails the business screen")
    elif r["purif"] is not None and r["purif"] >= .05:
        why.append(f"Interest income {r['purif']:.1%} of revenue, over 5%")
    if r["grade"] not in ("A",) and r["biz"]:
        why.append("Grade " + r["grade"] + (": fails AAOIFI" if r["grade"] in ("B", "C", "D") else ": data missing"))
    if r["grade"] == "A" and r["biz"]:
        miss = [n for k, n in (("DJIM", "Dow Jones Islamic"), ("SP", "S&P Shariah")) if r["std"][k] is not True]
        if miss:
            why.append(f"{' and '.join(miss)} {'is' if len(miss) == 1 else 'are'} not passed "
                       "(rule: all 3 market-cap standards)")
    if r["ban"]:
        why.append("On your Shariah exclusion list")
    if r["suspect"]:
        why.append("Debt figure looks understated, so it's held back until checked")
    return {"s": r["sym"], "n": r["name"], "sec": r["sector"], "sub": r["sub"], "sp": r.get("sp500", True),
            "p": r["price"], "mc": r["mcap"], "g": r["grade"], "st": r["stab"], "np": r["n_pass"], "nk": r["n_known"],
            "cf": r["conf"], "cw": r["conf_why"], "el": r["eligible"], "sg": r["strong"], "why": why, "std": r["std"], "t": tests,
            "f": r["fail"], "cu": r["cushion"], "pu": r["purif"], "fl": r["flags"], "ao": r["asof"], "ds": r["debt_src"],
            "spus": r["spus"] if r.get("sp500", True) else None}


PAGE = r"""<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Shariah US Stock Lookup</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&family=JetBrains+Mono:wght@500;700&display=swap">
<style>
/* Layout: one narrow column (max 640px) — search pinned on top, then either a stock card or today's eligible list. */
:root{--bg:#f3f5f4;--card:#ffffff;--ink:#14211d;--sub:#4c5a55;--mute:#7c8984;--line:#dbe2df;--accent:#0d6b57;
--pass:#13734a;--passbg:#e1f2e8;--fail:#b3372b;--failbg:#f9e3df;--warn:#8a5d00;--warnbg:#f8eed6;--na:#5d6a66;--nabg:#e9edeb;
--body:"Atkinson Hyperlegible",system-ui,sans-serif;--mono:"JetBrains Mono",ui-monospace,Consolas,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0f1714;--card:#17221e;--ink:#e7efec;--sub:#b1bfba;--mute:#86958f;--line:#2a3833;--accent:#5cc7a8;
--pass:#6fd59f;--passbg:#163626;--fail:#f08c7f;--failbg:#3d1e1a;--warn:#e9bf62;--warnbg:#382c12;--na:#a9b6b1;--nabg:#25312d;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0f1714;--card:#17221e;--ink:#e7efec;--sub:#b1bfba;--mute:#86958f;--line:#2a3833;--accent:#5cc7a8;
--pass:#6fd59f;--passbg:#163626;--fail:#f08c7f;--failbg:#3d1e1a;--warn:#e9bf62;--warnbg:#382c12;--na:#a9b6b1;--nabg:#25312d;color-scheme:dark}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--ink);font:16px/1.45 var(--body);padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));padding-block:0 40px}
body::before{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);z-index:10;background:var(--bg)}
.wrap{max-width:640px;margin:0 auto;display:flex;flex-direction:column;gap:14px}
header{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--bg);padding-block:14px 10px;display:flex;flex-direction:column;gap:8px}
.brand{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap}
.brand b{font-size:15px;letter-spacing:.06em;text-transform:uppercase;color:var(--accent)}
.brand span{font-size:12px;color:var(--mute)}
.search{position:relative}
#q{width:100%;font:inherit;font-size:18px;padding:12px 14px;border:1.5px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink)}
#q:focus-visible{outline:2px solid var(--accent);outline-offset:1px;border-color:var(--accent)}
#hits{position:absolute;left:0;right:0;top:calc(100% + 4px);background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;box-shadow:0 8px 24px rgb(0 0 0 / .12)}
#hits button{display:flex;width:100%;gap:10px;align-items:center;padding:10px 14px;background:none;border:0;border-top:1px solid var(--line);font:inherit;color:var(--ink);text-align:left;cursor:pointer}
#hits button:first-child{border-top:0}#hits button:focus-visible,#hits button:hover{background:var(--nabg)}
.tk{font-family:var(--mono);font-weight:700;min-width:64px}.nm{color:var(--sub);flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pill{display:inline-flex;align-items:center;gap:4px;padding:2px 10px;border-radius:999px;font-size:13px;font-weight:700;white-space:nowrap}
.ok{background:var(--passbg);color:var(--pass)}.no{background:var(--failbg);color:var(--fail)}.wa{background:var(--warnbg);color:var(--warn)}.nn{background:var(--nabg);color:var(--na)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;display:flex;flex-direction:column;gap:12px;min-width:0}
.top{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}
.top h1{margin:0;font-family:var(--mono);font-size:26px;line-height:1.1}.top .co{color:var(--sub);font-size:15px}
.px{font-family:var(--mono);font-size:20px;font-weight:700;text-align:right;font-variant-numeric:tabular-nums}.px small{display:block;font-family:var(--body);font-size:12px;color:var(--mute);font-weight:400}
.verdict{border-radius:12px;padding:12px 14px;display:flex;flex-direction:column;gap:4px}
.verdict strong{font-size:19px}.verdict ul{margin:0;padding-left:18px}
.v-ok{background:var(--passbg);color:var(--pass)}.v-no{background:var(--failbg);color:var(--fail)}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.stat{display:flex;flex-direction:column;gap:2px;min-width:0}.stat span{font-size:12px;color:var(--mute);text-transform:uppercase;letter-spacing:.05em}
.stat b{font-family:var(--mono);font-size:17px;font-variant-numeric:tabular-nums}
@media (max-width:420px){.stats{grid-template-columns:repeat(2,1fr)}}
h2{font-size:13px;letter-spacing:.07em;text-transform:uppercase;color:var(--mute);margin:4px 0 0}
.std{display:flex;flex-direction:column}
.row{display:grid;grid-template-columns:28px 1fr;gap:10px;padding:9px 0;border-top:1px solid var(--line)}
.row:first-child{border-top:0}.mk{font-size:18px;font-weight:700;line-height:1.3;text-align:center}
.mk.y{color:var(--pass)}.mk.x{color:var(--fail)}.mk.q{color:var(--mute)}
.row .lab{font-weight:700}.row .lab em{font-style:normal;font-weight:400;color:var(--mute);font-size:13px}
.ratio{display:flex;justify-content:space-between;gap:10px;font-size:14px;color:var(--sub)}
.ratio b{font-family:var(--mono);font-variant-numeric:tabular-nums;color:var(--ink);white-space:nowrap}.ratio b.over{color:var(--fail)}
.flags{margin:0;padding-left:18px;color:var(--warn);font-size:14px}.src{font-size:13px;color:var(--mute)}
.list{display:flex;flex-direction:column}.li{display:flex;align-items:center;gap:10px;padding:10px 2px;border-top:1px solid var(--line);background:none;border-left:0;border-right:0;border-bottom:0;font:inherit;color:var(--ink);text-align:left;cursor:pointer;width:100%}
.li:first-child{border-top:0}.li:focus-visible{outline:2px solid var(--accent)}.li .cu{font-family:var(--mono);font-size:13px;color:var(--sub);white-space:nowrap}
.chips{display:flex;gap:6px;overflow-x:auto;padding-bottom:2px}.chip{flex:none;border:1px solid var(--line);background:var(--card);color:var(--sub);border-radius:999px;padding:5px 12px;font:inherit;font-size:14px;cursor:pointer}
.chip[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);color:var(--card)}
.note{font-size:13px;color:var(--mute)}.back{align-self:flex-start;background:none;border:0;color:var(--accent);font:inherit;font-weight:700;cursor:pointer;padding:0}
@media (prefers-reduced-motion:no-preference){.card{animation:in .18s ease-out}@keyframes in{from{transform:translateY(4px)}to{transform:none}}}
</style>
<div class="wrap">
<header><div class="brand"><b>Shariah US Stock Lookup</b><span id="built"></span></div>
<div class="search"><input id="q" type="search" placeholder="Type a ticker or company" autocomplete="off" autocapitalize="characters" spellcheck="false" aria-label="Search stocks"><div id="hits" hidden></div></div></header>
<main id="view"></main>
<p class="note">Every tick is our own calculation from public filings and prices, not the official index result. Screening tool, not a fatwa, and not investment advice.</p>
</div>
<script>
const D=__DATA__;const R=D.rows;const BY=Object.fromEntries(R.map(r=>[r.s,r]));
const $=s=>document.querySelector(s),esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pct=(v,d=1)=>v==null?'N/A':(v*100).toFixed(d)+'%',usd=v=>v==null?'N/A':'$'+v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const cap=v=>v==null?'N/A':v>=1e6?'$'+(v/1e6).toFixed(2)+'T':'$'+(v/1e3).toFixed(1)+'B';
const dmy=s=>{const m=/^(\d{4})-(\d\d)-(\d\d)/.exec(s||'');return m?`${m[3]}/${m[2]}/${m[1]}`:'N/A'};
const gcls=g=>g=='A'?'ok':g=='B'||g=='C'?'wa':g=='N/A'?'nn':'no',scls=s=>s=='Stable'?'ok':s=='Price-dependent'?'wa':s=='Fails'?'no':'nn',ccls=c=>c=='High'?'ok':c=='Medium'?'wa':'no';
const NAMES={AAOIFI:'AAOIFI',MSCI:'MSCI Islamic',FTSE:'FTSE Shariah',DJIM:'Dow Jones Islamic',SP:'S&P Shariah',SC:'SC Malaysia',KMI:'Pakistan KMI',DSN:'Indonesia DSN-MUI'};
$('#built').textContent=`Updated ${D.built} · ${R.length.toLocaleString()} US stocks`;
const hashOf=s=>s.replace(/\./g,'-'),symOf=h=>{h=decodeURIComponent(h).toUpperCase();return BY[h]?h:BY[h.replace(/-/g,'.')]?h.replace(/-/g,'.'):null};
function card(r){const ok=r.el;const stdRows=Object.keys(NAMES).map(k=>{const v=r.std[k],mk=v===true?'<span class="mk y" aria-label="pass">✓</span>':v===false?'<span class="mk x" aria-label="fail">✕</span>':'<span class="mk q" aria-label="not tested">–</span>';
const ref=k=='KMI'||k=='DSN'?' <em>reference only</em>':'';const ratios=(r.t[k]||[]).map(([t,val,lim])=>`<div class="ratio"><span>${esc(t)}</span><b class="${val!=null&&val>=lim?'over':''}">${pct(val)} <span style="color:var(--mute);font-weight:500">/ ${pct(lim,lim<.34&&lim>.333?2:0)}</span></b></div>`).join('');
return `<div class="row">${mk}<div><div class="lab">${NAMES[k]}${ref}</div>${ratios}</div></div>`}).join('');
return `<button class="back" id="back">← Eligible list</button><article class="card">
<div class="top"><div><h1>${esc(r.s)}</h1><div class="co">${esc(r.n)}</div><div class="src">${esc(r.sub)}</div></div><div class="px">${usd(r.p)}<small>cap ${cap(r.mc)}</small></div></div>
<div class="verdict ${ok?'v-ok':'v-no'}"><strong>${ok?(r.sg?'✓ Eligible · Strong':'✓ Eligible to trade'):'✕ Not eligible'}</strong>${ok?(r.sg?'<span>Passes all 6 counted standards: market cap and total assets.</span>':'<span>Passes the 3 market-cap standards (AAOIFI, Dow Jones, S&amp;P). Not Strong: fails the asset-based ones (MSCI, FTSE, SC).</span>'):'<ul>'+r.why.map(w=>`<li>${esc(w)}</li>`).join('')+'</ul>'}</div>
<div class="stats"><div class="stat"><span>Grade</span><b><span class="pill ${gcls(r.g)}">${r.g}</span></b></div><div class="stat"><span>Standards</span><b>${r.np}/${r.nk}</b></div>
<div class="stat"><span>Stability</span><b><span class="pill ${scls(r.st)}">${r.st=='Price-dependent'?'Price-dep.':r.st}</span></b></div><div class="stat"><span>Data</span><b><span class="pill ${ccls(r.cf)}">${r.cf}</span></b></div></div>
<div class="stats"><div class="stat"><span>Fail price</span><b>${usd(r.f)}</b></div><div class="stat"><span>Cushion</span><b>${pct(r.cu,0)}</b></div><div class="stat"><span>Purify</span><b>${pct(r.pu,2)}</b></div><div class="stat"><span>In SPUS</span><b>${r.spus==null?'n/a':r.spus?'Yes':'No'}</b></div></div>
<h2>By standard</h2><div class="std">${stdRows}</div>
${r.fl.length?'<h2>Notes</h2><ul class="flags">'+r.fl.map(f=>`<li>${esc(f)}</li>`).join('')+'</ul>':''}
<div class="src">Balance sheet ${dmy(r.ao)}. Debt: ${esc(r.ds||'N/A')}. Data confidence ${r.cf}${r.cw.length?' ('+esc(r.cw.join('; '))+')':''}. Fail price = the price where debt reaches 30% of market cap (AAOIFI).</div></article>`}
let sector='All',strongOnly=false;
function list(){const el=R.filter(r=>r.el),secs=['All',...[...new Set(el.map(r=>r.sec))].sort()];const rows=el.filter(r=>(sector=='All'||r.sec==sector)&&(!strongOnly||r.sg)).sort((a,b)=>(b.mc||0)-(a.mc||0));
return `<section class="card"><div><h2 style="margin:0">Eligible today</h2><div class="note">${el.length} stocks pass all 3 market-cap standards. ${el.filter(r=>r.sg).length} of them are <b>Strong</b>: they also pass the asset-based ones. Tap a stock for details.</div></div>
<div class="chips" role="group" aria-label="Strength"><button class="chip" data-strong="0" aria-pressed="${!strongOnly}">All eligible</button><button class="chip" data-strong="1" aria-pressed="${strongOnly}">Strong only</button></div>
<div class="chips" role="group" aria-label="Sector">${secs.map(s=>`<button class="chip" data-sec="${esc(s)}" aria-pressed="${s==sector}">${esc(s)}</button>`).join('')}</div>
<div class="note">${rows.length} shown</div>
<div class="list">${rows.map(r=>`<button class="li" data-s="${esc(r.s)}"><span class="tk">${esc(r.s)}</span><span class="nm">${esc(r.n)}</span>${r.sg?'<span class="pill ok">Strong</span>':''}<span class="pill ${scls(r.st)}">${r.st=='Price-dependent'?'Price-dep.':r.st}</span></button>`).join('')}</div></section>`}
function show(){const s=symOf(location.hash.slice(1));$('#view').innerHTML=s?card(BY[s]):list();if(s){$('#back').onclick=()=>{location.hash=''}}}
$('#view').addEventListener('click',e=>{const b=e.target.closest('[data-s]');if(b){location.hash=hashOf(b.dataset.s);window.scrollTo(0,0);return}const c=e.target.closest('[data-sec]');if(c){sector=c.dataset.sec;show();return}const g=e.target.closest('[data-strong]');if(g){strongOnly=g.dataset.strong=='1';show()}});
function search(){const q=$('#q').value.trim().toUpperCase(),h=$('#hits');if(!q){h.hidden=true;return}
const ex=R.filter(r=>r.s==q),st=R.filter(r=>r.s!=q&&r.s.startsWith(q)),nm=R.filter(r=>!r.s.startsWith(q)&&r.n.toUpperCase().includes(q));
const hits=[...ex,...st.sort((a,b)=>(b.mc||0)-(a.mc||0)),...nm.sort((a,b)=>(b.mc||0)-(a.mc||0))].slice(0,8);
h.innerHTML=hits.length?hits.map(r=>`<button data-s="${esc(r.s)}"><span class="tk">${esc(r.s)}</span><span class="nm">${esc(r.n)}</span><span class="pill ${r.el?'ok':'no'}">${r.el?(r.sg?'✓ Strong':'✓ Eligible'):'✕ No'}</span></button>`).join(''):'<button disabled><span class="nm">Not in the list. It may be under US$500M or not a US-listed stock.</span></button>';h.hidden=false}
$('#q').addEventListener('input',search);$('#q').addEventListener('keydown',e=>{if(e.key=='Enter'){const b=$('#hits button[data-s]');if(b)b.click()}});
$('#hits').addEventListener('click',e=>{const b=e.target.closest('[data-s]');if(!b)return;$('#q').value='';$('#hits').hidden=true;location.hash=hashOf(b.dataset.s);$('#q').blur();window.scrollTo(0,0)});
document.addEventListener('click',e=>{if(!e.target.closest('.search'))$('#hits').hidden=true});
window.addEventListener('hashchange',show);show();
</script>"""


def main():
    p = json.loads((ROOT / "data" / "screened.json").read_text(encoding="utf-8"))
    data = {"built": p["meta"]["built"], "rows": [slim(r) for r in p["rows"]]}
    html = PAGE.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    (ROOT / "lookup.html").write_text(html, encoding="utf-8")
    print(f"lookup.html {len(html) / 1024:.0f} KB, {len(data['rows'])} stocks, {sum(r['el'] for r in data['rows'])} eligible")


if __name__ == "__main__":
    main()
