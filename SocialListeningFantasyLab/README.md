# Social Listening — Fantasy Lab / Museo de los Sueños

Reporte interactivo de menciones orgánicas en TikTok. Es un sitio estático: un solo archivo `index.html` con la data embebida, gráficas y filtros que corren en el navegador. No necesita servidor ni base de datos.

Lo que ves en el reporte:

- 560 menciones únicas (deduplicadas) entre 2020 y 2026
- Tarjetas con totales: alcance, likes, comentarios, compartidos, guardados, interacción
- Tabla detallada con búsqueda, filtro por año, filtro por hashtag/keyword
- Gráfica mensual con toggle entre 7 métricas
- Comparador mes vs mes con % de cambio
- Switch global para excluir posts "otro" (ruido del algoritmo de TikTok)

---

## Estructura del repo

```
SocialListeningFantasyLab/
├── index.html              ← El reporte (lo que Vercel sirve)
├── README.md               ← Este archivo
├── .gitignore
└── regenerar/
    ├── generate_report.py  ← Script para regenerar el reporte con data nueva
    └── data/
        └── dataset.json    ← Export crudo de Apify
```

---

## Deploy a Vercel desde GitHub — paso a paso

Tiempo estimado: **10 minutos** la primera vez.

### 1. Crear cuenta de GitHub (si no tienes)

Ve a https://github.com/signup. Es gratis. Si ya tienes, salta al paso 2.

### 2. Crear un repo nuevo

1. Click en https://github.com/new
2. Nombre: `social-listening-fantasylab` (o el que quieras)
3. Visibilidad: **Private** (para que solo tú y tu equipo lo vean)
4. NO marques "Initialize with README" — vamos a subir uno propio
5. Click "Create repository"

### 3. Subir esta carpeta al repo

Si usas la interfaz web de GitHub (más fácil sin terminal):

1. En la página del repo recién creado, click "uploading an existing file"
2. Arrastra **todo el contenido** de la carpeta `SocialListeningFantasyLab/` (no la carpeta misma, su contenido)
3. Mensaje del commit: "Initial commit"
4. Click "Commit changes"

Si usas terminal:

```bash
cd SocialListeningFantasyLab
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/social-listening-fantasylab.git
git push -u origin main
```

### 4. Crear cuenta de Vercel

1. Ve a https://vercel.com/signup
2. Click "Continue with GitHub" (te ahorra crear otra contraseña)
3. Autoriza a Vercel a leer tus repos

### 5. Importar el repo a Vercel

1. En el dashboard de Vercel, click "Add New" → "Project"
2. Busca tu repo `social-listening-fantasylab` y click "Import"
3. En la pantalla de configuración, **NO toques nada**:
   - Framework Preset: **Other** (Vercel auto-detecta sitio estático)
   - Build Command: vacío
   - Output Directory: vacío
   - Install Command: vacío
4. Click "Deploy"

En 30-60 segundos te da una URL como `social-listening-fantasylab.vercel.app`. Ya está vivo.

### 6. (Opcional) Dominio custom

Si quieres una URL más bonita como `tiktok.fantasylab.com`:

1. En Vercel, abre el proyecto → "Settings" → "Domains"
2. Agrega tu dominio
3. Vercel te da los registros DNS que necesitas configurar en tu proveedor (GoDaddy, Cloudflare, etc.)

### 7. (Opcional) Restricción de acceso

Vercel Free no tiene password protection. Opciones:

- **Vercel Pro** ($20/mes) tiene password protection nativa
- **Repo privado** ya limita quién puede ver el código, pero la URL del deploy es pública si la conocen
- Si quieres ocultar la URL: usa una URL no obvia (Vercel te asigna un hash random de fallback)

---

## Cómo actualizar el reporte con data fresca

Cuando quieras refrescar las menciones:

### Pre-requisito: Python 3.9+

Si no lo tienes, descarga de https://www.python.org/downloads/ (incluye `python3` en el PATH).

### Pasos

1. **Corre un nuevo scrape en Apify**
   - Ve a https://console.apify.com → tu actor "TikTok Scraper" → click "Run"
   - Usa el mismo input (hashtags y keywords) que la última vez
   - Espera a que termine (1-3 min)

