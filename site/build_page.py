"""Build the bergstromgis.com page for the data centers post from draft/post.md.

Reuses the site's nav, hero, sidebar and footer from an existing case-study page so they
stay identical, converts the draft's small Markdown subset to HTML, and drops the dark
figures (from make_figures.py) in where the draft has [MAP: ...] / [CHART: ...] lines.

Writes into the gis-portfolio repo; commit and push are done separately.
Run:  ~/miniconda3/envs/geo/bin/python site/build_page.py
"""
import html
import re
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SITE = Path.home() / "gis-portfolio" / "docs"
TEMPLATE = SITE / "work" / "chicagoland-parking.html"
SLUG = "data-centers"
PAGE = SITE / "work" / f"{SLUG}.html"
ASSETS = SITE / SLUG
CARD = SITE / "images" / f"{SLUG}.jpg"
URL = f"https://bergstromgis.com/work/{SLUG}.html"
REPO = "https://github.com/dulcetberg/data-centers"
FIG = ROOT / "figures"

DESCRIPTION = ("About 50,500 people live within 500 m of a Chicagoland data center. Downtown, the neighbors are "
               "better off than the city; in the suburbs they are more Hispanic, more likely to rent and poorer. And the "
               "data center load lined up at ComEd is 2.3 times what all its customers use today.")
OG_ALT = ("Dark map of nine Chicagoland counties with a blue dot for every data center campus, sized by building "
          "footprint. The biggest cluster is in Elk Grove Village near O'Hare, with more around Aurora, Northlake, "
          "downtown Chicago and DeKalb.")

FIGURES = {
    "[MAP: REGION]": ("region_map_dark.png", "01-region-map.webp", "",
        "Map of nine Chicagoland counties with a blue dot for every data center campus, sized by building "
        "footprint, clustered in Elk Grove Village, Northlake, Aurora, downtown Chicago and DeKalb. Two close-ups "
        "at the same 7 km scale: in Elk Grove Village, large data center buildings sit in a business park with "
        "few residents inside the 500 meter zones; in downtown Chicago, small data center sites are surrounded "
        "by dense blocks of residents, many of them inside the 500 meter zones.",
        "Every data center campus I found in OpenStreetMap and the EPA's facility registry. In the close-ups, "
        "each dot is a census block with residents; orange blocks are within 500 m of a data center building."),
    "[CHART: NEIGHBORS]": ("neighbors_dark.png", "02-neighbors.webp", "",
        "Dot chart comparing residents within 500 meters of a data center with the whole area, for Chicago and "
        "for the suburbs. Chicago, near versus all: Hispanic 10 versus 30 percent, Asian 27 versus 7, Black 19 "
        "versus 28, white 39 versus 32, renters 56 versus 51, families in poverty 5 versus 13; typical income "
        "114,000 versus 88,000 dollars. Suburbs, near versus all: Hispanic 33 versus 22 percent, Asian 11 versus "
        "8, Black 4 versus 10, white 49 versus 56, renters 35 versus 24, families in poverty 10 versus 6; typical "
        "income 101,000 versus 113,000 dollars.",
        "Race and ethnicity, renting, poverty and income from the American Community Survey 2020-2024 by block "
        "group, weighted by the people in each census block within 500 m."),
    "[CHART: POWER]": ("power_dark.png", "03-power.webp", "",
        "Left: bar chart of the residential price per kilowatt-hour for customers who buy electricity from ComEd, "
        "12.2 cents in 2016, rising slowly to 16.5 cents in 2022, then 14.8, 15.2 and 17.7 cents in 2025. Right: "
        "horizontal bars in gigawatts. All ComEd customers today average 9.9 gigawatts; data centers in use in "
        "northern Illinois now, about 0.8; Exelon's high-probability data center load at ComEd 9; high-probability "
        "plus future pipeline 23.",
        "Prices from ComEd's yearly federal sales reports (EIA-861), not adjusted for inflation. Data center "
        "figures from Exelon's December 2026 investor presentation; the 2026 load in use is read from a chart."),
}

