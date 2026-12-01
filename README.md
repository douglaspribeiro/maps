# Mapa de GTA VI

Site estático publicado em https://douglaspribeiro.github.io/maps/ (GitHub Pages, branch `main`).

## Editar textos

Os textos ficam em `content/`, em Markdown com front matter (`title`, `description`, `slug`):

- `content/regioes/<slug>.md` substitui a introdução da página `locais/<slug>.html`.
- `content/guias/<slug>.md` vira a página `guias/<slug>.html`. Arquivo novo = guia novo (entra no índice, no menu "Continue explorando" e no sitemap).

Depois de editar, gere as páginas e publique:

```sh
python3 tools/build.py
git add -A && git commit -m "feat: ..." && git push
```

O conversor de Markdown é mínimo: títulos, parágrafos, listas, tabelas, **negrito**, *itálico* e links.

## Atualizar dados do gtadb.org

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/rolux/gtadb.org.git /tmp/gtadb
git -C /tmp/gtadb sparse-checkout set map/data maps/tiles/6/day
python3 tools/build.py /tmp/gtadb/map/data/6/landmarks.json "$(git -C /tmp/gtadb rev-parse HEAD)"
python3 tools/import_gtadb_tiles.py /tmp/gtadb/maps/tiles/6/day tiles/day   # só se o mapa mudou
python3 tools/make_cover.py
```

Tiles e locais: gtadb.org e colaboradores, CC BY 4.0. Atualize `tiles/day/SOURCE.txt` com o commit usado.