2. **Exporta el resultado como JSON**
   - En la página del run, click "Export"
   - Formato: **JSON**
   - Tab: **All fields** (recomendado para tener `authorMeta.fans` cuando lo agreguemos)
   - Click "Download" — te baja un archivo `dataset_tiktok-scraper_FECHA.json`

3. **Reemplaza el dataset**
   - Renombra el archivo descargado a `dataset.json`
   - Reemplaza `regenerar/data/dataset.json` con el nuevo

4. **Regenera el reporte**

   Abre terminal en la carpeta del proyecto y corre:
   ```bash
   python3 regenerar/generate_report.py
   ```

   Esto sobrescribe `index.html` con la data nueva. Verás algo como:
   ```
   ✅ index.html (476 KB)
      Raw records:        700
      Duplicados quitados: 140
      Únicos finales:     560
      Match explícito:    296  (53%)
      "Otro":             264  (47%)
   ```

5. **Push a GitHub**
   - Si usas la web de GitHub: arrastra los archivos modificados a tu repo y haz commit
   - Si usas terminal:
     ```bash
     git add .
     git commit -m "Update report - fecha"
     git push
     ```

6. **Vercel auto-despliega**

   Vercel detecta el push y vuelve a publicar automáticamente. En 30-60 segundos tu URL muestra el reporte nuevo.

---

## Cómo cambiar qué se categoriza como Fantasy Lab

Edita `regenerar/generate_report.py`, sección `PATTERNS` arriba del archivo. Cada entrada es una tupla `(label, regex)`:

```python
PATTERNS = [
    ('#fantasylab', re.compile(r'#fantasy\s*lab\b', re.I)),
    ('#museodelossueños', re.compile(r'#museos?\s*de\s*los?\s*sue[ñn]os?(?:cdmx)?\b', re.I)),
    ('un viaje al mictlán', re.compile(r'#?(?:un\s*)?viaje\s*al\s*mictl[áa]n', re.I)),
    # ... agrega o quita patrones aquí
]
```

Después corre `python3 regenerar/generate_report.py` para regenerar.

Hay también una regla especial: posts con SOLO `#dondeircdmx` (sin otra señal de marca) caen automáticamente a "otro" porque ese hashtag lo usan competidores. Esa lógica está en la función `infer_matches`.

---

## Limitaciones honestas

- **No es tiempo real.** Es un snapshot estático. Para refrescar tienes que re-scrapear en Apify, regenerar y pushear. Cuesta ~2-5 minutos del usuario + ~$3-5 en Apify por scrape completo.

- **TikTok solamente.** No incluye Instagram, Facebook, X. Para esas redes habría que construir pipelines distintos (Instagram/Facebook tienen restricciones fuertes en sus APIs para data orgánica de terceros).

- **El campo "Seguidores" sale vacío** en la tabla actual porque exportaste desde la pestaña "Overview" de Apify. Si re-exportas desde **"All fields"** y reemplazas el dataset, los seguidores aparecen sin cambios al script.

- **El alcance histórico tiene un límite.** TikTok no expone más allá de cierto punto en hashtags. Para perfiles específicos sí va más atrás. La data que tienes (octubre 2020 → abril 2026) es lo que TikTok mostró en este scrape.

---

## Costos operativos

- **GitHub:** $0 (repo privado free)
- **Vercel Hobby:** $0 (sitio estático <100GB/mes de bandwidth)
- **Apify:** ~$3-5 por cada re-scrape, según volumen
- **Total mensual si re-scrapeas 1x al mes:** ~$3-5

---

## Si algo se rompe

**El reporte no carga / pantalla en blanco**: probablemente el JSON está corrupto. Re-exporta de Apify y regenera.

**El push a GitHub falla**: revisa que el repo remote esté bien (`git remote -v`).

**Vercel no actualiza después de un push**: en Vercel → tu proyecto → "Deployments" → ve el último, si está "Failed" abre los logs.

**El script Python falla**: asegúrate de tener Python 3.9+ con `python3 --version`. El script no usa libs externas, solo stdlib.
