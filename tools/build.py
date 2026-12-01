#!/usr/bin/env python3
"""Gera as páginas do site: locais/*.html, guias/*.html e sitemap.xml.

Textos editáveis à mão ficam em content/ (Markdown com front matter):
  content/regioes/<slug>.md  substitui a introdução de locais/<slug>.html
  content/guias/<slug>.md    vira guias/<slug>.html

Uso:
  build.py                                      reaproveita data/places.json (só textos mudaram)
  build.py <gtadb/map/data/6/landmarks.json> <commit>   atualiza também os locais do gtadb.org
"""

import html
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
SITE = "https://douglaspribeiro.github.io/maps/"
AD_CLIENT = "ca-pub-0090613382135714"
AD_SLOT = "1257327953"
MIN_PLACES_PER_PAGE = 8

# Ordem importa: a primeira categoria cujo conjunto de tags casar vence.
CATEGORIES = [
    ("hotel", "Hotéis", {"hotel"}),
    ("food", "Comida e bebida", {"restaurant", "fastfood", "#food", "#fastfood", "#bar", "#drinks", "#ice", "#liquor"}),
    ("shop", "Lojas", {"retail", "supermarket", "clothes", "#supermarket", "#clothes", "#clothing", "#electronics",
                       "#shoes", "#jewels", "#diamonds", "#guns", "#hair", "#tattoos", "#pharmacy", "#bikeshop", "#vendor"}),
    ("transport", "Transporte", {"transportation", "#bus", "#train", "#metro", "#metromover", "#airport",
                                            "#marina", "#gas", "#garage", "#carwash", "#modshop", "#pay'n'spray", "#blimp"}),
    ("leisure", "Lazer", {"leisure", "events", "#tennis", "#golf", "#gym", "#racetrack", "#volleyball",
                                     "#ferriswheel", "#nightclub", "#stripclub"}),
    ("public", "Serviços públicos", {"government", "public", "utilities", "church", "#police", "#hospital", "#jail",
                                      "#airbase", "#bank"}),
    ("landmark", "Turismo e natureza", {"landmark", "natural", "#landmark", "#sculpture", "#curiosity"}),
    ("residential", "Residencial", {"residential", "#safehouse"}),
    ("industry", "Indústria", {"industrial", "agriculture", "office", "construction"}),
    ("other", "Outros", set()),
]
FLAGS = {"enterable": "Pode entrar", "unconfirmed": "Não confirmado", "demolished": "Demolido", "closed": "Fechado"}


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


# Fallback para locais sem tag: palavra-chave no nome. Ordem importa ("Coffee Shop" é comida, não loja).
NAME_RULES = [
    ("hotel", r"hotel|motel|inn|(?<!auto )resort(?! services)|suites|lodge"),
    ("food", r"restaurant|caf[eé]?|bar|grill|pizza|pizzeria|bakery|sushi|kitchen|diner|juice|coffee|bistro|"
             r"taqueria|burgers?|lounge|deli|cantina|wines?|food"),
    ("public", r"police|fire|church|bank|medical|hospital|clinic|school|library|court|hall|guard|lifeguard|"
               r"post office|prison|jail"),
    ("transport", r"parking|bridge|tunnel|station|train|bus|garage|auto|cars?|rent|gas|marina|pier|boats?|"
                  r"dealership|repair|causeway|highway|interchange|port|ferry"),
    ("leisure", r"park|beach|oceanarium|gallery|club|grandstands|sports|stadium|arena|theat(er|re)|cinema|"
                r"museum|golf|gym|zoo|aquarium"),
    ("residential", r"apartments|house|condominiums|condos?|cabin|residence|villas?|estates?|homes|trailer"),
    ("industry", r"warehouse|factory|plant|industrial|offices?|shipyard|depot"),
    ("shop", r"shop|store|market|mart|boutique|fashion|pawn|tattoos?|salon|beauty|liquor|pharmacy|smoke|"
             r"botanica|convenience|outlet|mall|jewel(le)?ry|barber|cleaners|laundromat|plaza"),
    ("landmark", r"river|lake|creek|canal|bay|hill|national|island|key|point|swamp|lagoon|tower|monument"),
]
NAME_RULES = [(cid, re.compile(rf"\b({pattern})\b", re.IGNORECASE)) for cid, pattern in NAME_RULES]


def category_of(tags: set, name: str, district: str) -> str:
    for cid, _, match in CATEGORIES:
        if tags & match:
            return cid
    if "Raceway" in district:
        return "leisure"
    for cid, pattern in NAME_RULES:
        if pattern.search(name):
            return cid
    return "other"


