(() => {
    "use strict";

    // Os tiles do gtadb cobrem 32768 m centrados em (0, 0); esse quadrado é tratado
    // como o "mundo" Web Mercator, então coordenadas do jogo viram lng/lat aqui.
    const HALF = 16384;
    const SIZE = 32768;
    const LIST_LIMIT = 100;
    const COLORS = {
        hotel: "#e8590c",
        food: "#f59f00",
        shop: "#d6336c",
        transport: "#1971c2",
        leisure: "#9c36b5",
        public: "#c92a2a",
        landmark: "#2f9e44",
        residential: "#495057",
        industry: "#795548",
        other: "#212529",
    };

    const mercatorLat = (v) => Math.atan(Math.sinh(Math.PI * (1 - 2 * v))) * 180 / Math.PI;
    const toLngLat = (x, y) => [((x + HALF) / SIZE) * 360 - 180, mercatorLat((HALF - y) / SIZE)];
    const tileCorner = (z, x, y) => [(x / 2 ** z) * 360 - 180, mercatorLat(y / 2 ** z)];

    // Faixa de tiles existentes no zoom 8 (x 34..167, y 34..206).
    const [WEST, NORTH] = tileCorner(8, 34, 34);
    const [EAST, SOUTH] = tileCorner(8, 168, 207);
    const BOUNDS = [[WEST, SOUTH], [EAST, NORTH]];
    const MAX_BOUNDS = [[WEST - 30, Math.max(SOUTH - 8, -85)], [EAST + 30, Math.min(NORTH + 4, 85)]];

    const base = new URL(".", location.href).href;
    const $ = (sel) => document.querySelector(sel);
    const normalize = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

    const state = { places: [], byId: new Map(), labels: {}, flags: {}, enabled: new Set(), query: "", popup: null };

    const map = new maplibregl.Map({
        container: "map",
        bounds: BOUNDS,
        fitBoundsOptions: { padding: 16 },
        maxBounds: MAX_BOUNDS,
        minZoom: 2,
        maxZoom: 10,
        dragRotate: false,
        pitchWithRotate: false,
        renderWorldCopies: false,
        attributionControl: false,
        style: {
            version: 8,
            sources: {
                day: {
                    type: "raster",
                    tiles: [base + "tiles/day/{z}/{x}/{y}.jpg"],
                    tileSize: 256,
                    minzoom: 2,
                    maxzoom: 8,
                    bounds: [WEST, SOUTH, EAST, NORTH],
                },
            },
            layers: [
                { id: "background", type: "background", paint: { "background-color": "#2f90b0" } },
                { id: "day", type: "raster", source: "day" },
            ],
        },
    });
    map.touchZoomRotate.disableRotation();
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.AttributionControl({
        compact: true,
        customAttribution: 'Tiles e locais: <a href="https://map.gtadb.org">gtadb.org</a> e colaboradores, '
            + '<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> (reorganizados) · GTA VI © Rockstar Games',
    }), "bottom-right");

    const featureCollection = (places) => ({
        type: "FeatureCollection",
        features: places.map((p) => ({
            type: "Feature",
            geometry: { type: "Point", coordinates: toLngLat(p.x, p.y) },
            properties: { id: p.id, cat: p.cat },
        })),
    });

    function visiblePlaces() {
        const q = normalize(state.query);
        return state.places.filter((p) => state.enabled.has(p.cat) && (!q || p.search.includes(q)));
    }

    function popupContent(p) {
        const el = document.createElement("div");
        el.className = "popup";
        const title = document.createElement("strong");
        title.textContent = p.name;
        el.append(title);

        const where = [p.area, p.district].filter(Boolean).join(", ");
        if (where) {
            const area = document.createElement("div");
            area.className = "popup-area";
            area.textContent = where;
            el.append(area);
        }

        const meta = document.createElement("div");
        meta.className = "popup-meta";
        const cat = document.createElement("span");
        cat.className = "cat";
        cat.style.setProperty("--dot", COLORS[p.cat]);
        cat.textContent = state.labels[p.cat];
        meta.append(cat);
        for (const f of p.flags) {
            const flag = document.createElement("span");
            flag.className = "flag";
            flag.textContent = state.flags[f];
            meta.append(flag);
        }
        el.append(meta);

        if (p.real) {
            const real = document.createElement("div");
            real.className = "popup-real";
            real.textContent = "Na vida real: " + p.real;
            if (p.realLL) {
                const link = document.createElement("a");
                link.href = `https://www.google.com/maps/search/?api=1&query=${p.realLL[0]},${p.realLL[1]}`;
                link.target = "_blank";
                link.rel = "noopener";
                link.textContent = "ver no Google Maps";
                real.append(" (", link, ")");
            }
            el.append(real);
        }
        return el;
    }

    function openPlace(id, { fly = true } = {}) {
        const p = state.byId.get(id);
        if (!p) return;
        const lngLat = toLngLat(p.x, p.y);
        if (fly) map.flyTo({ center: lngLat, zoom: Math.max(map.getZoom(), 7) });
        state.popup?.remove();
        state.popup = new maplibregl.Popup({ offset: 10, maxWidth: "280px" })
            .setLngLat(lngLat)
            .setDOMContent(popupContent(p))
            .addTo(map);
        state.popup.on("close", () => map.setFilter("selected", ["==", ["get", "id"], ""]));
        map.setFilter("selected", ["==", ["get", "id"], id]);
        history.replaceState(null, "", "#" + id);
    }

    function renderList(places) {
        const list = $("#results");
        list.replaceChildren();
        for (const p of places.slice(0, LIST_LIMIT)) {
            const li = document.createElement("li");
            const btn = document.createElement("button");
            btn.type = "button";
            btn.style.setProperty("--dot", COLORS[p.cat]);
            const name = document.createElement("span");
            name.className = "name";
            name.textContent = p.name;
            const where = document.createElement("span");
            where.className = "where";
            where.textContent = [p.area, p.district].filter(Boolean).join(", ");
            btn.append(name, where);
            btn.addEventListener("click", () => openPlace(p.id));
            li.append(btn);
            list.append(li);
        }
        const total = places.length;
        $("#count").textContent = total > LIST_LIMIT
            ? `${total} locais — mostrando os ${LIST_LIMIT} primeiros, refine a busca`
            : `${total} ${total === 1 ? "local" : "locais"}`;
    }

    function applyFilters() {
        const places = visiblePlaces();
        map.getSource("places")?.setData(featureCollection(places));
        renderList(places);
    }

    function renderCategories(categories) {
        const counts = {};
        for (const p of state.places) counts[p.cat] = (counts[p.cat] || 0) + 1;
        const box = $("#categories");
        for (const c of categories) {
            if (!counts[c.id]) continue;
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "chip";
            btn.setAttribute("aria-pressed", "true");
            btn.style.setProperty("--dot", COLORS[c.id]);
            btn.textContent = `${c.label} (${counts[c.id]})`;
            btn.addEventListener("click", () => {
                const on = !state.enabled.has(c.id);
                on ? state.enabled.add(c.id) : state.enabled.delete(c.id);
                btn.setAttribute("aria-pressed", String(on));
                applyFilters();
            });
            box.append(btn);
        }
    }

    async function loadData() {
        const res = await fetch(base + "data/places.json");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
    }

    Promise.all([loadData(), new Promise((resolve) => map.on("load", resolve))])
        .then(([data]) => {
            state.labels = Object.fromEntries(data.categories.map((c) => [c.id, c.label]));
            state.flags = data.flags;
            state.places = data.places.map((p) => ({
                ...p,
                search: normalize([p.name, p.area, p.district, p.real].join(" ")),
            }));
            state.byId = new Map(state.places.map((p) => [p.id, p]));
            data.categories.forEach((c) => state.enabled.add(c.id));

            const colorMatch = ["match", ["get", "cat"]];
            for (const [cat, color] of Object.entries(COLORS)) colorMatch.push(cat, color);
            colorMatch.push(COLORS.other);

            map.addSource("places", { type: "geojson", data: featureCollection(state.places) });
            map.addLayer({
                id: "places",
                type: "circle",
                source: "places",
                paint: {
                    "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 2.5, 6, 5, 9, 8],
                    "circle-color": colorMatch,
                    "circle-stroke-color": "#ffffff",
                    "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 2, 0.5, 6, 1.5],
                },
            });
            map.addLayer({
                id: "selected",
                type: "circle",
                source: "places",
                filter: ["==", ["get", "id"], ""],
                paint: {
                    "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 6, 6, 10, 9, 14],
                    "circle-color": "rgba(0,0,0,0)",
                    "circle-stroke-color": "#ffd43b",
                    "circle-stroke-width": 3,
                },
            });

            map.on("click", "places", (e) => openPlace(e.features[0].properties.id, { fly: false }));
            map.on("mouseenter", "places", () => { map.getCanvas().style.cursor = "pointer"; });
            map.on("mouseleave", "places", () => { map.getCanvas().style.cursor = ""; });

            renderCategories(data.categories);
            renderList(state.places);
            $("#search").addEventListener("input", (e) => {
                state.query = e.target.value;
                applyFilters();
            });

            // No celular o crédito expandido cobre parte do mapa; fica recolhido no botão (i).
            if (matchMedia("(max-width: 760px)").matches) {
                document.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show");
            }

            const hashId = decodeURIComponent(location.hash.slice(1));
            if (state.byId.has(hashId)) openPlace(hashId);
        })
        .catch((err) => {
            $("#count").textContent = "Não foi possível carregar os locais. Recarregue a página.";
            console.error(err);
        });
})();
