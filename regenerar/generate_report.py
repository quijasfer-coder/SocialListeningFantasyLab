#!/usr/bin/env python3
"""
Genera index.html (en la raíz del proyecto) a partir de los exports de Apify
TikTok scraper que estén en regenerar/data/.

Auto-mergea TODOS los .json en data/, deduplicando por webVideoUrl.
Cuando un video aparece en varios datasets, gana el último cargado
(orden alfabético por nombre de archivo, así que ponles fechas en el nombre).

Soporta dos formatos de export de Apify:
  - "Overview" (flat keys: authorMeta.name, etc.) — viejo
  - "All fields" (nested objects: authorMeta.{name, fans, ...}) — nuevo, recomendado

Uso:
    python3 regenerar/generate_report.py
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR / 'data'
TEMPLATE = SCRIPT_DIR / 'template.html'
OUTPUT = SCRIPT_DIR.parent / 'index.html'

# =====================================================================
# Patrones de match para categorización Fantasy Lab / Museo de los Sueños
# =====================================================================
PATTERNS = [
    ('#fantasylab', re.compile(r'#fantasy\s*lab\b', re.I)),
    ('#fantasylaab', re.compile(r'#fantasylaab\b', re.I)),
    ('#museodelossueños', re.compile(r'#museos?\s*de\s*los?\s*sue[ñn]os?(?:cdmx)?\b', re.I)),
    ('#dondeircdmx', re.compile(r'#dondeircdmx\b', re.I)),
    ('#mundodelossueños', re.compile(r'#mundodelossue[ñn]os\b', re.I)),
    ('fantasy lab', re.compile(r'\bfantasy\s*lab\b', re.I)),
    ('museo de los sueños', re.compile(r'\bmuseos?\s+de\s+los?\s+sue[ñn]os?\b', re.I)),
    ('un viaje al mictlán', re.compile(r'#?(?:un\s*)?viaje\s*al\s*mictl[áa]n', re.I)),
    ('@fantasylaab', re.compile(r'@fantasylaab\b', re.I)),
]


def field(r, *keys):
    """Lee field nested o flat-dotted: field(r, 'authorMeta', 'name')."""
    nested = r
    for k in keys:
        if isinstance(nested, dict):
            nested = nested.get(k)
        else:
            nested = None
            break
    if nested is not None:
        return nested
    flat_key = '.'.join(keys)
    return r.get(flat_key)


def infer_matches(text: str, account: str) -> list[str]:
    matches: list[str] = []
    if text:
        for label, pattern in PATTERNS:
            if pattern.search(text):
                matches.append(label)
    # #dondeircdmx solo cuenta si hay otra señal de marca; sino, cae a "otro"
    if matches == ['#dondeircdmx']:
        matches = []
    if not matches:
        if account == 'fantasylaab':
            return ['cuenta oficial']
        return ['otro']
    return matches


def normalize(r: dict):
    iso = r.get('createTimeISO')
    if not iso:
        return None
    text = r.get('text') or ''
    account = field(r, 'authorMeta', 'name') or '—'
    matches = infer_matches(text, account)

    likes = r.get('diggCount', 0) or 0
    comments = r.get('commentCount', 0) or 0
    shares = r.get('shareCount', 0) or 0
    saves = r.get('collectCount', 0) or 0

    return {
        'date': iso[:10],
        'monthKey': iso[:7],
        'year': iso[:4],
        'account': account,
        'avatar': field(r, 'authorMeta', 'avatar') or '',
        'followers': field(r, 'authorMeta', 'fans') or 0,
        'verified': bool(field(r, 'authorMeta', 'verified')),
        'views': r.get('playCount', 0) or 0,
        'likes': likes,
        'comments': comments,
        'shares': shares,
        'saves': saves,
        'engagement': likes + comments + shares + saves,
        'matched': matches,
        'link': r.get('webVideoUrl') or '',
        'caption': text,
        'duration': field(r, 'videoMeta', 'duration') or 0,
    }


def main() -> None:
    files = sorted(DATA_DIR.glob('*.json'))
    if not files:
        print(f'❌ No hay .json en {DATA_DIR}. Pon los exports de Apify ahí.')
        sys.exit(1)

    print(f'📂 Cargando {len(files)} dataset(s):')
    by_url: dict = {}
    raw_total = 0
    for f in files:
        with f.open() as fh:
            records = json.load(fh)
        raw_total += len(records)
        new_count = 0
        update_count = 0
        for r in records:
            url = r.get('webVideoUrl')
            if not url:
                continue
            normalized = normalize(r)
            if not normalized:
                continue
            if url in by_url:
                update_count += 1
            else:
                new_count += 1
            by_url[url] = normalized  # archivos posteriores ganan
        print(f'   + {f.name}: {len(records)} records ({new_count} nuevos, {update_count} sobrescriben)')

    processed = list(by_url.values())
    processed.sort(key=lambda x: x['date'], reverse=True)

    n_otro = sum(1 for p in processed if p['matched'] == ['otro'])
    n_explicit = len(processed) - n_otro
    duplicates_removed = raw_total - len(processed)

    if not TEMPLATE.exists():
        print(f'❌ Falta {TEMPLATE.name}. Asegúrate de tener template.html junto al script.')
        sys.exit(1)

    template = TEMPLATE.read_text(encoding='utf-8')
    data_json = json.dumps(processed, ensure_ascii=False, separators=(',', ':'))
    dates = sorted({p['date'] for p in processed})
    date_range = f'{dates[0]} → {dates[-1]}' if dates else '—'
    generated = datetime.now().strftime('%Y-%m-%d %H:%M')

    html = (template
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
    print(f'\n✅ {OUTPUT.name} ({size_kb:.0f} KB)')
    print(f'   Records leídos (suma):  {raw_total}')
    print(f'   Únicos finales:         {len(processed)}')
    print(f'   Duplicados removidos:   {duplicates_removed}')
    print(f'   Match explícito:        {n_explicit}  ({100*n_explicit/len(processed):.0f}%)')
    print(f'   "Otro":                 {n_otro}      ({100*n_otro/len(processed):.0f}%)')


if __name__ == '__main__':
    main()

