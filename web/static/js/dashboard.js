/* 数据大屏：一页集中展示全部聚合产物。数据全部来自预聚合 JSON，页面零计算。 */
(async function () {
  const [overview, quality, district, sentiment, keywords, topics, cooccur] =
    await Promise.all([
      api.get("/api/overview"),
      api.get("/api/quality"),
      api.get("/api/district"),
      api.get("/api/sentiment"),
      api.get("/api/keywords?limit=60"),
      api.get("/api/topics"),
      api.get("/api/cooccur"),
    ]);

  const o = overview.data;
  const q = quality.data || {};
  const s = sentiment.data || {};
  const t = topics.data || {};

  /* ---------- KPI ---------- */
  const dist = s.distribution || {};
  const set = (id, text) => {
    const node = document.getElementById(id);
    if (node) node.textContent = text;
  };
  set("k-dash-raw", fmt.num(q.collected || q.input_rows || o.total));
  set("k-dash-clean", fmt.num(o.total));
  set("k-dash-poi", fmt.num(o.poi_count));
  set(
    "k-dash-rating",
    o.avg_text_len === null || o.avg_text_len === undefined
      ? "-"
      : fmt.num(o.avg_text_len, 1) + " 字"
  );
  set("k-dash-pos", fmt.pct(dist.positive || 0, o.total));
  set("k-dash-neu", fmt.pct(dist.neutral || 0, o.total));
  set("k-dash-neg", fmt.pct(dist.negative || 0, o.total));
  set("k-dash-dedup", q.dedup_rate === undefined ? "-" : (q.dedup_rate * 100).toFixed(2) + "%");

  /* ---------- 1. 清洗漏斗 ---------- */
  const stages = [];
  if (q.input_rows !== undefined) {
    let after = q.input_rows;
    const push = (label) => stages.push({ name: label, value: after });
    push(`进入清洗 ${fmt.num(after)}`);
    if (q.dropped_empty) {
      after -= q.dropped_empty;
      push(`去空值 ${fmt.num(after)}`);
    }
    after -= q.dropped_too_short || 0;
    push(`去过短 ${fmt.num(after)}`);
    after -= q.dropped_noise || 0;
    push(`去噪声/广告 ${fmt.num(after)}`);
    after -= q.dropped_duplicate || 0;
    push(`去重后入库 ${fmt.num(after)}`);
  }
  initChart("d-funnel").setOption({
    tooltip: { ...tooltipStyle(), trigger: "item", formatter: "{b}" },
    series: [
      {
        type: "funnel",
        left: "6%",
        right: "6%",
        top: 10,
        bottom: 10,
        minSize: "28%",
        sort: "descending",
        gap: 4,
        label: { color: "#0b1116", fontSize: 11, fontWeight: 600, position: "inside" },
        itemStyle: { borderColor: "#17212b", borderWidth: 1 },
        data: stages.map((item, i) => ({
          ...item,
          itemStyle: { color: theme.palette[i % theme.palette.length] },
        })),
      },
    ],
  });

  /* ---------- 2. 内容长度分布 ---------- */
  const lenOrder = ["<100", "100-300", "300-600", "600-1000", ">=1000"];
  const lenBuckets = o.length_buckets || {};
  const lenKeys = lenOrder.filter((k) => k in lenBuckets);
  initChart("d-rating").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    grid: baseGrid,
    xAxis: { type: "category", data: lenKeys, ...axisStyle() },
    yAxis: { type: "value", ...axisStyle() },
    series: [
      {
        type: "bar",
        data: lenKeys.map((k) => lenBuckets[k]),
        itemStyle: { color: theme.accent, borderRadius: [6, 6, 0, 0] },
        barWidth: "52%",
      },
    ],
  });

  /* ---------- 3. 来源构成 / 4. 品类构成 ---------- */
  const donut = (id, entries) =>
    initChart(id).setOption({
      tooltip: { ...tooltipStyle(), trigger: "item", formatter: "{b}: {c} ({d}%)" },
      legend: { bottom: 0, textStyle: { color: theme.muted, fontSize: 11 } },
      series: [
        {
          type: "pie",
          radius: ["42%", "68%"],
          center: ["50%", "44%"],
          data: entries,
          label: { color: theme.text, fontSize: 11, formatter: "{b} {d}%" },
          itemStyle: { borderColor: "#17212b", borderWidth: 2 },
          color: theme.palette,
        },
      ],
    });
  donut(
    "d-source",
    Object.entries(o.source_counts || {}).map(([name, value]) => ({ name, value }))
  );
  donut(
    "d-category",
    Object.entries(o.category_counts || {}).map(([name, value]) => ({ name, value }))
  );

  /* ---------- 5. 月度发布量 ---------- */
  const monthly = o.monthly || [];
  initChart("d-monthly").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    grid: { ...baseGrid, bottom: 56 },
    xAxis: {
      type: "category",
      data: monthly.map((m) => m.month),
      ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10, rotate: 45 },
    },
    yAxis: { type: "value", ...axisStyle() },
    dataZoom: [{ type: "inside", start: 0, end: 100 }],
    series: [
      {
        name: "笔记量",
        type: "line",
        smooth: true,
        data: monthly.map((m) => m.count),
        areaStyle: { color: "rgba(91,157,255,.18)" },
        lineStyle: { color: theme.accent2, width: 2 },
        itemStyle: { color: theme.accent2 },
      },
    ],
  });

  /* ---------- 6. 客源地 Top12 ---------- */
  const dRows = ((district.data || {}).rows || [])
    .filter((r) => r.district && r.district !== "未知")
    .slice(0, 12);
  initChart("d-district").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    grid: { ...baseGrid, bottom: 64, left: 80 },
    xAxis: {
      type: "category",
      data: dRows.map((r) => r.district),
      ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10, rotate: 45 },
    },
    yAxis: { type: "value", name: "笔记量", ...axisStyle() },
    series: [
      {
        name: "笔记量",
        type: "bar",
        data: dRows.map((r) => r.count),
        itemStyle: { color: theme.accent, borderRadius: [6, 6, 0, 0] },
        barWidth: "46%",
      },
    ],
  });

  /* ---------- 7. 情感三分类 ---------- */
  initChart("d-senti-pie").setOption({
    tooltip: { ...tooltipStyle(), trigger: "item", formatter: "{b}: {c} ({d}%)" },
    legend: { bottom: 0, textStyle: { color: theme.muted, fontSize: 11 } },
    series: [
      {
        type: "pie",
        radius: ["42%", "68%"],
        center: ["50%", "44%"],
        label: { color: theme.text, fontSize: 11, formatter: "{b} {d}%" },
        itemStyle: { borderColor: "#17212b", borderWidth: 2 },
        data: [
          { name: "正面", value: dist.positive || 0, itemStyle: { color: theme.accent } },
          { name: "中性", value: dist.neutral || 0, itemStyle: { color: "#7f93a8" } },
          { name: "负面", value: dist.negative || 0, itemStyle: { color: theme.danger } },
        ],
      },
    ],
  });

  /* ---------- 8. 月度情感构成与负面率 ---------- */
  const byMonth = (s.by_month || []).map((m) => ({
    ...m,
    total: (m.positive || 0) + (m.neutral || 0) + (m.negative || 0),
  }));
  initChart("d-senti-month").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    legend: { top: 0, textStyle: { color: theme.muted, fontSize: 11 } },
    grid: { ...baseGrid, bottom: 56 },
    xAxis: {
      type: "category",
      data: byMonth.map((m) => m.month),
      ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10, rotate: 45 },
    },
    yAxis: [
      { type: "value", name: "条数", ...axisStyle() },
      {
        type: "value",
        name: "负面率",
        axisLabel: { color: theme.muted, fontSize: 10, formatter: "{value}%" },
        ...axisStyle(),
        splitLine: { show: false },
      },
    ],
    dataZoom: [{ type: "inside", start: 0, end: 100 }],
    series: [
      { name: "正面", type: "bar", stack: "senti", data: byMonth.map((m) => m.positive), itemStyle: { color: theme.accent } },
      { name: "中性", type: "bar", stack: "senti", data: byMonth.map((m) => m.neutral), itemStyle: { color: "#7f93a8" } },
      { name: "负面", type: "bar", stack: "senti", data: byMonth.map((m) => m.negative), itemStyle: { color: theme.danger } },
      {
        name: "负面率",
        type: "line",
        yAxisIndex: 1,
        data: byMonth.map((m) => Number(((m.negative / m.total) * 100).toFixed(2))),
        lineStyle: { color: theme.warn, width: 2 },
        itemStyle: { color: theme.warn },
      },
    ],
  });

  /* ---------- 9. Top12 POI 情感构成 ---------- */
  const poiRows = (s.by_poi || []).slice().sort((a, b) => b.total - a.total).slice(0, 12);
  initChart("d-senti-poi").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    legend: { top: 0, textStyle: { color: theme.muted, fontSize: 11 } },
    grid: { ...baseGrid, left: 76, bottom: 40 },
    xAxis: { type: "value", ...axisStyle() },
    yAxis: {
      type: "category",
      data: poiRows.map((r) => r.poi).reverse(),
      ...axisStyle(),
    },
    series: [
      { name: "正面", type: "bar", stack: "p", data: poiRows.map((r) => r.positive).reverse(), itemStyle: { color: theme.accent } },
      { name: "中性", type: "bar", stack: "p", data: poiRows.map((r) => r.neutral).reverse(), itemStyle: { color: "#7f93a8" } },
      { name: "负面", type: "bar", stack: "p", data: poiRows.map((r) => r.negative).reverse(), itemStyle: { color: theme.danger } },
    ],
  });

  /* ---------- 10. 关键词 Top30 ---------- */
  const kws = ((keywords.data || {}).keywords || []).slice(0, 30);
  initChart("d-keywords").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    grid: { ...baseGrid, bottom: 84 },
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

  /* ---------- 11. 词云（字号随权重衰减） ---------- */
  const cloud = document.getElementById("d-wordcloud");
  if (cloud) {
    const words = ((keywords.data || {}).keywords || []).slice(0, 60);
    const maxW = words.length ? words[0].weight : 1;
    cloud.innerHTML = words
      .map((k, i) => {
        const size = Math.max(13, Math.round(40 * (k.weight / maxW) ** 0.6));
        const color = theme.palette[i % theme.palette.length];
        return `<span style="font-size:${size}px;color:${color};opacity:${
          0.55 + 0.45 * (1 - i / words.length)
        }">${esc(k.word)}</span>`;
      })
      .join("");
  }

  /* ---------- 12. 主题簇规模与代表词 ---------- */
  const clusters = t.clusters || [];
  const clusterName = (c) => {
    const words = (c.terms || []).slice(0, 3).map((x) => x.word).join("·");
    return words ? `簇${c.id} ${words}` : `簇${c.id}`;
  };
  initChart("d-clusters").setOption({
    tooltip: {
      ...tooltipStyle(),
      trigger: "item",
      formatter: (p) =>
        `簇${clusters[p.dataIndex].id}（${fmt.num(clusters[p.dataIndex].size)} 条）<br/>` +
        (clusters[p.dataIndex].terms || [])
          .slice(0, 6)
          .map((x) => esc(x.word))
          .join(" / "),
    },
    grid: { ...baseGrid, left: 60, bottom: 40 },
    xAxis: { type: "value", ...axisStyle() },
    yAxis: {
      type: "category",
      data: clusters.map(clusterName).reverse(),
      ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10 },
    },
    series: [
      {
        type: "bar",
        data: clusters.map((c) => c.size).reverse(),
        itemStyle: { color: theme.accent2, borderRadius: [0, 6, 6, 0] },
        barWidth: "52%",
      },
    ],
  });

  /* ---------- 13. PCA 散点 ---------- */
  const scatter = t.scatter || [];
  const pcaChart = initChart("d-pca");
  pcaChart.setOption({
    tooltip: { ...tooltipStyle(), trigger: "item", formatter: (p) => `${esc(p.data[2])}<br/>簇${p.dataIndex} (${p.data[0].toFixed(3)}, ${p.data[1].toFixed(3)})` },
    legend: { top: 0, data: clusters.map(clusterName), textStyle: { color: theme.muted, fontSize: 10 } },
    grid: baseGrid,
    xAxis: { type: "value", name: "PC1", nameTextStyle: { color: theme.muted }, ...axisStyle() },
    yAxis: { type: "value", name: "PC2", nameTextStyle: { color: theme.muted }, ...axisStyle() },
    series: clusters.map((c) => ({
      name: clusterName(c),
      type: "scatter",
      symbolSize: 7,
      data: scatter
        .filter((p) => p.cluster === c.id)
        .map((p) => [p.x, p.y, p.poi]),
      itemStyle: { color: theme.palette[c.id % theme.palette.length], opacity: 0.75 },
    })),
  });

  /* ---------- 14. POI 共现网络 ---------- */
  const nodes = (cooccur.data || {}).nodes || [];
  const links = (cooccur.data || {}).links || [];
  const maxVal = Math.max(...nodes.map((n) => n.value || 1), 1);
  const maxCnt = Math.max(...links.map((l) => l.count || 1), 1);
  initChart("d-cooccur").setOption({
    tooltip: { ...tooltipStyle() },
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        draggable: true,
        data: nodes.map((n) => ({
          name: n.name,
          value: n.value,
          symbolSize: 10 + 34 * Math.sqrt((n.value || 0) / maxVal),
          label: { show: true, color: theme.text, fontSize: 11 },
          itemStyle: { color: theme.accent },
        })),
        links: links.map((l) => ({
          source: l.source,
          target: l.target,
          lineStyle: {
            width: 1 + 5 * ((l.count || 0) / maxCnt),
            color: "rgba(139,155,171,.55)",
            curveness: 0.18,
          },
          label: {
            show: (l.lift || 0) >= 1.5,
            formatter: `${l.count} · lift ${Number(l.lift).toFixed(2)}`,
            color: theme.muted,
            fontSize: 10,
          },
        })),
        force: { repulsion: 260, edgeLength: [70, 190], gravity: 0.08 },
        emphasis: { focus: "adjacency" },
      },
    ],
  });
})();
