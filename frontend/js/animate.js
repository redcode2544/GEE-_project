/* Frame animation: preloaded GEE tile layers cycled by opacity.
   Timeline = observed frames (past, GSMaP hourly) + forecast frames (future, 3-hourly). */
const Animator = (() => {
  const RAIN_OPACITY = 0.75, CLOUD_OPACITY = 0.5;
  let frames = [];          // [{time, badge, rainLayer, cloudLayer, added}]
  let idx = 0, timer = null;
  let rainOn = true, cloudOn = true;
  let mapRef = null;
  let currentMin = 10;      // hide rain below this (mm) — synced with #rainMin

  const fmtTime = (iso) => new Date(iso).toLocaleString("th-TH", {
    timeZone: "Asia/Bangkok", weekday: "short", day: "numeric", month: "short",
    hour: "2-digit", minute: "2-digit",
  }) + " น.";

  function makeLayer(url, pane) {
    return L.tileLayer(url, { pane, opacity: 0, maxNativeZoom: 12, maxZoom: 17 });
  }

  async function load(map, minMm) {
    if (minMm != null) currentMin = minMm;
    // reset any previous frame set (threshold change reloads everything)
    if (timer) { clearInterval(timer); timer = null; document.getElementById("btnPlay").textContent = "▶"; }
    for (const f of frames) {
      if (f.added) { map.removeLayer(f.rainLayer); if (f.cloudLayer) map.removeLayer(f.cloudLayer); }
    }
    document.getElementById("frameTime").textContent = "กำลังเตรียมเฟรมภาพ…";
    const [obsR, fcR, clR] = await Promise.allSettled([
      fetch(`/api/frames/observed?min_mm=${currentMin}`).then((r) => r.ok ? r.json() : Promise.reject(r)),
      fetch(`/api/frames/forecast/rain?min_mm=${currentMin}`).then((r) => r.ok ? r.json() : Promise.reject(r)),
      fetch("/api/frames/forecast/cloud").then((r) => r.ok ? r.json() : Promise.reject(r)),
    ]);
    frames = [];

    if (obsR.status === "fulfilled") {
      for (const f of obsR.value.frames) {
        frames.push({ time: f.time, badge: "obs",
          rainLayer: makeLayer(f.tile_url, "rain"), cloudLayer: null });
      }
    }
    if (fcR.status === "fulfilled") {
      const cloudFrames = clR.status === "fulfilled" ? clR.value.frames : [];
      fcR.value.frames.forEach((f, i) => {
        frames.push({ time: f.time, badge: "fc",
          rainLayer: makeLayer(f.tile_url, "rain"),
          cloudLayer: cloudFrames[i] ? makeLayer(cloudFrames[i].tile_url, "cloud") : null });
      });
    }
    mapRef = map;
    // staggered background preload (one frame every 400 ms) instead of
    // slamming the browser with ~72 tile layers at once
    let p = 0;
    const pump = () => {
      if (p >= frames.length) return;
      ensureAdded(frames[p++]);
      setTimeout(pump, 400);
    };
    setTimeout(pump, 1500);

    const slider = document.getElementById("timeSlider");
    slider.max = Math.max(frames.length - 1, 0);
    slider.oninput = () => show(Number(slider.value));

    document.getElementById("btnPlay").onclick = toggle;
    // start at the first forecast frame (i.e. "now")
    const firstFc = frames.findIndex((f) => f.badge === "fc");
    show(firstFc >= 0 ? firstFc : 0);
    return {
      ok: frames.length > 0,
      obsError: obsR.status === "rejected", fcError: fcR.status === "rejected",
    };
  }

  function ensureAdded(f) {
    if (f.added || !mapRef) return;
    f.rainLayer.addTo(mapRef);
    if (f.cloudLayer) f.cloudLayer.addTo(mapRef);
    f.added = true;
  }

  function show(newIdx) {
    if (!frames.length) return;
    idx = Math.max(0, Math.min(newIdx, frames.length - 1));
    ensureAdded(frames[idx]);
    if (frames[idx + 1]) ensureAdded(frames[idx + 1]); // read-ahead for smooth play
    frames.forEach((f, i) => {
      f.rainLayer.setOpacity(i === idx && rainOn ? RAIN_OPACITY : 0);
      if (f.cloudLayer) f.cloudLayer.setOpacity(i === idx && cloudOn ? CLOUD_OPACITY : 0);
    });
    const f = frames[idx];
    document.getElementById("timeSlider").value = idx;
    document.getElementById("frameTime").textContent = fmtTime(f.time);
    const badge = document.getElementById("frameBadge");
    if (f.badge === "obs") {
      badge.textContent = "ตรวจวัดจริง GSMaP"; badge.className = "badge badge-obs";
      setLegend("ฝนตรวจวัด (มม./ชม.)",
        [`${currentMin}`, `${Math.round((currentMin + 20) / 2)}`, "20+"]);
    } else {
      badge.textContent = "พยากรณ์ GFS+ECMWF"; badge.className = "badge badge-fc";
      setLegend("ฝนพยากรณ์ (มม./3 ชม.)",
        [`${currentMin}`, `${Math.round((currentMin + 30) / 2)}`, "30+"]);
    }
  }

  function setLegend(title, scale) {
    document.getElementById("legendTitle").textContent = title;
    document.getElementById("legendScale").innerHTML =
      scale.map((s) => `<span>${s}</span>`).join("");
  }

  function toggle() {
    const btn = document.getElementById("btnPlay");
    if (timer) { clearInterval(timer); timer = null; btn.textContent = "▶"; return; }
    btn.textContent = "⏸";
    timer = setInterval(() => show((idx + 1) % frames.length), 550);
  }

  function setRainVisible(v) { rainOn = v; show(idx); }
  function setCloudVisible(v) { cloudOn = v; show(idx); }

  return { load, setRainVisible, setCloudVisible };
})();