STYLE = """<style>
  /* Page-local only. Every colour is a brand.css token. */
  .project-body figure { margin: 2rem 0 0.6rem; }
  .project-body figure img { display: block; width: 100%; height: auto; }
  .project-body figure.wide { max-width: none; width: min(100%, 1000px); }
  .project-body figcaption { font-size: 0.8rem; color: var(--text-muted); margin-top: 0.9rem; line-height: 1.55; max-width: 640px; }
  .scroll { overflow-x: auto; border: 1px solid var(--rule); background: var(--bg-raised); margin: 1.5rem 0; }
  .project-body table { border-collapse: collapse; width: 100%; font-size: 0.88rem; }
  .project-body th { font-size: 0.66rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--text-muted);
    text-align: left; padding: 0.8rem 0.85rem; border-bottom: 1px solid var(--rule); font-weight: 700; white-space: nowrap; }
  .project-body td { padding: 0.7rem 0.85rem; border-bottom: 1px solid var(--rule); vertical-align: top;
    font-variant-numeric: tabular-nums; }
  .project-body th.num, .project-body td.num { text-align: right; }
  .project-body tbody tr:last-child td { border-bottom: none; }
  .figures { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1px; background: var(--rule);
    border: 1px solid var(--rule); margin: 0 0 2rem; }
  .figures div { background: var(--bg-raised); padding: 1rem; }
  .figures b { display: block; font-family: var(--font-heading); font-size: 1.5rem; font-weight: 600;
    color: var(--text); font-variant-numeric: tabular-nums; }
  .figures span { display: block; font-size: 0.66rem; letter-spacing: 0.07em; text-transform: uppercase;
    color: var(--text-muted); margin-top: 0.35rem; line-height: 1.4; }
  @media (max-width: 720px) { .figures { grid-template-columns: repeat(2, 1fr); } }
</style>"""

STATS = [("85", "Data center sites in nine counties, in 58 campuses"),
         ("50,500", "People living within 500 m of a data center building"),
         ("33% vs 22%", "Hispanic residents near suburban data centers, vs all the suburbs"),
         ("2.3x", "Data center load lined up at ComEd, vs all its sales today")]


# ---------- tiny Markdown subset ----------
def inline(text):
    t = html.escape(text, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(r"(https?://[^\s<)]+)", r'<a href="\1">\1</a>', t)
    return t


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def table_html(rows):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows if not re.match(r"^\|[-| ]+\|$", r.strip())]
    num = lambda c: bool(re.match(r"^[$\d.,%]+%?$", c))
    cols = len(cells[0])
    is_num = [all(num(r[k]) for r in cells[1:] if r[k]) for k in range(cols)]
    cl = lambda k: ' class="num"' if is_num[k] else ""
    head = "".join(f"<th{cl(k)}>{inline(c)}</th>" for k, c in enumerate(cells[0]))
    body = "".join("<tr>" + "".join(f"<td{cl(k)}>{inline(c)}</td>" for k, c in enumerate(r)) + "</tr>" for r in cells[1:])
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def body_html(md):
    lines, i, out = md.split("\n"), 0, []
    while i < len(lines):
        ln = lines[i].rstrip()
        if ln.startswith("CHECK:"):
            print("  WARNING: skipping unresolved line:", ln[:90])
            i += 1
        elif ln.startswith("Code:"):
            out.append(f'<p>Code: <a href="{REPO}">{REPO.replace("https://", "")}</a></p>')
            i += 1
        elif ln.startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            out.append(table_html(lines[i:j]))
            i = j
        elif re.match(r"^\d+\. ", ln):
            items = []
            while i < len(lines) and re.match(r"^\d+\. ", lines[i]):
                items.append(re.sub(r"^\d+\. ", "", lines[i]).strip()); i += 1
            out.append("<ol>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ol>")
        elif not ln or ln.startswith("# ") or ln.startswith("*Subtitle:*") or ln.startswith("*Stats row:*"):
            i += 1
        elif ln in FIGURES:
            _, src, cls, alt, cap = FIGURES[ln]
            w, h = Image.open(ASSETS / src).size
            out.append(f'<figure class="{cls}"><a href="../{SLUG}/{src}" title="Open full size">'
                       f'<img src="../{SLUG}/{src}" width="{w}" height="{h}" loading="lazy" '
                       f'alt="{html.escape(alt)}"></a><figcaption>{inline(cap)} Click to open full size.'
                       f'</figcaption></figure>')
            i += 1
        elif ln.startswith("### "):
            head = ln[4:].strip()
            out.append(f'<h3 id="{slugify(head)}">{inline(head)}</h3>')
            i += 1
        elif ln.startswith("## "):
            head = ln[3:].strip()
            out.append(f'<h2 id="{slugify(head)}">{inline(head)}</h2>')
            i += 1
        elif ln.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(lines[i][2:].strip()); i += 1
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>")
        else:
            j = i
            while (j < len(lines) and lines[j].strip() and not lines[j].startswith(("#", "- ", "[", "|", "CHECK:", "Code:"))
                   and not re.match(r"^\d+\. ", lines[j])):
                j += 1
            out.append(f"<p>{inline(' '.join(x.strip() for x in lines[i:j]))}</p>")
            i = j
    return "\n".join(out)


