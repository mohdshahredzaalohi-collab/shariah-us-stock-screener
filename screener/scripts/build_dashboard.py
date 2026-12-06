"""Build dashboard.html (single offline file, no external dependencies) and whatsapp_summary.txt from data/screened.json.

Holdings come from files the morning job already wrote, so this script opens no trade connection:
my_holdings.json (optional: your own holdings file) and bots/paper/ledger.json (Paper Trading).
"""
import os
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Optional private companion project (holdings, sector rules, exclusions). Set SCREENER_EXTRA to its folder; absent = skipped.
_NEW = Path(os.environ.get("SCREENER_EXTRA", "__none__"))
BOTS = _NEW if _NEW.is_dir() else _NEW


def dmy(iso):
    try:
        return datetime.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(iso) if iso else "N/A"


def holdings(rows):
    by = {r["sym"]: r for r in rows}
    if not (BOTS / "my_holdings.json").is_file():  # optional private files (SCREENER_EXTRA); a public run has none
        return {"real": [], "real_exported": None, "paper": [], "paper_session": "N/A"}
    real = json.loads((BOTS / "my_holdings.json").read_text(encoding="utf-8"))
    exported = datetime.fromisoformat(real["exported_at"]).astimezone(timezone(timedelta(hours=8))).strftime("%d/%m/%Y %H:%M MYT")
    led = json.loads((BOTS / "bots" / "paper" / "ledger.json").read_text(encoding="utf-8"))
    held = {}
    for bot, b in led["bots"].items():
        for t, p in b["positions"].items():
            x = held.setdefault(t, {"sym": t, "qty": 0, "bots": []})
            x["qty"] += p["qty"]
            x["bots"].append(bot)
    out = []
    for t, x in sorted(held.items()):
        r = by.get(t)
        if r is None:
            status, why = "Not screened", "Outside the S&P 500 list" if t != "SPUS" else "Shariah ETF, not a stock in this screen"
        elif r["ban"]:
            status, why = "Exit / purify", "On your Shariah exclusion list"
        elif r["grade"] == "N/A":
            status, why = "Check", "Debt not confirmed, so no grade"
        elif r["grade"] != "A":
            status, why = "Exit / purify", f"Grade {r['grade']} is below the A threshold"
        elif not (r["std"]["DJIM"] is True and r["std"]["SP"] is True):
            failed = [n for k, n in (("DJIM", "DJIM"), ("SP", "S&P")) if r["std"][k] is not True]
            status, why = "Exit / purify", f"Fails {' and '.join(failed)} (rule: all 3 market-cap standards)"
        elif r["suspect"]:
            status, why = "Check", "Debt figure looks understated"
        elif r["stab"] == "Price-dependent":
            status, why = "Watch", "Passes, but depends on the share price"
        elif r["strong"]:
            status, why = "OK", "Strong: passes all 6 counted standards"
        else:
            status, why = "OK", "Eligible: passes all 3 market-cap standards; fails the asset-based ones"
        out.append({**x, "acct": "Paper", "grade": r["grade"] if r else "N/A", "stab": r["stab"] if r else "N/A",
                    "price": r["price"] if r else None, "fail": r["fail"] if r else None, "cushion": r["cushion"] if r else None,
                    "purif": r["purif"] if r else None, "status": status, "why": why})
    return {"real": real["rows"], "real_exported": exported, "paper": out, "paper_session": dmy(led["last_session"])}


