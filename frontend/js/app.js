/* App bootstrap: health banner, station table, selection, GIF export, layer toggles. */
(() => {
  let stationRows = [];
  let selectedId = null;
  let sortKey = "total72", sortAsc = false;

  const $ = (id) => document.getElementById(id);
  const fmt = (v, suffix = "") => (v == null ? "–" : `${v}${suffix}`);

  const fmtDateTime = (iso) => iso ? new Date(iso).toLocaleString("th-TH", {
    timeZone: "Asia/Bangkok", day: "numeric", month: "short",
    hour: "2-digit", minute: "2-digit" }) + " น." : "–";

  // ---------- table helpers ----------
  const val = (row, key) => {
    switch (key) {
      case "name": return row.name;
      case "province_th": return row.province_th || "";
      case "rain24": return row.observed ? row.observed.rain24_mm : null;
      case "d1": return row.forecast?.daily_mm?.[0]?.mm ?? null;
      case "d2": return row.forecast?.daily_mm?.[1]?.mm ?? null;
      case "d3": return row.forecast?.daily_mm?.[2]?.mm ?? null;
      case "total72": return row.forecast ? row.forecast.total72_mm : null;
      case "prob": return row.prob_max_pct;
      default: return null;
    }
  };

  const rainClass = (mm) => {
    if (mm == null) return "";
    if (mm >= 90) return "heavy";
    if (mm >= 35) return "moderate";
    if (mm >= 10) return "light";
    return "";
  };

  function renderTable() {
    const tbody = document.querySelector("#stationTable tbody");
    const rows = [...stationRows].sort((a, b) => {
      const av = val(a, sortKey), bv = val(b, sortKey);
      if (av == null) return 1;
      if (bv == null) return -1;
      const cmp = typeof av === "string" ? av.localeCompare(bv, "th") : av - bv;
      return sortAsc ? cmp : -cmp;
    });
    tbody.innerHTML = rows.map((r) => `
      <tr data-id="${r.id}" class="${r.id === selectedId ? "selected" : ""}">
        <td>${r.name}</td>
        <td>${r.province_th || "–"}</td>
        <td>${fmt(val(r, "rain24"))}</td>
        <td class="${rainClass(val(r, "d1"))}">${fmt(val(r, "d1"))}</td>
        <td class="${rainClass(val(r, "d2"))}">${fmt(val(r, "d2"))}</td>
        <td class="${rainClass(val(r, "d3"))}">${fmt(val(r, "d3"))}</td>
        <td class="${rainClass(val(r, "total72"))}">${fmt(val(r, "total72"))}</td>
        <td>${fmt(val(r, "prob"), "%")}</td>
      </tr>`).join("");
    tbody.querySelectorAll("tr").forEach((tr) =>
      tr.addEventListener("click", () => selectStation(tr.dataset.id)));
  }

  document.querySelectorAll("#stationTable th").forEach((th) => {
    th.addEventListener("click", () => {
      const k = th.dataset.k === "province_th" ? "province_th" : th.dataset.k;
      if (sortKey === k) sortAsc = !sortAsc; else { sortKey = k; sortAsc = k === "name"; }
      document.querySelectorAll("#stationTable th").forEach((t) => t.classList.remove("sorted"));
      th.classList.add("sorted");
      renderTable();
    });
  });

  // ---------- station detail ----------
  async function selectStation(id) {
    selectedId = id;
    renderTable();
    MapView.highlightStation(id);
    const row = stationRows.find((r) => r.id === id);
    $("detailTitle").textContent = `📍 ${row.name}`;
    const admin = row.tambon
      ? `ต.${row.tambon_th || row.tambon} · อ.${row.amphoe} · จ.${row.province_th}` : "";
    $("detailMeta").innerHTML =
      `${admin}<br>พิกัด ${row.lat.toFixed(4)}, ${row.lon.toFixed(4)}`;
    $("statCards").innerHTML = `<div class="muted">กำลังโหลดสถิติ…</div>`;

    try {
      const d = await (await fetch(`/api/station/${id}/series`)).json();
      renderStatCards(row, d);
      const om = d.openmeteo;
      Charts.renderRain(d.gee, om);
      Charts.renderDaily(d.gee, om);
      Charts.renderWind(d.gee);
    } catch (err) {
      $("statCards").innerHTML = `<div class="muted">โหลดข้อมูลสถานีไม่สำเร็จ: ${err.message}</div>`;
    }
  }

  function renderStatCards(row, d) {
    const g = d.gee;
    const spread = g && g.ecmwf_mm3h
      ? ` <span class="u">(GFS ${fmt(g.total72_gfs_mm)} / EC ${fmt(g.total72_ecmwf_mm)})</span>` : "";
    const normal = row.normal_daily_mm;
    const obs = row.observed;
    const pctNormal = obs && normal ? Math.round((obs.rain24_mm / normal) * 100) : null;
    $("statCards").innerHTML = `
      <div class="stat-card hl"><div class="v">${fmt(g?.total72_mm)}<span class="u">มม.</span></div>
        <div class="k">พยากรณ์รวม 72 ชม.${spread}</div></div>
      <div class="stat-card"><div class="v">${fmt(row.prob_max_pct)}<span class="u">%</span></div>
        <div class="k">โอกาสฝนสูงสุด (Open-Meteo)</div></div>
      <div class="stat-card"><div class="v">${fmt(obs?.rain24_mm)}<span class="u">มม.</span></div>
        <div class="k">ฝนจริง 24 ชม.ผ่านมา (GSMaP)${pctNormal != null ? ` · ${pctNormal}% ของค่าปกติ` : ""}</div></div>
      <div class="stat-card"><div class="v">${fmt(g?.max3h_mm)}<span class="u">มม./3ชม.</span></div>
        <div class="k">ฝนหนักสุดในช่วงพยากรณ์</div></div>`;
  }

  // ---------- GIF modal ----------
  function bindGif(btnId, kind, title) {
    $(btnId).addEventListener("click", async () => {
      $("gifModal").classList.remove("hidden");
      $("gifTitle").textContent = title;
      $("gifImg").classList.add("hidden");
      $("gifStatus").textContent =
        "กำลังเรนเดอร์บนเซิร์ฟเวอร์ Google Earth Engine… (อาจใช้เวลา 30–90 วินาที)";
      $("gifNote").textContent = "";
      try {
        const resp = await fetch(`/api/video/${kind}`);
        if (!resp.ok) {
          const d = await resp.json().catch(() => ({}));
          const msg = typeof d.detail === "string" ? d.detail
            : (d.detail && d.detail.message) || resp.statusText;
          throw new Error(msg);
        }
        const d = await resp.json();
        $("gifImg").src = d.gif_url;
        $("gifImg").onload = () => {
          $("gifStatus").textContent = `${d.frames} เฟรม · ${fmtDateTime(d.start)} → ${fmtDateTime(d.end)}`;
          $("gifImg").classList.remove("hidden");
          $("gifNote").innerHTML = `${d.note} · <a href="${d.gif_url}" target="_blank" style="color:#38bdf8">เปิด/ดาวน์โหลด GIF</a>`;
        };
      } catch (err) {
        $("gifStatus").textContent = "สร้างวิดีโอไม่สำเร็จ: " + (err.message || err);
      }
    });
  }

  // ---------- bootstrap ----------
  async function init() {
    MapView.init();
    MapView.loadTambon();

    // layer toggles
    $("toggleRain").onchange = (e) => Animator.setRainVisible(e.target.checked);
    $("rainMin").onchange = (e) => Animator.load(MapView.map, parseFloat(e.target.value));
    $("toggleCloud").onchange = (e) => Animator.setCloudVisible(e.target.checked);
    $("toggleRadar").onchange = (e) => MapView.setRadarVisible(e.target.checked);
    $("toggleTambon").onchange = (e) => MapView.setTambonVisible(e.target.checked);
    $("toggleLabels").onchange = (e) => MapView.setLabelsVisible(e.target.checked);
    $("gifClose").onclick = () => $("gifModal").classList.add("hidden");
    bindGif("btnGifForecast", "forecast", "วิดีโอพยากรณ์ฝน+เมฆ 72 ชม.ข้างหน้า");
    bindGif("btnGifObserved", "observed", "วิดีโอฝนตรวจวัดจริง 24 ชม.ที่ผ่านมา");

    // health first (fast) — shows EE banner immediately if auth is missing
    try {
      const h = await (await fetch("/api/health")).json();
      if (!h.ee.initialized) {
        $("eeBanner").textContent =
          "⚠ Earth Engine ยังไม่พร้อม: " + (h.ee.error || "ยังไม่ได้ authenticate") +
          " — แผนที่ฝน/วิดีโอจะไม่แสดง (ตาราง Open-Meteo ยังใช้ได้) ดูวิธีแก้ใน README";
        $("eeBanner").classList.remove("hidden");
      }
    } catch { /* server down is obvious enough */ }

    // stations summary (slow on first call — GEE reductions)
    $("runInfo").textContent = "กำลังดึงข้อมูลจาก Earth Engine + Open-Meteo…";
    const data = await (await fetch("/api/stations")).json();
    stationRows = data.stations;
    $("stationCount").textContent = `(${stationRows.length})`;
    renderTable();
    MapView.addStations(stationRows, selectStation);

    const fcMeta = data.forecast_meta || {};
    const obsMeta = data.observed_meta || {};
    $("runInfo").innerHTML =
      `ข้อมูลจริงล่าสุด (GSMaP): <b>${fmtDateTime(obsMeta.latest_data_time)}</b><br>` +
      `รอบพยากรณ์ GFS: <b>${fmtDateTime(fcMeta.gfs_run)}</b> · ECMWF: <b>${fmtDateTime(fcMeta.ecmwf_run)}</b>`;
    if (data.ee_error && !$("eeBanner").textContent) {
      $("eeBanner").textContent = "⚠ " + data.ee_error;
      $("eeBanner").classList.remove("hidden");
    }

    // animation frames (slowest — starts after the table is usable)
    const res = await Animator.load(MapView.map, parseFloat($("rainMin").value));
    if (!res.ok) {
      $("frameTime").textContent = "ไม่มีเฟรมภาพ (ต้องเชื่อมต่อ Earth Engine ก่อน)";
    }

    // auto-select wettest station
    const wettest = [...stationRows].sort((a, b) =>
      (val(b, "total72") ?? -1) - (val(a, "total72") ?? -1))[0];
    if (wettest && val(wettest, "total72") != null) selectStation(wettest.id);
  }

  init().catch((err) => {
    $("runInfo").textContent = "เริ่มต้นไม่สำเร็จ: " + err.message;
    console.error(err);
  });
})();