def field(md, label):
    m = re.search(rf"^\*{label}:\*\s*(.+)$", md, re.M)
    return m.group(1).strip()


# ---------- assets ----------
def build_assets():
    ASSETS.mkdir(exist_ok=True)
    for png, webp, *_ in FIGURES.values():
        Image.open(FIG / png).convert("RGB").save(ASSETS / webp, quality=88)
    hero = Image.open(FIG / "hero_dark.png").convert("RGB").resize((1200, 630), Image.LANCZOS)
    hero.save(ASSETS / "00-hero.webp", quality=88)
    hero.save(CARD, quality=88)


def build():
    md = (ROOT / "draft" / "post.md").read_text()
    title = re.search(r"^# (.+)$", md, re.M).group(1).strip()
    subtitle = field(md, "Subtitle")
    stats_row = [s.strip() for s in field(md, "Stats row").split("·")]

    build_assets()
    t = TEMPLATE.read_text()

    # <head>: title + social metadata, page-local style
    t_title = html.escape(title, quote=False)
    meta = f"""<title>{t_title} &mdash; Brian Bergstrom</title>
<meta name="description" content="{html.escape(DESCRIPTION)}">
<link rel="canonical" href="{URL}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Brian Bergstrom">
<meta property="og:title" content="{t_title} &mdash; Brian Bergstrom">
<meta property="og:description" content="{html.escape(DESCRIPTION)}">
<meta property="og:image" content="https://bergstromgis.com/images/{SLUG}.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{html.escape(OG_ALT)}">
<meta property="og:url" content="{URL}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{t_title} &mdash; Brian Bergstrom">
<meta name="twitter:description" content="{html.escape(DESCRIPTION)}">
<meta name="twitter:image" content="https://bergstromgis.com/images/{SLUG}.jpg">"""
    t = re.sub(r"<title>.*?<meta name=\"twitter:image\"[^>]*>", lambda _: meta, t, count=1, flags=re.S)
    t = re.sub(r"<style>.*?</style>", lambda _: STYLE, t, count=1, flags=re.S)
    # the parking page's SVG colour filter isn't used here
    t = re.sub(r'<svg width="0" height="0" style="position:absolute" aria-hidden="true">.*?</svg>\n\n',
               "", t, count=1, flags=re.S)

    stats = "".join(f'<span class="stat">{html.escape(s)}</span>' for s in stats_row)
    figures = "".join(f"<div><b>{b}</b><span>{s}</span></div>" for b, s in STATS)
    middle = f"""<a class="breadcrumb" href="../work-personal.html">&larr; Back to personal work</a>

    <header class="project-header">
      <span class="tag tag-personal">Personal &mdash; Data story</span>
      <h1>{t_title}</h1>
      <p class="subtitle">{inline(subtitle)}</p>
      <div class="meta-row">
        {stats}
      </div>
    </header>
  </div>

  <div class="project-hero-media">
    <div class="media-inner">
      <img src="../{SLUG}/00-hero.webp" width="1200" height="630" alt="{html.escape(OG_ALT)}">
    </div>
  </div>

  <div class="project-body">
    <div class="figures">{figures}</div>
{body_html(md)}

    <div class="evidence-panel">
      <p>The notebook and the figure script are in the repo, from finding the data centers in OpenStreetMap and
      EPA records to counting their neighbors and reading ComEd's federal sales reports.</p>
      <a class="btn btn-outline" href="{REPO}" target="_blank" rel="noopener">
        View the code <span class="visually-hidden">(opens in a new tab)</span>
      </a>
    </div>
  </div>
    </div>

    <aside class="blog-sidebar\""""
    a = t.index('<a class="breadcrumb"')
    b = t.index('<aside class="blog-sidebar"') + len('<aside class="blog-sidebar"')
    t = t[:a] + middle + t[b:]

    PAGE.write_text(t)
    print(f"wrote {PAGE} ({len(t):,} bytes) and {len(list(ASSETS.iterdir()))} assets")


if __name__ == "__main__":
    build()