TEMPLATE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shariah US Stock Screener</title><style>
:root{--bg:#f7f7f5;--card:#fff;--ink:#1c1d1f;--sec:#55585e;--mut:#7b7f86;--line:#e3e3df;--head:#f0f0ec;--acc:#1f5f8b;
--good:#17693a;--goodb:#e3f3e8;--warn:#8a5a00;--warnb:#fbf0d9;--bad:#a4262c;--badb:#fbe6e6;--na:#5f6368;--nab:#ececea}
@media (prefers-color-scheme:dark){:root{--bg:#17181a;--card:#1f2124;--ink:#ecedee;--sec:#b4b7bc;--mut:#8f939a;--line:#34373b;--head:#2a2c30;--acc:#7cb8e0;
--good:#6fd094;--goodb:#17331f;--warn:#e7b95c;--warnb:#3a2d10;--bad:#f28b8b;--badb:#3d1c1c;--na:#b4b7bc;--nab:#2e3034}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 "Segoe UI",system-ui,Arial,sans-serif}
header{padding:16px 20px 0}h1{margin:0;font-size:20px;font-weight:650}.sub{color:var(--sec);font-size:13px}
.note{margin:10px 20px 0;padding:8px 12px;background:var(--warnb);color:var(--ink);border-radius:6px;font-size:13px}
nav{display:flex;gap:2px;margin:14px 20px 0;border-bottom:1px solid var(--line);flex-wrap:wrap}
nav button{background:none;border:0;border-bottom:2px solid transparent;padding:8px 14px;font:inherit;color:var(--sec);cursor:pointer}
nav button.on{color:var(--ink);border-color:var(--acc);font-weight:600}nav button:focus-visible,select:focus-visible,input:focus-visible,th:focus-visible{outline:2px solid var(--acc);outline-offset:1px}
main{padding:14px 20px 40px}section{display:none}section.on{display:block}
.tiles{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}.tile{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 14px;min-width:92px}
.tile b{display:block;font-size:20px;font-weight:650;font-variant-numeric:tabular-nums}.tile span{color:var(--sec);font-size:12px}
.filters{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px}select,input{font:inherit;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:6px;padding:5px 8px}
.count{color:var(--sec);font-size:13px;margin-left:auto}.wrap{overflow:auto;background:var(--card);border:1px solid var(--line);border-radius:8px;max-height:72vh}
table{border-collapse:collapse;width:100%;font-size:13px}th{position:sticky;top:0;background:var(--head);text-align:right;font-weight:600;padding:6px 8px;white-space:nowrap;cursor:pointer;user-select:none;z-index:1}
td{padding:5px 8px;border-top:1px solid var(--line);text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.l{text-align:left}.c{text-align:center}
tbody tr.row{cursor:pointer}tbody tr.row:hover{background:var(--head)}td.name{max-width:190px;overflow:hidden;text-overflow:ellipsis}
.t{font-weight:700}.y{color:var(--good)}.n{color:var(--bad)}.q{color:var(--mut)}
.pill{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600}.good{background:var(--goodb);color:var(--good)}.warn{background:var(--warnb);color:var(--warn)}.bad{background:var(--badb);color:var(--bad)}.na{background:var(--nab);color:var(--na)}
.detail td{white-space:normal;text-align:left;background:var(--head);padding:10px 14px;color:var(--sec)}.detail b{color:var(--ink);font-weight:600}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:4px 18px}
.flag{color:var(--warn);font-size:12px}h2{font-size:16px;margin:18px 0 6px}h2:first-child{margin-top:0}p{margin:6px 0;max-width:900px}.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px;margin-bottom:12px}
.card table th{position:static;cursor:default}.card td,.card th{white-space:normal}ul{margin:6px 0;padding-left:20px;max-width:900px}li{margin:3px 0}
@media print{@page{size:landscape}.wrap{max-height:none;overflow:visible}nav,.filters{display:none}}
</style></head><body>
<header><h1>Shariah US Stock Screener</h1><div class="sub" id="asof"></div></header>
<div class="note"><b>Screening tool, not a fatwa.</b> Every ✓ and ✕ is <b>our own calculation</b>, applying each standard's published ratios to public data. It isn't the official MSCI, S&amp;P, FTSE or other index result, a religious ruling or investment advice. You decide and place real trades yourself.</div>
<nav role="tablist"><button data-t="screener" class="on">Screener</button><button data-t="setups">Setups today</button><button data-t="holdings">Holdings</button><button data-t="method">Methodology &amp; sources</button></nav>
<main>
<section id="screener" class="on"><div class="tiles" id="tiles"></div><div class="card" id="changes"></div>
<div class="filters"><input id="q" placeholder="Search ticker or name" aria-label="Search"><select id="fSector" aria-label="Sector"></select><select id="fGrade" aria-label="Grade"></select><select id="fStab" aria-label="Stability"></select><select id="fEtf" aria-label="ETF cross-check"><option value="">ETF cross-check: all</option><option value="disc">Disagrees with SPUS</option><option value="in">In SPUS</option><option value="out">Not in SPUS</option></select><select id="fFlag" aria-label="Data"><option value="">Data: all</option><option value="na">Debt N/A</option><option value="old">Debt from older filing</option><option value="sus">Debt looks understated</option><option value="yf">Debt from yfinance</option></select><select id="fConf" aria-label="Data confidence"><option value="">Confidence: all</option><option>High</option><option>Medium</option><option>Low</option></select><span class="count" id="count"></span></div>
<div class="wrap"><table id="tbl"><thead><tr id="hdr"></tr></thead><tbody id="body"></tbody></table></div>
<p class="sub">✓ pass · ✕ fail · – N/A (missing input, not counted either way). <b>Pass</b> = standards passed out of the 6 counted (AAOIFI, MSCI, FTSE, DJIM, S&amp;P, SC) that could be tested. <b>Confidence</b> rates the input data, not compliance. Click a row for sources and flags. Click a heading to sort.</p></section>
<section id="setups"><div class="card"><h2>Awaiting your strategy rules</h2><p>Entry, cut-loss and target are blank on purpose. CLAUDE.md says not to invent them. These stocks are eligible today: they pass all 3 market-cap standards (AAOIFI, DJIM, S&amp;P), aren't on your exclusion list, and have no debt warning. <b>Strong</b> ones also pass the 3 asset-based standards. They aren't buy signals.</p></div>
<div class="wrap"><table><thead><tr><th class="l">Ticker</th><th class="l">Name</th><th class="l">Sector</th><th>Price</th><th class="c">Stability</th><th>Cushion</th><th>Entry</th><th>Cut-loss</th><th>Target</th></tr></thead><tbody id="setupBody"></tbody></table></div></section>
<section id="holdings"><div class="card"><h2>Real account</h2><p id="realNote"></p></div><div class="card"><h2>Paper Trading</h2><p id="paperNote"></p></div>
<div class="wrap"><table><thead><tr><th class="l">Ticker</th><th class="l">Bots</th><th>Qty</th><th>Price</th><th class="c">Grade</th><th class="c">Stability</th><th>Fail price</th><th>Cushion</th><th>Purify %</th><th class="c">Status</th><th class="l">Why</th></tr></thead><tbody id="holdBody"></tbody></table></div></section>
<section id="method"><div class="card"><h2>The 8 standards</h2><table><thead><tr><th class="l">Standard</th><th class="l">Debt</th><th class="l">Cash / interest-bearing</th><th class="l">Receivables</th><th class="l">Denominator</th><th class="l">Checked against the rulebook (06/11/2026)</th></tr></thead><tbody>
<tr><td class="l">AAOIFI</td><td class="l">&lt; 30%</td><td class="l">&lt; 30%</td><td class="l">–</td><td class="l">Current market cap</td><td class="l">Not confirmed: AAOIFI Standard 21 isn't free online. Screeners agree on 30% / 30% / 5% income, but some use a 12-month average cap.</td></tr>
<tr><td class="l">MSCI Islamic</td><td class="l">&lt; 33.33%</td><td class="l">&lt; 33.33%</td><td class="l">Cash + receivables &lt; 33.33%</td><td class="l">Total assets</td><td class="l">Confirmed: MSCI methodology, May 2025. A proposal to raise cash + receivables to 70% wasn't in force then.</td></tr>
<tr><td class="l">FTSE Shariah</td><td class="l">&lt; 33.333%</td><td class="l">&lt; 33.333%</td><td class="l">Cash + receivables &lt; 50%</td><td class="l">Total assets</td><td class="l">Confirmed: FTSE Yasaar ground rules. Income &lt; 5%.</td></tr>
<tr><td class="l">DJIM</td><td class="l">&lt; 33%</td><td class="l">– (retired 2023)</td><td class="l">– (retired 2023)</td><td class="l">24-month average market cap</td><td class="l">Mostly confirmed: S&amp;P DJI 2023 change (24-month average, cash and receivables dropped). The September 2026 document couldn't be downloaded.</td></tr>
<tr><td class="l">S&amp;P Shariah</td><td class="l">&lt; 33%</td><td class="l">&lt; 33%</td><td class="l">&lt; 49%</td><td class="l">36-month average market cap</td><td class="l"><b>Not confirmed.</b> An S&amp;P announcement dated 20/08/2026 may have cut debt and cash to &lt; 30%. Its PDF couldn't be downloaded, and SPUS holdings don't settle it (about 10 stocks differ).</td></tr>
<tr><td class="l">SC Malaysia</td><td class="l">&lt; 33%</td><td class="l">&lt; 33%</td><td class="l">–</td><td class="l">Total assets</td><td class="l">Confirmed: SC FAQ. Business activity 5% and 20% tiers. Islamic debt and Islamic cash don't count.</td></tr>
<tr><td class="l">Pakistan KMI (reference)</td><td class="l">&lt; 33%</td><td class="l">Non-compliant investments &lt; 33%: no data, not tested</td><td class="l">–</td><td class="l">Total assets</td><td class="l">Confirmed: debt cut from 37% to 33% on 26/02/2026. CLAUDE.md said investments &lt; 30%, but the rule is 33% (30% was only suggested).</td></tr>
<tr><td class="l">Indonesia DSN-MUI (reference)</td><td class="l">&lt; 45%</td><td class="l">–</td><td class="l">Non-halal income &lt; 5%</td><td class="l">Total assets</td><td class="l"><b>Changed:</b> POJK 8/2025 cut non-halal income from 10% to 5% (in force a year after it was issued). Debt falls from 45% to 33% gradually over 10 years. The yearly steps weren't found, so 45% is kept.</td></tr></tbody></table>
<h2>Grade, pass count, confidence, stability, fail price</h2><ul><li><b>Eligible</b> (the default rule, 06/11/2026) means passing all 3 market-cap standards (AAOIFI, DJIM and S&amp;P), not on the exclusion list, and no debt warning. <b>Strong</b> means eligible and also passing all 3 asset-based standards (MSCI, FTSE and SC Malaysia). Those three use nearly the same test on total assets, so they're treated as one family, not three votes.</li><li><b>Pass count</b> shows how many of the 6 counted standards a stock passes, for example 5/6. It sits alongside the grade, which still comes from the strictest standard passed. So 5/6 with Grade B means only AAOIFI failed.</li>
<li><b>Confidence</b> rates the data. High: SEC figures at the latest date, Nasdaq.com market cap, nothing missing. Medium: older filing, yfinance or share-count estimates, or a missing input. Low: debt looks understated, debt counted as zero because none was reported, short price history, or no grade.</li><li><b>A</b> passes AAOIFI. <b>B</b> fails AAOIFI, passes MSCI or FTSE. <b>C</b> passes only DJIM, S&amp;P or SC. <b>D</b> passes only DSN-MUI, or none. <b>N/A</b> means a missing input stops the grade being decided.</li>
<li><b>AAOIFI fail price</b> = debt ÷ 0.30 ÷ shares. <b>Cushion</b> = (price − fail price) ÷ price.</li>
<li><b>Stable</b> passes AAOIFI on market cap, has debt under 33% of assets, and a cushion of at least 20%. <b>Price-dependent</b> passes AAOIFI, but debt is 33%+ of assets or the cushion is under 20%. <b>Fails</b> fails AAOIFI or the business screen.</li>
<li><b>Purification %</b> = interest income ÷ revenue, the only non-compliant income measured. Multiply by the dividend per share.</li></ul>
<h2>Sources</h2><ul id="sources"></ul>
<h2>Judgement calls to review</h2><ul><li>GICS exclusions follow CLAUDE.md. "Capital Markets" is read as Asset Management, Investment Banking and Financial Exchanges. Consumer Finance and Multi-Sector Holdings are excluded too.</li>
<li>Named exclusions: Hormel (HRL) and Tyson (TSN), both for pork. Flagged but not excluded: captive finance arms (F, GM, CAT, DE, PCAR), payments, defence, hotels, restaurants and entertainment, because the filing data doesn't split that revenue.</li>
<li>"Passes MSCI/FTSE" for Grade B is read as passes either one.</li><li>"Both bases" for Stable is read as the AAOIFI market-cap tests plus debt under 33% of assets.</li></ul>
<h2>Known limits</h2><ul><li>Average market cap uses past monthly closes × today's share count, as CLAUDE.md specifies. It ignores past buybacks and issuance.</li>
<li>Only interest income is measured for non-compliant revenue. Alcohol, pork or other lines inside a company aren't visible, so the ETF cross-check matters.</li>
<li>Fail price tests debt only. A cash-rich stock can breach the cash test first, and those rows are flagged with the cash breach price.</li>
<li>Some debt is from the last 10-K, because the company's 10-Q doesn't tag long-term debt. Those rows are flagged, and the date is in the row detail.</li>
<li>When the SEC data had only partial debt or no debt tag, debt comes from yfinance's balance sheet (approved 06/11/2026). That counts borrowings only, because yfinance mixes operating and finance leases together. "No debt reported" counts as zero and is flagged.</li></ul></div></section>
</main><script>
const D=__DATA__;const R=D.rows,$=s=>document.querySelector(s);
const fmt=(v,d=2)=>v==null?'N/A':v.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const pct=(v,d=1)=>v==null?'N/A':(v*100).toFixed(d)+'%';const bn=v=>v==null?'N/A':'$'+(v/1000).toLocaleString('en-US',{maximumFractionDigits:v<10000?2:1})+'B';
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const dmy=s=>{if(!s)return'N/A';const m=/^(\d{4})-(\d\d)-(\d\d)/.exec(s);return m?`${m[3]}/${m[2]}/${m[1]}`:s};
const gp=g=>`<span class="pill ${g=='A'?'good':g=='B'?'warn':g=='N/A'?'na':'bad'}">${g}</span>`;
const sp=s=>`<span class="pill ${s=='Stable'?'good':s=='Price-dependent'?'warn':s=='Fails'?'bad':'na'}">${s}</span>`;
const hp=s=>`<span class="pill ${s=='OK'?'good':s=='Watch'||s=='Check'?'warn':s=='Exit / purify'?'bad':'na'}">${s}</span>`;
const tick=v=>v===true?'<span class="t y" title="Pass">✓</span>':v===false?'<span class="t n" title="Fail">✕</span>':'<span class="q" title="N/A">–</span>';
$('#asof').textContent=`Built ${D.meta.built} · US stocks above $500M (${R.length.toLocaleString()} tickers) · Prices: Nasdaq.com · SPUS holdings ${D.meta.spus_date}`;
const STD=[['AAOIFI','AAOIFI'],['MSCI','MSCI'],['FTSE','FTSE'],['DJIM','DJIM'],['SP','S&P'],['SC','SC'],['KMI','KMI*'],['DSN','DSN*']];
const cp=c=>`<span class="pill ${c=='High'?'good':c=='Medium'?'warn':'bad'}">${c}</span>`;
const COLS=[['sym','Ticker','l'],['name','Name','l'],['sector','Sector','l'],['grade','Grade','c'],['n_pass','Pass','c'],['conf','Confidence','c'],['stab','Stability','c'],['price','Price'],['fail','Fail price'],['cushion','Cushion'],['dm','Debt/Mcap'],['da','Debt/Assets'],['mcap','Mcap'],...STD.map(s=>['s_'+s[0],s[1],'c']),['spus','SPUS','c'],['purif','Purify %']];
let sortK='mcap',sortD=-1,open=null;
$('#hdr').innerHTML=COLS.map(c=>`<th class="${c[2]||''}" data-k="${c[0]}" tabindex="0" title="Sort">${c[1]}</th>`).join('');
const opts=(el,label,vals)=>{el.innerHTML=`<option value="">${label}: all</option>`+vals.map(v=>`<option>${esc(v)}</option>`).join('')};
opts($('#fSector'),'Sector',[...new Set(R.map(r=>r.sector))].sort());opts($('#fGrade'),'Grade',['A','B','C','D','N/A']);opts($('#fStab'),'Stability',['Stable','Price-dependent','Fails','N/A']);
const cnt=(f)=>R.filter(f).length;
$('#tiles').innerHTML=[['Eligible',cnt(r=>r.eligible)],['Strong',cnt(r=>r.strong)],['Grade A',cnt(r=>r.grade=='A')],['Grade B',cnt(r=>r.grade=='B')],['Grade C',cnt(r=>r.grade=='C')],['Grade D',cnt(r=>r.grade=='D')],['No grade (N/A)',cnt(r=>r.grade=='N/A')],['Stable',cnt(r=>r.stab=='Stable')],['Price-dependent',cnt(r=>r.stab=='Price-dependent')],['Disagree with SPUS',cnt(r=>r.disc)]].map(t=>`<div class="tile"><b>${t[1]}</b><span>${t[0]}</span></div>`).join('');
const val=(r,k)=>k.startsWith('s_')?({true:2,null:1,false:0}[r.std[k.slice(2)]]):k=='grade'?'ABCD'.indexOf(r.grade)<0?9:'ABCD'.indexOf(r.grade):k=='spus'?(r.spus?1:0):k=='conf'?['Low','Medium','High'].indexOf(r.conf):k=='n_pass'?r.n_pass+r.n_known/10:r[k];
function detail(r){return `<tr class="detail"><td colspan="${COLS.length}"><div class="grid">
<div><b>Debt</b> ${r.debt==null?'N/A':'$'+fmt(r.debt,0)+'M'}<br>${esc(r.debt_src)}</div><div><b>Total assets</b> ${r.assets==null?'N/A':'$'+fmt(r.assets,0)+'M'}<br>Balance sheet ${dmy(r.asof)} (${esc(r.form||'N/A')}), CIK ${r.cik}</div>
<div><b>Cash + ST investments</b> ${r.cash==null?'N/A':'$'+fmt(r.cash,0)+'M'}<br><b>Receivables</b> ${r.recv==null?'N/A':'$'+fmt(r.recv,0)+'M'}</div>
<div><b>24-mo avg cap</b> ${bn(r.a24)}<br><b>36-mo avg cap</b> ${bn(r.a36)}</div><div><b>Revenue</b> ${r.rev==null?'N/A':'$'+fmt(r.rev,0)+'M'}<br><b>Interest income</b> ${r.intinc==null?'N/A':'$'+fmt(r.intinc,0)+'M'} (${esc(r.inc_asof?dmy(r.inc_asof):'')})</div>
<div><b>Industry</b> ${esc(r.sub)}<br><b>Business screen</b> ${r.biz?'Pass':'Fail'}${r.biz_note?': '+esc(r.biz_note):''}</div></div>
<p><b>Data confidence: ${r.conf}</b>${r.conf_why.length?' ('+esc(r.conf_why.join('; '))+')':''}</p>${r.disc?`<p class="flag">⚑ ${esc(r.disc)}</p>`:''}${r.flags.map(f=>`<div class="flag">⚑ ${esc(f)}</div>`).join('')}</td></tr>`}
function draw(){const q=$('#q').value.trim().toLowerCase(),s=$('#fSector').value,g=$('#fGrade').value,t=$('#fStab').value,e=$('#fEtf').value,f=$('#fFlag').value,cf=$('#fConf').value;
let x=R.filter(r=>(!q||r.sym.toLowerCase().includes(q)||r.name.toLowerCase().includes(q))&&(!s||r.sector==s)&&(!g||r.grade==g)&&(!t||r.stab==t)&&(!e||(e=='disc'?r.disc:e=='in'?r.spus:!r.spus))&&(!f||(f=='na'?r.debt==null:f=='old'?r.debt_status=='last_10k':f=='yf'?r.debt_status=='yfinance':r.suspect))&&(!cf||r.conf==cf));
x.sort((a,b)=>{const u=val(a,sortK),v=val(b,sortK);if(u==null&&v==null)return 0;if(u==null)return 1;if(v==null)return -1;return(u>v?1:u<v?-1:0)*sortD});
$('#count').textContent=`${x.length} of ${R.length} shown`;
$('#body').innerHTML=x.map(r=>`<tr class="row" data-s="${esc(r.sym)}"><td class="l"><b>${esc(r.sym)}</b>${r.flags.length||r.disc?' <span class="flag" title="Has flags">⚑</span>':''}</td><td class="l name" title="${esc(r.name)}">${esc(r.name)}</td><td class="l">${esc(r.sector)}</td><td class="c">${gp(r.grade)}</td><td class="c">${r.n_pass}/${r.n_known}${r.n_known<6?' <span class="q" title="Standards that could not be tested">('+(6-r.n_known)+' N/A)</span>':''}</td><td class="c">${cp(r.conf)}</td><td class="c">${sp(r.stab)}</td><td>${r.price==null?'N/A':'$'+fmt(r.price)}</td><td>${r.fail==null?'N/A':'$'+fmt(r.fail)}</td><td>${pct(r.cushion)}</td><td>${pct(r.dm)}</td><td>${pct(r.da)}</td><td>${bn(r.mcap)}</td>${STD.map(k=>`<td class="c">${tick(r.std[k[0]])}</td>`).join('')}<td class="c">${r.spus?'Yes':'No'}</td><td>${pct(r.purif,2)}</td></tr>${open==r.sym?detail(r):''}`).join('');}
document.querySelectorAll('.filters input,.filters select').forEach(el=>el.addEventListener('input',draw));
const sortBy=k=>{if(sortK==k)sortD=-sortD;else{sortK=k;sortD=['sym','name','sector','grade','stab'].includes(k)?1:-1}draw()};
$('#hdr').addEventListener('click',e=>{const k=e.target.dataset.k;if(k)sortBy(k)});$('#hdr').addEventListener('keydown',e=>{if(e.key=='Enter'&&e.target.dataset.k)sortBy(e.target.dataset.k)});
$('#body').addEventListener('click',e=>{const tr=e.target.closest('tr.row');if(tr){open=open==tr.dataset.s?null:tr.dataset.s;draw()}});
document.querySelectorAll('nav button').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('nav button,section').forEach(n=>n.classList.remove('on'));b.classList.add('on');$('#'+b.dataset.t).classList.add('on')}));
$('#setupBody').innerHTML=R.filter(r=>r.eligible).sort((a,b)=>(b.mcap||0)-(a.mcap||0)).map(r=>`<tr><td class="l"><b>${esc(r.sym)}</b></td><td class="l">${esc(r.name)}</td><td class="l">${esc(r.sector)}</td><td>$${fmt(r.price)}</td><td class="c">${sp(r.stab)}</td><td>${pct(r.cushion)}</td><td class="q">Awaiting rules</td><td class="q">Awaiting rules</td><td class="q">Awaiting rules</td></tr>`).join('');
const H=D.holdings;$('#realNote').textContent=H.real.length?`${H.real.length} positions in the export of ${H.real_exported}.`:`No real-account positions in the export of ${H.real_exported}. This reads the file your morning job writes, so no trade connection was opened.`;
$('#paperNote').textContent=`From the bots' ledger, last session ${H.paper_session}. Threshold: all 3 market-cap standards (Strong also passes the asset-based ones). Your bots currently use a different Shariah screen (SP Funds ETF holdings), so disagreements below are expected. Nothing here changes the bots.`;
$('#holdBody').innerHTML=H.paper.map(p=>`<tr><td class="l"><b>${esc(p.sym)}</b></td><td class="l">${esc(p.bots.join(', '))}</td><td>${p.qty}</td><td>${p.price==null?'N/A':'$'+fmt(p.price)}</td><td class="c">${gp(p.grade)}</td><td class="c">${sp(p.stab)}</td><td>${p.fail==null?'N/A':'$'+fmt(p.fail)}</td><td>${pct(p.cushion)}</td><td>${pct(p.purif,2)}</td><td class="c">${hp(p.status)}</td><td class="l">${esc(p.why)}</td></tr>`).join('');
const C=D.meta.changes;$('#changes').innerHTML=!C.since?'<h2>Changes</h2><p>This is the first saved day. From the next run, grade, stability and eligibility changes since the previous day show here.</p>':
`<h2>Changes since ${dmy(C.since)}</h2>`+(C.items.length?`<table><thead><tr><th class="l">Ticker</th><th class="l">Name</th><th class="l">What</th><th class="l">From</th><th class="l">To</th></tr></thead><tbody>${C.items.map(i=>`<tr><td class="l"><b>${esc(i.sym)}</b></td><td class="l">${esc(i.name)}</td><td class="l">${esc(i.what)}</td><td class="l">${esc(i.from)}</td><td class="l">${esc(i.to)}</td></tr>`).join('')}</tbody></table>`:'<p>No grade, stability or eligibility changes.</p>');
$('#sources').innerHTML=D.meta.sources.map(s=>`<li>${esc(s)}</li>`).join('');draw();
</script></body></html>"""


def whatsapp(rows, hold, meta):
    g = Counter(r["grade"] for r in rows)
    s = Counter(r["stab"] for r in rows)
    elig = [r for r in rows if r["eligible"]]
    stable = sorted((r for r in elig if r["stab"] == "Stable"), key=lambda r: -(r["mcap"] or 0))[:10]
    na = g["N/A"]
    old = sum(r["debt_status"] == "last_10k" for r in rows)
    sus = sum(r["suspect"] and r["grade"] == "A" for r in rows)
    dis = sum(bool(r["disc"]) for r in rows)
    alert = [p for p in hold["paper"] if p["status"] == "Exit / purify"]
    check = [p for p in hold["paper"] if p["status"] == "Check"]
    L = [f"🕌 *Shariah US Stock Screener: Shariah Screen*", f"📅 {meta['built']}", "",
         f"📊 *US stocks above $500M: {len(rows):,}*", f"🟢 A: {g['A']}", f"🟡 B: {g['B']}", f"🟠 C: {g['C']}", f"🔴 D: {g['D']}", f"⚪ No grade: {g['N/A']}", "",
         f"🛡️ *Stability*", f"Stable: {s['Stable']}", f"Price-dependent: {s['Price-dependent']}", f"Fails: {s['Fails']}", "",
         f"✅ *Eligible (all 3 market-cap standards): {len(elig)}*", f"💪 *Strong (also asset-based): {sum(r['strong'] for r in rows)}*",
         "Largest eligible + Stable:"]
    L += [f"• {r['sym']} ${r['price']:,.2f} | fail ${r['fail']:,.2f} | cushion {r['cushion']:.0%}" for r in stable]
    ch = meta["changes"]
    L += ["", f"🔔 *Changes since {dmy(ch['since'])}*" if ch["since"] else "🔔 *Changes*"]
    if not ch["since"]:
        L += ["First saved day, so nothing to compare yet"]
    elif not ch["items"]:
        L += ["No grade, stability or eligibility changes"]
    else:
        L += [f"• {i['sym']}: {i['what']} {i['from']} → {i['to']}" for i in ch["items"][:12]]
        if len(ch["items"]) > 12:
            L += [f"• …and {len(ch['items']) - 12} more on the dashboard"]
    c = Counter(r["conf"] for r in rows)
    L += ["", f"📶 *Data confidence*: High {c['High']} · Medium {c['Medium']} · Low {c['Low']}"]
    L += ["", "💼 *Paper bots*"]
    L += [f"🔴 {p['sym']}: {p['why']}" for p in alert] or ["No exit/purify flags"]
    if check:
        L += [f"🟡 Check: {', '.join(p['sym'] for p in check)}"]
    L += ["", "⚠️ *Data notes*", f"• {na} tickers: data missing, no grade", f"• {old} use debt from an older filing", f"• {sum(r['debt_status'] == 'yfinance' for r in rows)} use debt from yfinance", f"• {sus} Grade A blocked: debt looks understated",
          f"• {dis} disagree with SPUS ({meta['spus_date']})", "• HLAL file is out of date, not used", "• Setups: awaiting entry/exit rules", "",
          "• S&P limits not confirmed: may be 30%, not 33%", "",
          "_Our own calculation, not the official index results. Screening tool, not a fatwa. Not investment advice._"]
    return "\n".join(L)


def main():
    p = json.loads((ROOT / "data" / "screened.json").read_text(encoding="utf-8"))
    rows, meta = p["rows"], p["meta"]
    d = meta["spus_as_of"].split("/")
    meta["spus_date"] = f"{d[1]}/{d[0]}/{d[2]}"
    hold = holdings(rows)
    asofs = sorted(r["asof"] for r in rows if r["asof"])
    meta["sources"] = [
        f"Price and market cap: the Nasdaq.com screener (yfinance where it has none), pulled at build ({meta['built']}). Where it has no market cap (some REITs), price × SEC cover-page shares is used.",
        f"24/36-month averages: yfinance split-adjusted monthly closes to {dmy(meta['last_month'])} × today's shares.",
        f"Balance sheets: SEC data.sec.gov companyfacts, pulled 04/11/2026. Balance-sheet dates {dmy(asofs[0])} to {dmy(asofs[-1])}. Debt = LT debt + current portion + ST borrowings/CP + finance leases. data/sec_fin.csv is only a fallback.",
        f"ETF cross-check: SPUS official holdings dated {meta['spus_date']}. HLAL's published file is dated {meta['hlal_as_of']}, so it isn't used. UMMA/ISDU/MSCI USA Islamic weren't available.",
        "Universe: every stock on NYSE, Nasdaq and NYSE American with market cap of at least US$500M (Nasdaq Trader listings and the Nasdaq.com screener; the floor was US$2B until 07/11/2026). "
        "S&P 500 members use GICS sectors from data/sp500.csv. Others use yfinance industry names.",
        "Foreign filers without US-GAAP SEC data use yfinance financials, converted to US dollars at the day's rate.",
    ]
    html = TEMPLATE.replace("__DATA__", json.dumps({"meta": meta, "rows": rows, "holdings": hold}, ensure_ascii=False).replace("</", "<\\/"))
    (ROOT / "dashboard.html").write_text(html, encoding="utf-8")
    text = whatsapp(rows, hold, meta)
    (ROOT / "whatsapp_summary.txt").write_text(text, encoding="utf-8")
    print(f"dashboard.html {len(html) / 1024:.0f} KB")
    print(text.encode("ascii", "ignore").decode())


if __name__ == "__main__":
    main()