def load_places(src: Path) -> list:
    raw = json.loads(src.read_text(encoding="utf-8"))
    places = []
    for lid, item in raw.items():
        name, coords, real_name, real_coords, tags = item[0], item[1], item[3], item[4], set(item[6])
        if not name or name.startswith("?") or not coords:
            continue
        parts = name.split(", ")
        district = parts[-1] if len(parts) > 1 else ""
        places.append({
            "id": lid,
            "name": parts[0],
            "area": ", ".join(parts[1:-1]),
            "district": district,
            "cat": category_of(tags, parts[0], district),
            "flags": [f for f in FLAGS if f in tags],
            "x": round(coords[0], 1),
            "y": round(coords[1], 1),
            "real": real_name,
            "realLL": real_coords or None,
        })
    places.sort(key=lambda p: (p["name"].strip("\"'“” ").lower(), p["id"]))
    return places


def page_groups(places: list) -> dict:
    counts = Counter(p["district"] for p in places)
    groups = defaultdict(list)
    for p in places:
        key = p["district"] if p["district"] and counts[p["district"]] >= MIN_PLACES_PER_PAGE else ""
        groups[key].append(p)
    return groups


def parse_md(path: Path) -> tuple:
    """Separa o front matter (chave: valor entre linhas ---) do corpo Markdown."""
    text = path.read_text(encoding="utf-8")
    meta = {}
    if text.startswith("---\n"):
        end = text.index("\n---", 4)
        for line in text[4:end].splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip()] = value.strip().strip('"')
        text = text[end + 4:]
    return meta, text


def md_inline(text: str) -> str:
    out = html.escape(text, quote=False)
    out = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
                 lambda m: f'<a href="{m.group(2).replace(chr(34), "&quot;")}">{m.group(1)}</a>', out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<!\*)\*([^*\s][^*]*)\*(?!\*)", r"<em>\1</em>", out)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", out)


