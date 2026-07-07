/* Map setup: satellite basemaps, tambon boundaries, station markers + Thai labels. */
const MapView = (() => {
  let map, tambonLayer;
  let radarLayers = [], radarTimer = null, radarIdx = 0;
  const labelMarkers = [];
  const dotMarkers = {};

  function init() {
    map = L.map("map", { zoomControl: true, minZoom: 5, maxZoom: 17 })
      .setView([18.3, 99.2], 7);

    // panes: cloud < rain < radar < tambon < labels
    const panes = { cloud: 340, rain: 350, radar: 360, tambon: 420, labels: 650 };
    for (const [name, z] of Object.entries(panes)) {
      map.createPane(name).style.zIndex = z;
    }

    const esri = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      { maxZoom: 17, attribution: "Tiles © Esri — Source: Esri, Maxar, Earthstar Geographics, GIS User Community" });
    const eox = L.tileLayer(
      "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg",
      { maxZoom: 15, attribution: "Sentinel-2 cloudless — s2maps.eu by EOX (Copernicus Sentinel data 2024), CC BY-NC-SA 4.0" });
    const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
      { maxZoom: 19, attribution: "© OpenStreetMap contributors" });

    esri.addTo(map);
    L.control.layers(
      { "ดาวเทียม (Esri)": esri, "ดาวเทียม (Sentinel-2)": eox, "แผนที่ถนน (OSM)": osm },
      {}, { position: "topleft", collapsed: true }).addTo(map);
    L.control.scale({ metric: true, imperial: false }).addTo(map);
    return map;
  }

  async function loadTambon() {
    try {
      const resp = await fetch("data/tambon.geojson");
      if (!resp.ok) throw new Error("tambon.geojson not found — run scripts/prepare_boundaries.py");
      const gj = await resp.json();
      tambonLayer = L.geoJSON(gj, {
        pane: "tambon",
        style: { color: "#ffffff", weight: 0.6, opacity: 0.55, fillOpacity: 0 },
        onEachFeature: (f, layer) => {
          const p = f.properties;
          const tName = p.tt || p.t, pName = p.pt || p.p;
          layer.bindTooltip(`ต.${tName} · อ.${p.a}<br>จ.${pName}`,
            { sticky: true, className: "tambon-tip" });
          layer.on("mouseover", () => layer.setStyle({ weight: 1.6, opacity: 0.95 }));
          layer.on("mouseout", () => layer.setStyle({ weight: 0.6, opacity: 0.55 }));
        },
      }).addTo(map);
    } catch (err) {
      console.warn("tambon layer:", err.message);
    }
  }

  function addStations(stations, onSelect) {
    for (const s of stations) {
      const dot = L.circleMarker([s.lat, s.lon], {
        pane: "labels", radius: 5, color: "#ffffff", weight: 1.5,
        fillColor: "#f87171", fillOpacity: 0.95,
      }).addTo(map);
      dot.on("click", () => onSelect(s.id));
      dot.bindTooltip(() => {
        const admin = s.tambon ? `ต.${s.tambon_th || s.tambon} อ.${s.amphoe} จ.${s.province_th}` : "";
        return `<b>${s.name}</b><br>${admin}`;
      }, { className: "tambon-tip", direction: "top", offset: [0, -6] });
      dotMarkers[s.id] = dot;

      const label = L.marker([s.lat, s.lon], {
        pane: "labels", interactive: false,
        icon: L.divIcon({ className: "station-label", iconSize: null, iconAnchor: [-7, 8],
          html: `<span>${s.name}</span>` }),
      }).addTo(map);
      labelMarkers.push(label);
    }
  }

  function setLabelsVisible(show) {
    for (const m of labelMarkers) {
      const el = m.getElement();
      if (el) el.style.display = show ? "" : "none";
    }
  }

  function setTambonVisible(show) {
    if (!tambonLayer) return;
    if (show) map.addLayer(tambonLayer); else map.removeLayer(tambonLayer);
  }

  function highlightStation(id) {
    for (const [sid, dot] of Object.entries(dotMarkers)) {
      dot.setStyle({ fillColor: sid === id ? "#38bdf8" : "#f87171", radius: sid === id ? 7 : 5 });
    }
    const dot = dotMarkers[id];
    if (dot) map.flyTo(dot.getLatLng(), Math.max(map.getZoom(), 10), { duration: 0.7 });
  }

  // ---- TMD radar via RainViewer: animated loop of the past-2h frames ----
  function stopRadar() {
    if (radarTimer) { clearInterval(radarTimer); radarTimer = null; }
    radarLayers.forEach((r) => map.removeLayer(r.layer));
    radarLayers = [];
    document.getElementById("radarInfo").classList.add("hidden");
  }

  function showRadarFrame(i) {
    radarIdx = i;
    radarLayers.forEach((r, j) => r.layer.setOpacity(j === i ? 0.8 : 0));
    const t = new Date(radarLayers[i].time * 1000).toLocaleTimeString("th-TH",
      { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Bangkok" });
    const el = document.getElementById("radarInfo");
    el.textContent = `📡 เรดาร์ TMD ${t} น.`;
    el.classList.remove("hidden");
  }

  async function setRadarVisible(show) {
    stopRadar();
    if (!show) return;
    try {
      const cat = await (await fetch("/api/radar")).json();
      const past = (cat.radar && cat.radar.past) || [];
      if (!past.length) throw new Error("ไม่มีเฟรมเรดาร์ในขณะนี้");
      radarLayers = past.map((fr) => ({
        time: fr.time,
        layer: L.tileLayer(`${cat.host}${fr.path}/256/{z}/{x}/{y}/2/1_1.png`, {
          pane: "radar", opacity: 0, maxNativeZoom: 7, maxZoom: 17,
          attribution: "Radar: RainViewer / กรมอุตุนิยมวิทยา (TMD)",
        }),
      }));
      radarLayers.forEach((r) => r.layer.addTo(map));
      showRadarFrame(radarLayers.length - 1);          // latest first
      radarTimer = setInterval(() =>
        showRadarFrame((radarIdx + 1) % radarLayers.length), 600);
    } catch (err) {
      console.warn("radar:", err.message);
      document.getElementById("radarInfo").textContent = "📡 เรดาร์: " + err.message;
      document.getElementById("radarInfo").classList.remove("hidden");
    }
  }

  return { init, loadTambon, addStations, setLabelsVisible, setTambonVisible,
           highlightStation, setRadarVisible, get map() { return map; } };
})();
