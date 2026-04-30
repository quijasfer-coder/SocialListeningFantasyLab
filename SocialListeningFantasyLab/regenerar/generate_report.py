#!/usr/bin/env python3
"""
Genera un reporte HTML autocontenido a partir del dataset de Apify TikTok scraper.

Uso:
    python3 generate_report.py [input_json] [output_html]

Mejoras:
    - Deduplicación por URL del video (Apify duplica cuando un video matchea
      múltiples search queries simultáneamente).
    - Patrones de match más flexibles (variantes de hashtag con/sin tilde,
      plurales, @-menciones, typos comunes).
    - Checkbox global en el reporte para excluir posts 'otro' que recalcula
      todas las estadísticas.
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
INPUT = Path(
    sys.argv[1]
    if len(sys.argv) > 1
    else SCRIPT_DIR / 'data' / 'dataset.json'
)
OUTPUT = Path(
    sys.argv[2]
    if len(sys.argv) > 2
    else SCRIPT_DIR.parent / 'index.html'
)

# Patrones para inferir hashtag/keyword. Más flexibles que la versión anterior:
# ñ/n, plurales, variantes y @-menciones de la cuenta oficial.
PATTERNS = [
    # Hashtags principales
    ('#fantasylab', re.compile(r'#fantasy\s*lab\b', re.I)),
    ('#fantasylaab', re.compile(r'#fantasylaab\b', re.I)),
    # acepta: #museodelossueños / #museodelosueños / #museosdelossueños / #museodelossueñoscdmx
    ('#museodelossueños', re.compile(r'#museos?\s*de\s*los?\s*sue[ñn]os?(?:cdmx)?\b', re.I)),
    ('#dondeircdmx', re.compile(r'#dondeircdmx\b', re.I)),
    ('#mundodelossueños', re.compile(r'#mundodelossue[ñn]os\b', re.I)),

    # Keywords libres
    ('fantasy lab', re.compile(r'\bfantasy\s*lab\b', re.I)),
    ('museo de los sueños', re.compile(r'\bmuseos?\s+de\s+los?\s+sue[ñn]os?\b', re.I)),

    # Experiencia "Un viaje al Mictlán" de Fantasy Lab
    # Captura: #unviajealmictlan, #viajealmictlan, "un viaje al mictlán",
    # "viaje al mictlan" (con y sin tilde, con y sin "un" antepuesto)
    ('un viaje al mictlán', re.compile(r'#?(?:un\s*)?viaje\s*al\s*mictl[áa]n', re.I)),

    # @ menciones a la cuenta oficial
    ('@fantasylaab', re.compile(r'@fantasylaab\b', re.I)),
]


def infer_matches(text: str, account: str) -> list[str]:
    matches: list[str] = []
    if text:
        for label, pattern in PATTERNS:
            if pattern.search(text):
                matches.append(label)

    # #dondeircdmx es un hashtag GENÉRICO de recomendaciones de CDMX que usan
    # competidores (Mystika, IMMMU, Akari, etc.). Solo cuenta como match de
    # Fantasy Lab si el post ya tiene otra señal de marca. Si es la única
    # coincidencia, lo descartamos para que caiga a "otro".
    if matches == ['#dondeircdmx']:
        matches = []

    if not matches:
        if account == 'fantasylaab':
            return ['cuenta oficial']
        return ['otro']
    return matches


def main() -> None:
    with INPUT.open() as f:
        raw = json.load(f)

    # ---------------------------------------------------------------
    # Paso 1: deduplicar por webVideoUrl
    # ---------------------------------------------------------------
    seen_urls: dict[str, dict] = {}
    skipped_no_url = 0
    duplicates_removed = 0
    for r in raw:
        url = r.get('webVideoUrl')
        if not url:
            skipped_no_url += 1
            continue
        if url in seen_urls:
            duplicates_removed += 1
            continue
        seen_urls[url] = r

    deduped = list(seen_urls.values())

    # ---------------------------------------------------------------
    # Paso 2: normalizar y derivar campos
    # ---------------------------------------------------------------
    processed = []
    for r in deduped:
        iso = r.get('createTimeISO')
        if not iso:
            continue

        text = r.get('text') or ''
        account = r.get('authorMeta.name') or '—'
        matches = infer_matches(text, account)

        likes = r.get('diggCount', 0) or 0
        comments = r.get('commentCount', 0) or 0
        shares = r.get('shareCount', 0) or 0
        saves = r.get('collectCount', 0) or 0

        processed.append({
            'date': iso[:10],
            'monthKey': iso[:7],
            'year': iso[:4],
            'account': account,
            'avatar': r.get('authorMeta.avatar') or '',
            'views': r.get('playCount', 0) or 0,
            'likes': likes,
            'comments': comments,
            'shares': shares,
            'saves': saves,
            'engagement': likes + comments + shares + saves,
            'matched': matches,
            'link': r.get('webVideoUrl') or '',
            'caption': text,
            'duration': r.get('videoMeta.duration', 0) or 0,
        })

    processed.sort(key=lambda x: x['date'], reverse=True)

    # Métricas para imprimir resumen
    n_otro = sum(1 for p in processed if p['matched'] == ['otro'])
    n_explicit = len(processed) - n_otro

    data_json = json.dumps(processed, ensure_ascii=False, separators=(',', ':'))
    dates = sorted({p['date'] for p in processed})
    date_range = f"{dates[0]} → {dates[-1]}" if dates else '—'
    generated = datetime.now().strftime('%Y-%m-%d %H:%M')

    html = (HTML_TEMPLATE
            .replace('__DATA__', data_json)
            .replace('__TOTAL__', str(len(processed)))
            .replace('__RANGE__', date_range)
            .replace('__GENERATED__', generated)
            .replace('__DUPES__', str(duplicates_removed))
            .replace('__N_EXPLICIT__', str(n_explicit))
            .replace('__N_OTRO__', str(n_otro)))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(html, encoding='utf-8')

    size_kb = OUTPUT.stat().st_size / 1024
    print(f'✅ {OUTPUT.name} ({size_kb:.0f} KB)')
    print(f'   Raw records:        {len(raw)}')
    print(f'   Duplicados quitados: {duplicates_removed}')
    print(f'   Únicos finales:     {len(processed)}')
    print(f'   Match explícito:    {n_explicit}  ({100*n_explicit/len(processed):.0f}%)')
    print(f'   "Otro":             {n_otro}      ({100*n_otro/len(processed):.0f}%)')


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Reporte TikTok — Museo de los Sueños / Fantasy Lab</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.0/chart.umd.min.js"></script>
<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
:root {
  --bg: #0B1220;
  --bg-card: #111A2E;
  --bg-elev: #162033;
  --border: #1F2A40;
  --border-subtle: #172033;
  --text: #F1F5F9;
  --text-2: #94A3B8;
  --text-mute: #64748B;
  --green: #10B981;
  --blue: #3B82F6;
  --red: #EF4444;
  --amber: #F59E0B;
  --purple: #A78BFA;
}
html, body {
  background: var(--bg);
  color: var(--text);
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, system-ui, sans-serif;
  font-size: 14px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}
body { padding: 24px; max-width: 1400px; margin: 0 auto; }
header { padding-bottom: 24px; border-bottom: 1px solid var(--border-subtle); margin-bottom: 24px; }
h1 { font-size: 22px; font-weight: 600; }
h2 { font-size: 16px; font-weight: 600; margin-bottom: 16px; color: var(--text); }
.subtitle { color: var(--text-mute); margin-top: 6px; font-size: 13px; }
.meta-bar { display: flex; gap: 16px; margin-top: 12px; flex-wrap: wrap; font-size: 12px; color: var(--text-2); }
.meta-bar span strong { color: var(--text); font-weight: 600; }

/* Global toggle bar */
.global-bar {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 14px 18px;
  margin-bottom: 24px;
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}
.global-bar .switch {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  user-select: none;
}
.global-bar .switch input { display: none; }
.global-bar .switch .track {
  width: 36px;
  height: 20px;
  background: var(--bg-elev);
  border: 1px solid var(--border);
  border-radius: 10px;
  position: relative;
  transition: background 0.15s;
}
.global-bar .switch .track::after {
  content: '';
  position: absolute;
  top: 1px;
  left: 1px;
  width: 16px;
  height: 16px;
  background: var(--text-2);
  border-radius: 50%;
  transition: all 0.18s;
}
.global-bar .switch input:checked ~ .track {
  background: var(--green);
  border-color: var(--green);
}
.global-bar .switch input:checked ~ .track::after {
  left: 17px;
  background: white;
}
.global-bar .switch .label {
  font-size: 13px;
  font-weight: 500;
}
.global-bar .switch .label .sub { font-size: 11px; color: var(--text-mute); margin-left: 6px; font-weight: 400; }
.global-bar .info {
  font-size: 12px;
  color: var(--text-2);
  margin-left: auto;
}
.global-bar .info strong { color: var(--text); font-weight: 600; }

/* Stats cards */
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin-bottom: 32px;
}
.card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 16px;
}
.card .label { font-size: 12px; color: var(--text-2); margin-bottom: 6px; }
.card .value { font-size: 24px; font-weight: 600; }
.card .hint { font-size: 11px; color: var(--text-mute); margin-top: 4px; }

/* Section */
.section {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 24px;
}

/* Controls */
.controls { display: flex; gap: 10px; margin-bottom: 16px; flex-wrap: wrap; align-items: center; }
.controls input, .controls select {
  background: var(--bg-elev);
  border: 1px solid var(--border);
  color: var(--text);
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 13px;
  font-family: inherit;
  outline: none;
  transition: border-color 0.15s;
}
.controls input:focus, .controls select:focus { border-color: var(--blue); }
.controls input { min-width: 240px; }
.controls .count { color: var(--text-mute); font-size: 12px; margin-left: auto; }

/* Toggle buttons */
.toggle-group {
  display: inline-flex;
  background: var(--bg-elev);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 3px;
  flex-wrap: wrap;
}
.toggle-group button {
  background: transparent;
  border: none;
  color: var(--text-2);
  padding: 6px 12px;
  border-radius: 6px;
  cursor: pointer;
  font-family: inherit;
  font-size: 12px;
  font-weight: 500;
  transition: all 0.15s;
}
.toggle-group button:hover { color: var(--text); }
.toggle-group button.active { background: var(--blue); color: white; }

/* Table */
.table-wrap { overflow-x: auto; max-height: 600px; overflow-y: auto; border: 1px solid var(--border-subtle); border-radius: 8px; }
table { width: 100%; border-collapse: collapse; font-size: 12px; }
thead { position: sticky; top: 0; background: var(--bg-elev); z-index: 1; }
th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--border-subtle); white-space: nowrap; }
th {
  font-weight: 600; color: var(--text-2);
  text-transform: uppercase; font-size: 11px; letter-spacing: 0.04em;
  cursor: pointer; user-select: none;
}
th:hover { color: var(--text); }
th.sort-asc::after { content: ' ▲'; color: var(--blue); }
th.sort-desc::after { content: ' ▼'; color: var(--blue); }
tbody tr:hover { background: rgba(255, 255, 255, 0.02); }
td.num { text-align: right; font-variant-numeric: tabular-nums; }
td.account { display: flex; align-items: center; gap: 8px; }
td.account img { width: 22px; height: 22px; border-radius: 50%; background: var(--bg-elev); }
td .badge {
  display: inline-block;
  background: var(--bg-elev); border: 1px solid var(--border);
  padding: 2px 7px; border-radius: 4px;
  font-size: 10px; margin-right: 3px; margin-bottom: 2px;
  color: var(--text-2);
}
td .badge.tag { color: var(--blue); border-color: rgba(59, 130, 246, 0.3); }
td .badge.kw { color: var(--green); border-color: rgba(16, 185, 129, 0.3); }
td .badge.mention { color: var(--purple); border-color: rgba(167, 139, 250, 0.3); }
td .badge.official { color: var(--amber); border-color: rgba(245, 158, 11, 0.3); }
td.caption { max-width: 320px; overflow: hidden; text-overflow: ellipsis; color: var(--text-2); }
td a.link { color: var(--blue); text-decoration: none; font-weight: 500; }
td a.link:hover { text-decoration: underline; }
td a.account-link { color: var(--text); text-decoration: none; }
td a.account-link:hover { color: var(--blue); }

/* Chart */
.chart-wrap { position: relative; height: 320px; margin-bottom: 16px; }

/* Compare */
.compare-controls { display: flex; align-items: center; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; }
.compare-controls .vs { color: var(--text-mute); font-weight: 600; font-size: 13px; }
.compare-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
}
.compare-card {
  background: var(--bg-elev);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 16px;
}
.compare-card .metric { font-size: 11px; color: var(--text-2); text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 8px; }
.compare-card .row { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 6px; }
.compare-card .row .lbl { font-size: 11px; color: var(--text-mute); }
.compare-card .row .val { font-size: 16px; font-weight: 600; font-variant-numeric: tabular-nums; }
.compare-card .delta {
  margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--border-subtle);
  font-size: 14px; font-weight: 600;
  display: flex; justify-content: space-between; align-items: center;
}
.compare-card .delta.pos { color: var(--green); }
.compare-card .delta.neg { color: var(--red); }
.compare-card .delta.zero { color: var(--text-mute); }
.compare-card .delta-pct { font-size: 13px; }

footer { text-align: center; color: var(--text-mute); font-size: 11px; padding: 24px 0 12px; }

::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: var(--bg); }
::-webkit-scrollbar-thumb { background: var(--border); border-radius: 5px; }
::-webkit-scrollbar-thumb:hover { background: var(--text-mute); }

@media (max-width: 720px) {
  body { padding: 12px; }
  .cards { grid-template-columns: repeat(2, 1fr); }
}
</style>
</head>
<body>

<header>
  <h1>Reporte TikTok — Museo de los Sueños / Fantasy Lab</h1>
  <p class="subtitle">Menciones orgánicas extraídas de TikTok vía Apify</p>
  <div class="meta-bar">
    <span><strong>__TOTAL__</strong> menciones únicas</span>
    <span><strong>__DUPES__</strong> duplicados removidos</span>
    <span>Rango: <strong>__RANGE__</strong></span>
    <span>Generado: <strong>__GENERATED__</strong></span>
  </div>
</header>

<!-- Toggle global: excluir 'otro' -->
<div class="global-bar">
  <label class="switch">
    <input type="checkbox" id="exclude-other" checked>
    <span class="track"></span>
    <span class="label">Excluir posts "otro" <span class="sub">(que no mencionan explícitamente la marca)</span></span>
  </label>
  <div class="info">
    <strong>__N_EXPLICIT__</strong> con match explícito · <strong>__N_OTRO__</strong> en "otro" · todas las stats abajo se actualizan al togglear
  </div>
</div>

<!-- Totales globales -->
<section class="cards" id="cards"></section>

<!-- Tabla detallada -->
<section class="section">
  <h2>Tabla detallada</h2>
  <div class="controls">
    <input type="search" id="search" placeholder="Buscar en descripción o cuenta…">
    <select id="filter-year">
      <option value="">Todos los años</option>
    </select>
    <select id="filter-match">
      <option value="">Todos los hashtags/keywords</option>
    </select>
    <span class="count" id="row-count"></span>
  </div>
  <div class="table-wrap">
    <table id="table">
      <thead>
        <tr>
          <th data-sort="date">Fecha</th>
          <th data-sort="account">Cuenta</th>
          <th data-sort="matched">Hashtag / Keyword</th>
          <th data-sort="views" class="num">Views</th>
          <th data-sort="likes" class="num">Likes</th>
          <th data-sort="comments" class="num">Coment.</th>
          <th data-sort="shares" class="num">Compart.</th>
          <th data-sort="saves" class="num">Guardados</th>
          <th data-sort="engagement" class="num">Interacción</th>
          <th>Descripción</th>
          <th>Link</th>
        </tr>
      </thead>
      <tbody id="tbody"></tbody>
    </table>
  </div>
</section>

<!-- Totales por mes -->
<section class="section">
  <h2>Totales por mes</h2>
  <div class="controls">
    <div class="toggle-group" id="metric-toggle">
      <button data-metric="views" class="active">Views</button>
      <button data-metric="likes">Likes</button>
      <button data-metric="comments">Comentarios</button>
      <button data-metric="shares">Compartidos</button>
      <button data-metric="saves">Guardados</button>
      <button data-metric="engagement">Interacción</button>
      <button data-metric="mentions">Menciones</button>
    </div>
  </div>
  <div class="chart-wrap">
    <canvas id="monthly-chart"></canvas>
  </div>
  <div class="table-wrap" style="max-height: 400px;">
    <table id="monthly-table">
      <thead>
        <tr>
          <th data-msort="month">Mes</th>
          <th data-msort="mentions" class="num">Menciones</th>
          <th data-msort="views" class="num">Views</th>
          <th data-msort="likes" class="num">Likes</th>
          <th data-msort="comments" class="num">Coment.</th>
          <th data-msort="shares" class="num">Compart.</th>
          <th data-msort="saves" class="num">Guardados</th>
          <th data-msort="engagement" class="num">Interacción</th>
        </tr>
      </thead>
      <tbody id="monthly-tbody"></tbody>
    </table>
  </div>
</section>

<!-- Comparación -->
<section class="section">
  <h2>Comparar dos meses</h2>
  <div class="compare-controls">
    <select id="month-a"></select>
    <span class="vs">VS</span>
    <select id="month-b"></select>
  </div>
  <div class="compare-grid" id="compare-grid"></div>
</section>

<footer>
  Datos extraídos vía Apify (clockworks/tiktok-scraper). Reporte estático — para refrescar, regenera con el script Python.
</footer>

<script>
const DATA = __DATA__;

// ============================================================
// State
// ============================================================
const STATE = {
  excludeOther: true,
  search: '',
  year: '',
  match: '',
  sortKey: 'date',
  sortDir: 'desc',
  monthlySortKey: 'month',
  monthlySortDir: 'desc',
  chartMetric: 'views',
};

// ============================================================
// Utilidades
// ============================================================
const fmt = (n) => {
  if (n == null) return '—';
  if (n >= 1e9) return (n / 1e9).toFixed(2) + 'B';
  if (n >= 1e6) return (n / 1e6).toFixed(2) + 'M';
  if (n >= 1e3) return (n / 1e3).toFixed(1) + 'K';
  return n.toLocaleString('es-MX');
};
const fmtFull = (n) => (n ?? 0).toLocaleString('es-MX');
const MES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const fmtMonth = (mk) => { const [y, m] = mk.split('-'); return MES[parseInt(m, 10) - 1] + ' ' + y; };
const fmtDate = (iso) => { const [y, m, d] = iso.split('-'); return `${parseInt(d, 10)} ${MES[parseInt(m, 10) - 1]} ${y}`; };

// ============================================================
// Data getters (respetan el toggle global)
// ============================================================
function getActive() {
  if (STATE.excludeOther) {
    return DATA.filter((r) => !r.matched.includes('otro'));
  }
  return DATA;
}

function buildMonthly(data) {
  const map = new Map();
  for (const r of data) {
    const k = r.monthKey;
    if (!map.has(k)) {
      map.set(k, { month: k, mentions: 0, views: 0, likes: 0, comments: 0, shares: 0, saves: 0, engagement: 0 });
    }
    const a = map.get(k);
    a.mentions++;
    a.views += r.views; a.likes += r.likes; a.comments += r.comments;
    a.shares += r.shares; a.saves += r.saves; a.engagement += r.engagement;
  }
  return [...map.values()].sort((a, b) => a.month.localeCompare(b.month));
}

// ============================================================
// Stats cards
// ============================================================
function renderCards(active) {
  const totals = active.reduce((acc, r) => {
    acc.views += r.views; acc.likes += r.likes; acc.comments += r.comments;
    acc.shares += r.shares; acc.saves += r.saves; acc.engagement += r.engagement;
    return acc;
  }, { views: 0, likes: 0, comments: 0, shares: 0, saves: 0, engagement: 0 });
  const accounts = new Set(active.map((r) => r.account));

  const cards = [
    ['Alcance total', fmt(totals.views), 'suma de views', '#10B981'],
    ['Likes', fmt(totals.likes), '', '#EF4444'],
    ['Comentarios', fmt(totals.comments), '', '#A78BFA'],
    ['Compartidos', fmt(totals.shares), '', '#3B82F6'],
    ['Guardados', fmt(totals.saves), 'collect / bookmarks', '#F59E0B'],
    ['Interacción total', fmt(totals.engagement), 'likes + coment + shares + saves', '#10B981'],
    ['Cuentas únicas', accounts.size.toString(), 'creadores que mencionaron', '#94A3B8'],
    ['Menciones', active.length.toString(), 'videos detectados', '#94A3B8'],
  ];
  document.getElementById('cards').innerHTML = cards.map(([lbl, val, hint, color]) => `
    <div class="card">
      <div class="label">${lbl}</div>
      <div class="value" style="color: ${color}">${val}</div>
      <div class="hint">${hint || '&nbsp;'}</div>
    </div>
  `).join('');
}

// ============================================================
// Tabla detallada
// ============================================================
function getFiltered(active) {
  const q = STATE.search.toLowerCase();
  const y = STATE.year;
  const m = STATE.match;
  return active.filter((r) => {
    if (y && r.year !== y) return false;
    if (m && !r.matched.includes(m)) return false;
    if (q) {
      const hay = (r.account + ' ' + r.caption).toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function getSorted(rows) {
  const dir = STATE.sortDir === 'asc' ? 1 : -1;
  return [...rows].sort((a, b) => {
    let av = a[STATE.sortKey], bv = b[STATE.sortKey];
    if (STATE.sortKey === 'matched') { av = (av || []).join(','); bv = (bv || []).join(','); }
    if (typeof av === 'string') return av.localeCompare(bv) * dir;
    return ((av ?? 0) - (bv ?? 0)) * dir;
  });
}

function badgeFor(label) {
  if (label === 'cuenta oficial') return `<span class="badge official">${label}</span>`;
  if (label === 'otro') return `<span class="badge">${label}</span>`;
  if (label.startsWith('@')) return `<span class="badge mention">${label}</span>`;
  if (label.startsWith('#')) return `<span class="badge tag">${label}</span>`;
  return `<span class="badge kw">${label}</span>`;
}

function renderTable(active) {
  const filtered = getFiltered(active);
  const sorted = getSorted(filtered);
  const limit = 500;
  const rows = sorted.slice(0, limit);
  document.getElementById('tbody').innerHTML = rows.map((r) => `
    <tr>
      <td>${fmtDate(r.date)}</td>
      <td class="account">
        ${r.avatar ? `<img src="${r.avatar}" alt="" referrerpolicy="no-referrer" onerror="this.style.display='none'">` : ''}
        <a class="account-link" href="https://www.tiktok.com/@${r.account}" target="_blank" rel="noopener">@${r.account}</a>
      </td>
      <td>${(r.matched || []).map(badgeFor).join('')}</td>
      <td class="num" title="${fmtFull(r.views)}">${fmt(r.views)}</td>
      <td class="num" title="${fmtFull(r.likes)}">${fmt(r.likes)}</td>
      <td class="num">${fmt(r.comments)}</td>
      <td class="num">${fmt(r.shares)}</td>
      <td class="num">${fmt(r.saves)}</td>
      <td class="num" title="${fmtFull(r.engagement)}">${fmt(r.engagement)}</td>
      <td class="caption" title="${(r.caption || '').replace(/"/g, '&quot;')}">${(r.caption || '').slice(0, 90)}${(r.caption || '').length > 90 ? '…' : ''}</td>
      <td>${r.link ? `<a class="link" href="${r.link}" target="_blank" rel="noopener">Ver →</a>` : '—'}</td>
    </tr>
  `).join('');
  const totalActive = active.length;
  document.getElementById('row-count').textContent =
    filtered.length === totalActive
      ? `${filtered.length} menciones`
      : `${filtered.length} de ${totalActive} menciones${filtered.length > limit ? ` (mostrando primeros ${limit})` : ''}`;
}

// ============================================================
// Monthly chart + table
// ============================================================
let chart = null;

function renderMonthlyChart(monthly) {
  const ctx = document.getElementById('monthly-chart').getContext('2d');
  const labels = monthly.map((m) => fmtMonth(m.month));
  const values = monthly.map((m) => m[STATE.chartMetric]);

  const colorMap = {
    views: '#10B981', likes: '#EF4444', comments: '#A78BFA',
    shares: '#3B82F6', saves: '#F59E0B', engagement: '#10B981', mentions: '#94A3B8',
  };
  const labelMap = {
    views: 'Views', likes: 'Likes', comments: 'Comentarios',
    shares: 'Compartidos', saves: 'Guardados', engagement: 'Interacción', mentions: 'Menciones',
  };

  if (chart) chart.destroy();
  chart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        label: labelMap[STATE.chartMetric],
        data: values,
        backgroundColor: colorMap[STATE.chartMetric] + 'CC',
        borderColor: colorMap[STATE.chartMetric],
        borderWidth: 1,
        borderRadius: 4,
      }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: '#162033',
          borderColor: '#1F2A40', borderWidth: 1,
          titleColor: '#94A3B8', bodyColor: '#F1F5F9',
          callbacks: {
            label: (c) => `${labelMap[STATE.chartMetric]}: ${c.parsed.y.toLocaleString('es-MX')}`,
          },
        },
      },
      scales: {
        x: { ticks: { color: '#94A3B8', font: { size: 10 } }, grid: { display: false } },
        y: { ticks: { color: '#94A3B8', callback: (v) => fmt(v) }, grid: { color: '#1F2A40' } },
      },
    },
  });
}

function renderMonthlyTable(monthly) {
  const dir = STATE.monthlySortDir === 'asc' ? 1 : -1;
  const sorted = [...monthly].sort((a, b) => {
    let av = a[STATE.monthlySortKey], bv = b[STATE.monthlySortKey];
    if (typeof av === 'string') return av.localeCompare(bv) * dir;
    return (av - bv) * dir;
  });
  document.getElementById('monthly-tbody').innerHTML = sorted.map((m) => `
    <tr>
      <td>${fmtMonth(m.month)}</td>
      <td class="num">${m.mentions}</td>
      <td class="num" title="${fmtFull(m.views)}">${fmt(m.views)}</td>
      <td class="num" title="${fmtFull(m.likes)}">${fmt(m.likes)}</td>
      <td class="num">${fmt(m.comments)}</td>
      <td class="num">${fmt(m.shares)}</td>
      <td class="num">${fmt(m.saves)}</td>
      <td class="num" title="${fmtFull(m.engagement)}">${fmt(m.engagement)}</td>
    </tr>
  `).join('');
}

// ============================================================
// Compare
// ============================================================
function rebuildCompareOptions(monthly) {
  const aSel = document.getElementById('month-a');
  const bSel = document.getElementById('month-b');
  const prevA = aSel.value, prevB = bSel.value;
  aSel.innerHTML = ''; bSel.innerHTML = '';
  const months = [...monthly].reverse();
  for (const m of months) {
    const optA = document.createElement('option');
    optA.value = m.month; optA.textContent = fmtMonth(m.month);
    aSel.appendChild(optA);
    const optB = optA.cloneNode(true);
    bSel.appendChild(optB);
  }
  // Restaurar selección si existe, si no usar default
  if (prevA && months.find((m) => m.month === prevA)) aSel.value = prevA;
  else if (months.length > 0) aSel.value = months[0].month;
  if (prevB && months.find((m) => m.month === prevB)) bSel.value = prevB;
  else if (months.length > 1) bSel.value = months[1].month;
}

function renderCompare(monthly) {
  const a = document.getElementById('month-a').value;
  const b = document.getElementById('month-b').value;
  const ma = monthly.find((m) => m.month === a);
  const mb = monthly.find((m) => m.month === b);
  if (!ma || !mb) {
    document.getElementById('compare-grid').innerHTML =
      '<div style="color:var(--text-mute);padding:20px;">Selecciona dos meses para comparar.</div>';
    return;
  }

  const metrics = [
    ['Views (alcance)', 'views'],
    ['Likes', 'likes'],
    ['Comentarios', 'comments'],
    ['Compartidos', 'shares'],
    ['Guardados', 'saves'],
    ['Interacción total', 'engagement'],
    ['Menciones', 'mentions'],
  ];
  document.getElementById('compare-grid').innerHTML = metrics.map(([label, key]) => {
    const va = ma[key], vb = mb[key];
    const diff = va - vb;
    let pct;
    if (vb === 0) pct = va > 0 ? 'nuevo' : '0%';
    else pct = (diff > 0 ? '+' : '') + ((diff / vb) * 100).toFixed(1) + '%';
    const cls = diff > 0 ? 'pos' : (diff < 0 ? 'neg' : 'zero');
    const sign = diff > 0 ? '+' : '';
    return `
      <div class="compare-card">
        <div class="metric">${label}</div>
        <div class="row"><span class="lbl">${fmtMonth(a)}</span><span class="val">${fmt(va)}</span></div>
        <div class="row"><span class="lbl">${fmtMonth(b)}</span><span class="val">${fmt(vb)}</span></div>
        <div class="delta ${cls}">
          <span>${sign}${fmt(Math.abs(diff))}${diff < 0 ? ' menos' : (diff > 0 ? ' más' : '')}</span>
          <span class="delta-pct">${pct}</span>
        </div>
      </div>
    `;
  }).join('');
}

// ============================================================
// Render orquestador (recomputa todo)
// ============================================================
function renderAll() {
  const active = getActive();
  const monthly = buildMonthly(active);
  renderCards(active);
  renderTable(active);
  renderMonthlyChart(monthly);
  renderMonthlyTable(monthly);
  rebuildCompareOptions(monthly);
  renderCompare(monthly);
}

// ============================================================
// Setup
// ============================================================
function setupTableHeaders() {
  document.querySelectorAll('#table thead th[data-sort]').forEach((th) => {
    th.addEventListener('click', () => {
      const key = th.dataset.sort;
      if (STATE.sortKey === key) STATE.sortDir = STATE.sortDir === 'asc' ? 'desc' : 'asc';
      else { STATE.sortKey = key; STATE.sortDir = 'desc'; }
      document.querySelectorAll('#table thead th').forEach((x) => x.classList.remove('sort-asc', 'sort-desc'));
      th.classList.add(STATE.sortDir === 'asc' ? 'sort-asc' : 'sort-desc');
      renderTable(getActive());
    });
  });
  const initial = document.querySelector('#table thead th[data-sort="date"]');
  if (initial) initial.classList.add('sort-desc');
}

function setupFilters() {
  const years = [...new Set(DATA.map((r) => r.year))].sort().reverse();
  const ySel = document.getElementById('filter-year');
  years.forEach((y) => {
    const o = document.createElement('option');
    o.value = y; o.textContent = y;
    ySel.appendChild(o);
  });

  const matches = new Set();
  DATA.forEach((r) => (r.matched || []).forEach((m) => matches.add(m)));
  const mSel = document.getElementById('filter-match');
  [...matches].sort().forEach((m) => {
    const o = document.createElement('option');
    o.value = m; o.textContent = m;
    mSel.appendChild(o);
  });

  document.getElementById('search').addEventListener('input', (e) => {
    STATE.search = e.target.value;
    renderTable(getActive());
  });
  ySel.addEventListener('change', (e) => {
    STATE.year = e.target.value;
    renderTable(getActive());
  });
  mSel.addEventListener('change', (e) => {
    STATE.match = e.target.value;
    renderTable(getActive());
  });
}

function setupMonthlyHandlers() {
  document.querySelectorAll('#metric-toggle button').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('#metric-toggle button').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      STATE.chartMetric = btn.dataset.metric;
      renderMonthlyChart(buildMonthly(getActive()));
    });
  });
  document.querySelectorAll('#monthly-table thead th[data-msort]').forEach((th) => {
    th.addEventListener('click', () => {
      const key = th.dataset.msort;
      if (STATE.monthlySortKey === key) STATE.monthlySortDir = STATE.monthlySortDir === 'asc' ? 'desc' : 'asc';
      else { STATE.monthlySortKey = key; STATE.monthlySortDir = 'desc'; }
      document.querySelectorAll('#monthly-table thead th').forEach((x) => x.classList.remove('sort-asc', 'sort-desc'));
      th.classList.add(STATE.monthlySortDir === 'asc' ? 'sort-asc' : 'sort-desc');
      renderMonthlyTable(buildMonthly(getActive()));
    });
  });
  const initial = document.querySelector('#monthly-table thead th[data-msort="month"]');
  if (initial) initial.classList.add('sort-desc');
}

function setupCompareHandlers() {
  document.getElementById('month-a').addEventListener('change', () => renderCompare(buildMonthly(getActive())));
  document.getElementById('month-b').addEventListener('change', () => renderCompare(buildMonthly(getActive())));
}

function setupGlobalToggle() {
  document.getElementById('exclude-other').addEventListener('change', (e) => {
    STATE.excludeOther = e.target.checked;
    renderAll();
  });
}

// ============================================================
// Init
// ============================================================
setupTableHeaders();
setupFilters();
setupMonthlyHandlers();
setupCompareHandlers();
setupGlobalToggle();
renderAll();
</script>

</body>
</html>
"""

if __name__ == '__main__':
    main()
