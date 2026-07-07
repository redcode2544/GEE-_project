/* ECharts: 72h rain trend, daily totals, wind/cloud — dark theme, Thai labels. */
const Charts = (() => {
  const FONT = { fontFamily: '"Noto Sans Thai", "Leelawadee UI", sans-serif' };
  const AXIS = { axisLine: { lineStyle: { color: "#3a4a6b" } },
                 axisLabel: { color: "#93a3c0", fontSize: 10, ...FONT },
                 splitLine: { lineStyle: { color: "rgba(36,48,74,.6)" } } };
  let rainChart, dailyChart, windChart;

  const fmtHour = (iso) => new Date(iso).toLocaleString("th-TH", {
    timeZone: "Asia/Bangkok", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const fmtDay = (d) => new Date(d + "T00:00:00+07:00").toLocaleDateString("th-TH", {
    weekday: "short", day: "numeric", month: "short" });

  function ensure() {
    rainChart = rainChart || echarts.init(document.getElementById("chartRain"));
    dailyChart = dailyChart || echarts.init(document.getElementById("chartDaily"));
    windChart = windChart || echarts.init(document.getElementById("chartWind"));
    window.addEventListener("resize", () =>
      [rainChart, dailyChart, windChart].forEach((c) => c && c.resize()));
  }

  function base(title) {
    return {
      backgroundColor: "transparent",
      title: { text: title, textStyle: { color: "#e8eefb", fontSize: 12, ...FONT } },
      tooltip: { trigger: "axis", backgroundColor: "#16213a", borderColor: "#24304a",
                 textStyle: { color: "#e8eefb", fontSize: 11, ...FONT } },
      legend: { top: 2, right: 0, textStyle: { color: "#93a3c0", fontSize: 10, ...FONT } },
      grid: { left: 40, right: 42, top: 34, bottom: 24 },
    };
  }

  function renderRain(gee, om) {
    ensure();
    if (!gee) { rainChart.clear(); rainChart.setOption({ ...base("แนวโน้มฝน 72 ชม. (ไม่มีข้อมูล GEE)") }); return; }
    const x = gee.times.map(fmtHour);
    // Open-Meteo hourly probability -> max per 3h bin aligned to gee.times
    let probSeries = null;
    const omProb = om && om.models && (om.models.best_match || om.models.gfs_global);
    if (omProb && omProb.precipitation_probability) {
      const probByTime = {};
      om.times.forEach((t, i) => { probByTime[new Date(t + ":00+07:00").getTime()] =
        omProb.precipitation_probability[i]; });
      probSeries = gee.times.map((iso) => {
        const end = new Date(iso).getTime();
        let best = null;
        for (let h = 0; h < 3; h++) {
          const v = probByTime[end - h * 3600 * 1000];
          if (v != null) best = best == null ? v : Math.max(best, v);
        }
        return best;
      });
    }
    const series = [
      { name: "Blend", type: "bar", data: gee.blend_mm3h, itemStyle: { color: "#38bdf8" }, barMaxWidth: 10 },
      { name: "GFS", type: "line", data: gee.gfs_mm3h, symbol: "none",
        lineStyle: { width: 1.2, color: "#a78bfa" } },
    ];
    if (gee.ecmwf_mm3h) series.push({ name: "ECMWF", type: "line", data: gee.ecmwf_mm3h,
      symbol: "none", lineStyle: { width: 1.2, color: "#34d399" } });
    if (probSeries) series.push({ name: "โอกาสฝน %", type: "line", yAxisIndex: 1,
      data: probSeries, symbol: "none", lineStyle: { width: 1.5, color: "#fbbf24", type: "dashed" } });

    rainChart.setOption({
      ...base("แนวโน้มฝนราย 3 ชม. (72 ชม.ข้างหน้า)"),
      xAxis: { type: "category", data: x, ...AXIS },
      yAxis: [
        { type: "value", name: "มม./3ชม.", nameTextStyle: { color: "#93a3c0", fontSize: 10 }, ...AXIS },
        { type: "value", name: "%", max: 100, min: 0, ...AXIS, splitLine: { show: false } },
      ],
      series,
    }, true);
  }

  function renderDaily(gee, om) {
    ensure();
    if (!gee || !gee.daily_mm) { dailyChart.clear(); return; }
    const days = gee.daily_mm.map((d) => d.date);
    // Open-Meteo daily sums per model (ICT date from hourly)
    const omDaily = {};
    if (om && om.models) {
      for (const [model, vars] of Object.entries(om.models)) {
        if (!vars.precipitation) continue;
        const acc = {};
        om.times.forEach((t, i) => {
          const day = t.slice(0, 10);
          acc[day] = (acc[day] || 0) + (vars.precipitation[i] || 0);
        });
        omDaily[model] = days.map((d) => acc[d] != null ? Number(acc[d].toFixed(1)) : null);
      }
    }
    const series = [
      { name: "GEE Blend", type: "bar", data: gee.daily_mm.map((d) => d.mm),
        itemStyle: { color: "#38bdf8", borderRadius: [4, 4, 0, 0] }, barMaxWidth: 26 },
    ];
    if (omDaily.best_match) series.push({ name: "Open-Meteo", type: "bar",
      data: omDaily.best_match, itemStyle: { color: "#64748b", borderRadius: [4, 4, 0, 0] }, barMaxWidth: 26 });

    dailyChart.setOption({
      ...base("ฝนสะสมรายวัน (มม.)"),
      xAxis: { type: "category", data: days.map(fmtDay), ...AXIS },
      yAxis: { type: "value", ...AXIS },
      series,
    }, true);
  }

  function renderWind(gee) {
    ensure();
    if (!gee || !gee.wind) { windChart.clear(); return; }
    const x = gee.wind.map((w) => fmtHour(w.time));
    windChart.setOption({
      ...base("ลม 10 ม. (ม./วิ) และเมฆปกคลุม (%)"),
      xAxis: { type: "category", data: x, ...AXIS },
      yAxis: [
        { type: "value", name: "ม./วิ", ...AXIS },
        { type: "value", name: "%", max: 100, min: 0, ...AXIS, splitLine: { show: false } },
      ],
      series: [
        { name: "ความเร็วลม", type: "line", data: gee.wind.map((w) => w.speed_ms),
          symbol: "circle", symbolSize: 5, lineStyle: { color: "#38bdf8" },
          itemStyle: { color: "#38bdf8" } },
        { name: "เมฆ", type: "line", yAxisIndex: 1, symbol: "none", areaStyle: { opacity: 0.15 },
          data: gee.cloud_pct ? gee.cloud_pct.filter((_, i) => (i + 1) % 2 === 0) : [],
          lineStyle: { color: "#94a3b8", width: 1 }, itemStyle: { color: "#94a3b8" } },
      ],
    }, true);
  }

  return { renderRain, renderDaily, renderWind };
})();
