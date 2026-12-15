(async function () {
  const [overview, district, sentiment, keywords] = await Promise.all([
    api.get("/api/overview"),
    api.get("/api/district"),
    api.get("/api/sentiment"),
    api.get("/api/keywords?limit=30"),
  ]);

  const o = overview.data;
  const CATEGORY_CN = { food: "美食", travel: "旅行", "未分类": "未分类" };
  const catName = (k) => CATEGORY_CN[k] || k;

  document.getElementById("kpi-total").textContent = fmt.num(o.total);
  document.getElementById("kpi-poi").textContent = fmt.num(o.poi_count);
  document.getElementById("kpi-len").textContent =
    o.avg_text_len === null || o.avg_text_len === undefined
      ? "-"
      : fmt.num(o.avg_text_len, 1) + " 字";

  const dist = sentiment.data.distribution || {};
  const pos = dist.positive || 0;
  document.getElementById("kpi-positive").textContent = fmt.pct(pos, o.total);

  // 品类构成
  const catChart = initChart("chart-category");
  const catEntries = Object.entries(o.category_counts || {}).map(([name, value]) => ({
    name: catName(name),
    value,
  }));
  catChart.setOption({
    tooltip: { ...tooltipStyle(), trigger: "item", formatter: "{b}: {c} ({d}%)" },
    legend: { bottom: 0, textStyle: { color: theme.muted, fontSize: 11 } },
    series: [
      {
        type: "pie",
        radius: ["46%", "70%"],
        center: ["50%", "44%"],
        data: catEntries,
        label: { color: theme.text, fontSize: 11, formatter: "{b} {d}%" },
        itemStyle: { borderColor: "#17212b", borderWidth: 2 },
        color: theme.palette,
      },
    ],
  });

  // 内容长度分布
  const lenChart = initChart("chart-length");
  const lenOrder = ["<100", "100-300", "300-600", "600-1000", ">=1000"];
  const lenBuckets = o.length_buckets || {};
  lenChart.setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    grid: baseGrid,
    xAxis: {
      type: "category",
      data: lenOrder.filter((k) => k in lenBuckets),
      ...axisStyle(),
    },
    yAxis: { type: "value", ...axisStyle() },
    series: [
      {
        type: "bar",
        data: lenOrder.filter((k) => k in lenBuckets).map((k) => lenBuckets[k]),
        itemStyle: { color: theme.accent, borderRadius: [6, 6, 0, 0] },
        barWidth: "52%",
      },
    ],
  });

  // 月度发布量
  const monthlyChart = initChart("chart-monthly");
  const monthly = o.monthly || [];
  monthlyChart.setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    grid: { ...baseGrid, bottom: 56 },
    xAxis: {
      type: "category",
      data: monthly.map((m) => m.month),
      ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10, rotate: 45 },
    },
    yAxis: { type: "value", ...axisStyle() },
    series: [
      {
        type: "line",
        smooth: true,
        data: monthly.map((m) => m.count),
        areaStyle: { color: "rgba(91,157,255,.18)" },
        lineStyle: { color: theme.accent2, width: 2 },
        itemStyle: { color: theme.accent2 },
      },
    ],
  });

  // 客源地 Top 12
  const districtChart = initChart("chart-district");
  const rows = (district.data.rows || [])
    .filter((r) => r.district && r.district !== "未知")
    .slice(0, 12);
  districtChart.setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    grid: { ...baseGrid, left: 90 },
    xAxis: { type: "value", ...axisStyle() },
    yAxis: {
      type: "category",
      data: rows.map((r) => r.district).reverse(),
      ...axisStyle(),
    },
    series: [
      {
        type: "bar",
        data: rows.map((r) => r.count).reverse(),
        itemStyle: { color: theme.accent2, borderRadius: [0, 6, 6, 0] },
        barWidth: "60%",
      },
    ],
  });

  // 关键词
  const kwChart = initChart("chart-keywords");
  const kws = (keywords.data.keywords || []).slice(0, 30);
  kwChart.setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    grid: { ...baseGrid, bottom: 70 },
    xAxis: {
      type: "category",
      data: kws.map((k) => k.word),
      ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10, rotate: 50 },
    },
    yAxis: { type: "value", ...axisStyle() },
    series: [
      {
        type: "bar",
        data: kws.map((k) => Number(k.weight.toFixed(3))),
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: theme.accent },
            { offset: 1, color: "rgba(76,194,160,.25)" },
          ]),
          borderRadius: [4, 4, 0, 0],
        },
      },
    ],
  });
})();
