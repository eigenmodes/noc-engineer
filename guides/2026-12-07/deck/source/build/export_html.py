# Builds one self-contained offline HTML of the deck: images inlined, arrow-key navigation, print = one slide per page.
# RTL note: slides are laid out LTR on purpose (rows written right-to-left, Hebrew wrapped in RLE/PDF), so the page stays dir=ltr.
import base64, json, re, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
P, OUT = ROOT / 'project', ROOT / 'export'
OUT.mkdir(exist_ok=True)
def data_uri(path): return 'data:image/png;base64,' + base64.b64encode(path.read_bytes()).decode()
logo, amap = data_uri(ROOT / 'assets/rafiki-logo.png'), data_uri(ROOT / 'assets/arch-map-he.png')
deck = json.loads((P / 'deck.json').read_text())
css = (P / 'deck.css').read_text()
fonts = ' '.join(f'<link rel="stylesheet" href="{f["href"]}">' for f in deck['faces'].values() if 'href' in f)
sections = []
for sid in deck['order']:
    h = (P / f'slides/{sid}.html').read_text()
    h = h.replace('/_blob/ba9149727fcb38bd9210e8bd6926c176', logo)
    h = re.sub(r'/_blob/[0-9a-f]{32}', amap, h)
    sections.append(h)
html = f'''<!doctype html>
<html lang="he"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{deck["title"]}</title>
{fonts}
<style>
* {{ margin: 0 }}
html, body {{ height: 100%; background: #0E0A08; overflow: hidden }}
body {{ font: 32px/1.2 'Heebo', Arial, 'Segoe UI', sans-serif }}
h1 {{ font-size: 96px; font-weight: 600 }} h2 {{ font-size: 64px; font-weight: 600 }} h3 {{ font-size: 44px; font-weight: 600 }}
x-shape, x-icon {{ display: block }} x-shape[kind=ellipse] {{ border-radius: 50% }}
aside {{ display: none !important }}
#stage {{ position: absolute; left: 50%; top: 50%; width: 1920px; height: 1080px; transform-origin: center }}
#stage > section {{ position: absolute; inset: 0; width: 1920px; height: 1080px; box-sizing: border-box; overflow: hidden; isolation: isolate; display: none }}
#stage > section.on {{ display: flex }}
#stage > section.cover.on, #stage > section.mapslide.on {{ display: block }}
#hud {{ position: fixed; bottom: 14px; left: 50%; transform: translateX(-50%); font: 14px Arial, sans-serif; color: #9C8A7A; user-select: none }}
@media print {{
  @page {{ size: 1920px 1080px; margin: 0 }}
  html, body {{ height: auto; overflow: visible; background: none }}
  #stage {{ position: static; transform: none !important; width: auto; height: auto }}
  #stage > section {{ position: relative; display: flex !important; break-after: page }}
  #stage > section.cover, #stage > section.mapslide {{ display: block !important }}
  #hud {{ display: none }}
  * {{ animation: none !important }}
}}
</style>
<style>{css}</style>
<style>
/* page numbers are set by script: CSS counters skip hidden slides */
.pg::before {{ content: none }}
/* Hebrew-capable fallbacks for machines without the web fonts (closed network) */
body, p, div {{ font-family: 'Heebo', Arial, 'Segoe UI', sans-serif }}
h1, h2, h3, .num, .sn, .st, .loopt, .tlt, .nn, .tdn, .tdt, .lr .n, .band, .cover .cs, .cover h1 {{ font-family: 'Frank Ruhl Libre', 'David', 'Times New Roman', serif }}
.k, .t, .codeline {{ font-family: 'JetBrains Mono', Consolas, 'Courier New', monospace }}
</style></head>
<body>
<div id="stage">
{''.join(sections)}
</div>
<div id="hud">← → מעבר בין שקפים · P הדפסה ל-PDF</div>
<script>
const S = [...document.querySelectorAll('#stage > section')]; let i = 0;
S.forEach((s, j) => {{ const pg = s.querySelector('.pg'); if (pg) pg.textContent = j + 1; }});
for (const s of S) for (const c of s.children) {{ if (getComputedStyle(c).position !== 'absolute') break; c.style.zIndex = -1; }}
function fit() {{ const k = Math.min(innerWidth / 1920, innerHeight / 1080);
  document.getElementById('stage').style.transform = `translate(-50%, -50%) scale(${{k}})`; }}
function show(n) {{ i = Math.max(0, Math.min(S.length - 1, n)); S.forEach((s, j) => s.classList.toggle('on', j === i));
  document.getElementById('hud').textContent = (i + 1) + ' / ' + S.length + '  ·  ← → מעבר  ·  P הדפסה'; history.replaceState(null, '', '#' + (i + 1)); }}
addEventListener('keydown', e => {{
  if (['ArrowLeft', 'PageDown', ' '].includes(e.key)) show(i + 1);      // RTL deck: left = next
  else if (['ArrowRight', 'PageUp'].includes(e.key)) show(i - 1);
  else if (e.key === 'Home') show(0); else if (e.key === 'End') show(S.length - 1);
  else if (e.key.toLowerCase() === 'p') print();
}});
addEventListener('click', e => show(e.clientX < innerWidth / 2 ? i + 1 : i - 1));
addEventListener('resize', fit); fit(); show((parseInt(location.hash.slice(1)) || 1) - 1);
</script>
</body></html>'''
(OUT / 'rafiki-noc-agent-architecture.html').write_text(html, encoding='utf-8')
print('ok', len(sections), round(len(html) / 1e6, 1), 'MB')