def md_table(rows: list) -> str:
    def cells(row: str) -> list:
        return [c.strip() for c in row.strip().strip("|").split("|")]
    header, body = cells(rows[0]), [cells(r) for r in rows[2:]]
    thead = "".join(f"<th>{md_inline(c)}</th>" for c in header)
    tbody = "".join("<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in r) + "</tr>\n" for r in body)
    return f'<div class="table-wrap"><table class="places"><thead><tr>{thead}</tr></thead>\n<tbody>\n{tbody}</tbody></table></div>'


BLOCK_START = re.compile(r"^(#{1,6}\s|\s*[-*]\s|\s*\d+\.\s|\s*\|)")


def md_to_html(md: str) -> str:
    """Conversor mínimo: títulos, parágrafos, listas, tabelas, negrito, itálico e links."""
    lines, out, i = md.splitlines(), [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif m := re.match(r"^(#{1,6})\s+(.*)$", line):
            level = len(m.group(1))
            out.append(f"<h{level}>{md_inline(m.group(2))}</h{level}>")
            i += 1
        elif line.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(md_table(rows))
        elif m := re.match(r"^\s*(?:([-*])|(\d+)\.)\s+", line):
            ordered = m.group(2) is not None
            pattern = re.compile(r"^\s*\d+\.\s+" if ordered else r"^\s*[-*]\s+")
            items = []
            while i < len(lines) and pattern.match(lines[i]):
                items.append(md_inline(pattern.sub("", lines[i])))
                i += 1
            tag = "ol" if ordered else "ul"
            start = f' start="{m.group(2)}"' if ordered and m.group(2) != "1" else ""
            out.append(f"<{tag}{start}>" + "".join(f"<li>{x}</li>" for x in items) + f"</{tag}>")
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not BLOCK_START.match(lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{md_inline(' '.join(para))}</p>")
    return "\n".join(out)


def head(title: str, description: str, path: str, prefix: str, og_type: str = "website") -> str:
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{html.escape(title)}</title>
    <meta name="description" content="{html.escape(description)}">
    <link rel="canonical" href="{SITE}{path}">
    <meta property="og:type" content="{og_type}">
    <meta property="og:title" content="{html.escape(title)}">
    <meta property="og:description" content="{html.escape(description)}">
    <meta property="og:image" content="{SITE}assets/og.jpg">
    <meta property="og:locale" content="pt_BR">
    <meta name="twitter:card" content="summary_large_image">
    <link rel="icon" href="{prefix}assets/favicon.svg" type="image/svg+xml">
    <link rel="stylesheet" href="{prefix}assets/site.css">
    <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={AD_CLIENT}" crossorigin="anonymous"></script>
</head>
<body>
    <header class="site-header">
        <a class="brand" href="{prefix}">Mapa de GTA VI</a>
        <nav>
            <a href="{prefix}">Mapa</a>
            <a href="{prefix}locais/">Locais</a>
            <a href="{prefix}guias/">Guias</a>
            <a href="{prefix}sobre.html">Sobre</a>
        </nav>
    </header>
    <main class="page">
"""


def ad_block() -> str:
    return f"""        <section class="ad" aria-label="Publicidade">
            <ins class="adsbygoogle" style="display:block" data-ad-client="{AD_CLIENT}" data-ad-slot="{AD_SLOT}"
                 data-ad-format="auto" data-full-width-responsive="true"></ins>
            <script>(adsbygoogle = window.adsbygoogle || []).push({{}});</script>
        </section>
"""


def foot(prefix: str) -> str:
    return f"""    </main>
    <footer class="site-footer">
        <p>Tiles e dados dos locais: <a href="https://map.gtadb.org">gtadb.org</a> e colaboradores,
            <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>, reorganizados para este site.</p>
        <p>Site de fã, não oficial. Grand Theft Auto e Leonida são marcas e propriedade da Rockstar Games e da Take-Two Interactive.</p>
        <p><a href="{prefix}sobre.html">Sobre e contato</a> · <a href="/privacy.html">Política de privacidade</a></p>
    </footer>
</body>
</html>
"""


def place_row(p: dict, labels: dict) -> str:
    flags = "".join(f' <span class="flag">{FLAGS[f]}</span>' for f in p["flags"])
    area = f'<span class="area">{html.escape(p["area"])}</span>' if p["area"] else ""
    real = html.escape(p["real"]) if p["real"] else '<span class="muted">—</span>'
    return f"""            <tr>
                <td><a href="../#{p['id']}">{html.escape(p['name'])}</a>{flags}{area}</td>
                <td>{labels[p['cat']]}</td>
                <td>{real}</td>
            </tr>
"""


def district_page(title_name: str, places: list, path: str, labels: dict, slug: str) -> str:
    cats = Counter(labels[p["cat"]] for p in places if p["cat"] != "other")
    top = ", ".join(f"{c.lower()} ({n})" for c, n in cats.most_common(3))
    with_real = sum(1 for p in places if p["real"])
    title = f"{title_name} — locais em GTA VI"
    description = f"{len(places)} locais de {title_name} em GTA VI, com categoria e equivalente na vida real."
    intro = f"""<p>{len(places)} locais catalogados em {html.escape(title_name)}.{f" As categorias mais comuns são {top}." if top else ""}
            {with_real} deles têm um equivalente conhecido na vida real, na região de Miami e do sul da Flórida, que inspirou Leonida.</p>"""
    # Texto escrito à mão em content/regioes/<slug>.md substitui o parágrafo gerado.
    custom = CONTENT / "regioes" / f"{slug}.md"
    if custom.exists():
        meta, body = parse_md(custom)
        description = meta.get("description", description)
        intro = md_to_html(re.sub(r"^# .*\n", "", body.lstrip()))
    rows = "".join(place_row(p, labels) for p in places)
    return (
        head(title, description, path, "../")
        + f"""        <nav class="crumbs"><a href="./">Locais</a> › {html.escape(title_name)}</nav>
        <h1>{html.escape(title_name)}</h1>
        {intro}
        <p>Clique no nome de um local para abri-lo no mapa interativo.</p>
"""
        + ad_block()
        + f"""        <table class="places">
            <thead><tr><th>Local</th><th>Categoria</th><th>Na vida real</th></tr></thead>
            <tbody>
{rows}            </tbody>
        </table>
"""
        + foot("../")
    )


def index_page(groups: dict, labels: dict, total: int) -> str:
    named = sorted((k for k in groups if k), key=lambda k: (-len(groups[k]), k))
    items = "".join(
        f'            <li><a href="{slugify(k)}.html">{html.escape(k)}</a> <span class="muted">{len(groups[k])} locais</span></li>\n'
        for k in named
    )
    if groups.get(""):
        items += f'            <li><a href="outros.html">Outras regiões</a> <span class="muted">{len(groups[""])} locais</span></li>\n'
    return (
        head("Locais de GTA VI por região", f"Lista de {total} locais de Leonida em GTA VI, separados por região.",
             "locais/", "../")
        + f"""        <h1>Locais de GTA VI por região</h1>
        <p>{total} locais de Leonida, o estado fictício de GTA VI, separados por região. Cada local tem categoria,
            situação (por exemplo, se dá para entrar) e, quando existe, o lugar da vida real que serviu de inspiração.</p>
        <p>A lista vem do trabalho de mapeamento da comunidade reunido no <a href="https://map.gtadb.org">gtadb.org</a>
            e é atualizada conforme novos locais são confirmados no jogo.</p>
"""
        + ad_block()
        + f"""        <ul class="regions">
{items}        </ul>
"""
        + foot("../")
    )


def load_guides() -> list:
    guides = []
    for path in sorted((CONTENT / "guias").glob("*.md")):
        meta, body = parse_md(path)
        guides.append({"slug": meta.get("slug", path.stem), "title": meta["title"],
                       "description": meta["description"], "body": body})
    return guides


def guide_page(guide: dict, guides: list) -> str:
    article = md_to_html(guide["body"])
    # Anúncio depois do primeiro parágrafo, longe do título.
    first_p = article.find("</p>")
    if first_p != -1:
        article = article[:first_p + 4] + "\n" + ad_block() + article[first_p + 4:]
    others = "".join(f'            <li><a href="{g["slug"]}.html">{html.escape(g["title"])}</a></li>\n'
                     for g in guides if g["slug"] != guide["slug"])
    return (
        head(guide["title"], guide["description"], f"guias/{guide['slug']}.html", "../", og_type="article")
        + f"""        <nav class="crumbs"><a href="./">Guias</a> › {html.escape(guide['title'])}</nav>
        <article class="article">
{article}
        </article>
        <aside class="more">
            <h2>Continue explorando</h2>
            <ul>
                <li><a href="../">Abrir o mapa interativo de Leonida</a></li>
                <li><a href="../locais/">Ver todos os locais por região</a></li>
{others}            </ul>
        </aside>
"""
        + foot("../")
    )


def guides_index(guides: list) -> str:
    items = "".join(
        f"""            <li>
                <a href="{g['slug']}.html">{html.escape(g['title'])}</a>
                <p>{html.escape(g['description'])}</p>
            </li>
"""
        for g in guides
    )
    return (
        head("Guias de GTA VI", "Artigos sobre o mapa de GTA VI: tamanho de Leonida, hotéis e os lugares reais de Miami e da Flórida que inspiraram o jogo.",
             "guias/", "../")
        + f"""        <h1>Guias de GTA VI</h1>
        <p>Artigos sobre Leonida feitos a partir dos dados do mapa: quanto o mundo de GTA VI é maior que o de GTA V,
            quais hotéis existem de verdade em Miami e outros lugares reais que inspiraram o jogo.</p>
"""
        + ad_block()
        + f"""        <ul class="guides">
{items}        </ul>
"""
        + foot("../")
    )


def main(src: Path | None, commit: str | None) -> None:
    labels = {cid: label for cid, label, _ in CATEGORIES}
    data_file = ROOT / "data/places.json"
    if src:
        places = load_places(src)
        data = {
            "source": {"name": "gtadb.org", "url": "https://map.gtadb.org", "license": "CC BY 4.0", "commit": commit},
            "categories": [{"id": cid, "label": label} for cid, label, _ in CATEGORIES],
            "flags": FLAGS,
            "places": places,
        }
        data_file.parent.mkdir(exist_ok=True)
        data_file.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    else:
        places = json.loads(data_file.read_text(encoding="utf-8"))["places"]

    out = ROOT / "locais"
    out.mkdir(exist_ok=True)
    for old in out.glob("*.html"):
        old.unlink()
    groups = page_groups(places)
    pages = ["", "sobre.html", "locais/", "guias/"]
    for key, group in groups.items():
        slug = slugify(key) if key else "outros"
        path = f"locais/{slug}.html"
        (out / f"{slug}.html").write_text(district_page(key or "Outras regiões", group, path, labels, slug), encoding="utf-8")
        pages.append(path)
    (out / "index.html").write_text(index_page(groups, labels, len(places)), encoding="utf-8")

    guides_dir = ROOT / "guias"
    guides_dir.mkdir(exist_ok=True)
    for old in guides_dir.glob("*.html"):
        old.unlink()
    guides = load_guides()
    for guide in guides:
        (guides_dir / f"{guide['slug']}.html").write_text(guide_page(guide, guides), encoding="utf-8")
        pages.append(f"guias/{guide['slug']}.html")
    (guides_dir / "index.html").write_text(guides_index(guides), encoding="utf-8")

    today = date.today().isoformat()
    urls = "".join(f"  <url><loc>{SITE}{p}</loc><lastmod>{today}</lastmod></url>\n" for p in pages)
    (ROOT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n',
        encoding="utf-8",
    )
    cats = Counter(p["cat"] for p in places)
    print(f"{len(places)} locais, {len(groups)} páginas de região, {len(guides)} guias, categorias: {dict(cats)}")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        main(None, None)
    elif len(sys.argv) == 3:
        main(Path(sys.argv[1]), sys.argv[2])
    else:
        sys.exit(__doc__)
