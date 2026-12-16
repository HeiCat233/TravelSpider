(function(){
/* ============================================================
   数据大屏可视化 · spider 拓扑移植
   数据：本地预聚合 JSON（web/assets/agg/*.json），页面零计算
   主题：沿用 tourism-agent 深色变量（与 spider 同款）
   ============================================================ */
const AGG = "/assets/agg/";

const theme = {
  accent: "#4cc2a0", accent2: "#5b9dff", warn: "#f2b544",
  danger: "#e5645c", muted: "#8b9bab", line: "#263443",
  text: "#e6edf3", panel: "#17212b",
  palette: ["#4cc2a0", "#5b9dff", "#f2b544", "#e5645c", "#a78bfa", "#38bdf8", "#f472b6"],
};
const baseGrid = { left: 48, right: 24, top: 30, bottom: 44 };
const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g,
  c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtNum = (v, d = 0) => (v === null || v === undefined || Number.isNaN(v)) ? "-"
  : Number(v).toLocaleString("zh-CN", { minimumFractionDigits: d, maximumFractionDigits: d });

function initChart(id) {
  const node = document.getElementById(id);
  if (!node) return null;
  const chart = echarts.init(node, null, { renderer: "canvas" });
  window.__dashCharts = window.__dashCharts || [];
  window.__dashCharts.push(chart);
  window.addEventListener("resize", () => chart.resize());
  return chart;
}
const axisStyle = () => ({
  axisLine: { lineStyle: { color: theme.line } },
  axisLabel: { color: theme.muted, fontSize: 11 },
  splitLine: { lineStyle: { color: "rgba(38,52,67,.6)" } },
});
const tooltipStyle = () => ({
  backgroundColor: theme.panel, borderColor: theme.line,
  textStyle: { color: theme.text, fontSize: 12 },
});

async function loadJSON(name) {
  const r = await fetch(AGG + name + ".json");
  if (!r.ok) throw new Error(name + " HTTP " + r.status);
  return r.json();
}

(async function () {
  const o = await loadJSON("overview");
  const q = o;                    // overview 已含清洗/长度/来源
  const s = await loadJSON("sentiment");
  const kws = await loadJSON("keywords").then(d => d.keywords || []);
  const t = await loadJSON("topics");
  const co = await loadJSON("cooccur");
  const dr = await loadJSON("district");

  const dist = s.distribution || {};
  const set = (id, text) => { const n = document.getElementById(id); if (n) n.textContent = text; };
  set("dk-raw", fmtNum(q.collected || q.input_rows || q.total));
  set("dk-clean", fmtNum(q.total));
  set("dk-poi", fmtNum(q.poi_count));
  set("dk-len", (q.avg_text_len === null || q.avg_text_len === undefined)
    ? "-" : fmtNum(q.avg_text_len, 1) + " 字");
  set("dk-pos", q.total ? ((dist.positive || 0) / q.total * 100).toFixed(1) + "%" : "0%");
  set("dk-neg", q.total ? ((dist.negative || 0) / q.total * 100).toFixed(1) + "%" : "0%");

  /* 1. 清洗漏斗 */
  const stages = [];
  if (q.input_rows !== undefined) {
    let after = q.input_rows;
    const push = (label) => stages.push({ name: label, value: after });
    push("进入清洗 " + fmtNum(after));
    if (q.dropped_empty) { after -= q.dropped_empty; push("去空值 " + fmtNum(after)); }
    after -= q.dropped_too_short || 0; push("去过短 " + fmtNum(after));
    after -= q.dropped_noise || 0;      push("去噪声 " + fmtNum(after));
    after -= q.dropped_duplicate || 0;  push("去重入库 " + fmtNum(after));
  } else if (q.total !== undefined) {
    stages.push({ name: "清洗入库", value: q.total });
  }
  if (stages.length) initChart("d-funnel").setOption({
    tooltip: { ...tooltipStyle(), trigger: "item", formatter: "{b}" },
    series: [{ type: "funnel", left: "6%", right: "6%", top: 10, bottom: 10,
      minSize: "28%", sort: "descending", gap: 4,
      label: { color: "#0b1116", fontSize: 11, fontWeight: 600, position: "inside" },
      itemStyle: { borderColor: "#17212b", borderWidth: 1 },
      data: stages.map((item, i) => ({ ...item, itemStyle: { color: theme.palette[i % theme.palette.length] } })) }],
  });

  /* 2/3. 来源 + 品类 donut */
  const donut = (id, entries) => initChart(id).setOption({
    tooltip: { ...tooltipStyle(), trigger: "item", formatter: "{b}: {c} ({d}%)" },
    legend: { bottom: 0, textStyle: { color: theme.muted, fontSize: 11 } },
    series: [{ type: "pie", radius: ["42%", "68%"], center: ["50%", "44%"],
      data: entries,
      label: { color: theme.text, fontSize: 11, formatter: "{b} {d}%" },
      itemStyle: { borderColor: "#17212b", borderWidth: 2 }, color: theme.palette }],
  });
  if (q.source_counts) {
    const SRC = {
      ChnSentiCorp_htl_all: "酒店评论 ChnSentiCorp",
      trip_cn_sample_2026: "携程酒店评论",
      xiaohongshu: "小红书笔记",
      xiaohongshu_yn: "小红书云南笔记",
    };
    donut("d-source", Object.entries(q.source_counts).map(([name, value]) => ({ name: SRC[name] || name, value })));
  }
  if (q.category_counts) {
    const CAT = { food: "美食", travel: "旅行" };
    donut("d-category", Object.entries(q.category_counts).map(([name, value]) => ({ name: CAT[name] || name, value })));
  }

  /* 4. 内容长度分布 */
  const lenOrder = ["<100", "100-300", "300-600", "600-1000", ">=1000"];
  const lenBuckets = q.length_buckets || {};
  const lenKeys = lenOrder.filter(k => k in lenBuckets);
  if (lenKeys.length) initChart("d-rating").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" }, grid: baseGrid,
    xAxis: { type: "category", data: lenKeys, ...axisStyle() },
    yAxis: { type: "value", ...axisStyle() },
    series: [{ type: "bar", data: lenKeys.map(k => lenBuckets[k]),
      itemStyle: { color: theme.accent, borderRadius: [6, 6, 0, 0] }, barWidth: "52%" }],
  });

  /* 5. 月度发布量 */
  const monthly = q.monthly || [];
  if (monthly.length) initChart("d-monthly").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" }, grid: { ...baseGrid, bottom: 56 },
    xAxis: { type: "category", data: monthly.map(m => m.month), ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10, rotate: 45 } },
    yAxis: { type: "value", ...axisStyle() },
    dataZoom: [{ type: "inside", start: 0, end: 100 }],
    series: [{ name: "笔记量", type: "line", smooth: true, data: monthly.map(m => m.count),
      areaStyle: { color: "rgba(91,157,255,.18)" },
      lineStyle: { color: theme.accent2, width: 2 }, itemStyle: { color: theme.accent2 } }],
  });

  /* 6. 客源地 Top12 */
  const dRows = (dr.rows || []).filter(r => r.district && r.district !== "未知").slice(0, 12);
  if (dRows.length) initChart("d-district").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" }, grid: { ...baseGrid, bottom: 64 },
    xAxis: { type: "category", data: dRows.map(r => r.district), ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10, rotate: 45 } },
    yAxis: { type: "value", name: "笔记量", ...axisStyle() },
    series: [{ name: "笔记量", type: "bar", data: dRows.map(r => r.count),
      itemStyle: { color: theme.accent, borderRadius: [6, 6, 0, 0] }, barWidth: "46%" }],
  });

  /* 7. 情感三分类 */
  initChart("d-senti-pie").setOption({
    tooltip: { ...tooltipStyle(), trigger: "item", formatter: "{b}: {c} ({d}%)" },
    legend: { bottom: 0, textStyle: { color: theme.muted, fontSize: 11 } },
    series: [{ type: "pie", radius: ["42%", "68%"], center: ["50%", "44%"],
      label: { color: theme.text, fontSize: 11, formatter: "{b} {d}%" },
      itemStyle: { borderColor: "#17212b", borderWidth: 2 },
      data: [
        { name: "正面", value: dist.positive || 0, itemStyle: { color: theme.accent } },
        { name: "中性", value: dist.neutral || 0, itemStyle: { color: "#7f93a8" } },
        { name: "负面", value: dist.negative || 0, itemStyle: { color: theme.danger } },
      ] }],
  });

  /* 8. 景点 Top12 情感构成 */
  const poiRows = (s.by_poi || []).slice().sort((a, b) => b.total - a.total).slice(0, 12);
  if (poiRows.length) initChart("d-senti-poi").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    legend: { top: 0, textStyle: { color: theme.muted, fontSize: 11 } },
    grid: { ...baseGrid, left: 76, bottom: 40 },
    xAxis: { type: "value", ...axisStyle() },
    yAxis: { type: "category", data: poiRows.map(r => r.poi).reverse(), ...axisStyle() },
    series: [
      { name: "正面", type: "bar", stack: "p", data: poiRows.map(r => r.positive).reverse(), itemStyle: { color: theme.accent } },
      { name: "中性", type: "bar", stack: "p", data: poiRows.map(r => r.neutral).reverse(), itemStyle: { color: "#7f93a8" } },
      { name: "负面", type: "bar", stack: "p", data: poiRows.map(r => r.negative).reverse(), itemStyle: { color: theme.danger } },
    ],
  });

  /* 9. 月度情感构成与负面率 */
  const byMonth = (s.by_month || []).map(m => ({
    ...m, total: (m.positive || 0) + (m.neutral || 0) + (m.negative || 0) }));
  if (byMonth.length) initChart("d-senti-month").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" },
    legend: { top: 0, textStyle: { color: theme.muted, fontSize: 11 } },
    grid: { ...baseGrid, bottom: 56 },
    xAxis: { type: "category", data: byMonth.map(m => m.month), ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10, rotate: 45 } },
    yAxis: [
      { type: "value", name: "条数", ...axisStyle() },
      { type: "value", name: "负面率", axisLabel: { color: theme.muted, fontSize: 10, formatter: "{value}%" },
        ...axisStyle(), splitLine: { show: false } },
    ],
    dataZoom: [{ type: "inside", start: 0, end: 100 }],
    series: [
      { name: "正面", type: "bar", stack: "senti", data: byMonth.map(m => m.positive), itemStyle: { color: theme.accent } },
      { name: "中性", type: "bar", stack: "senti", data: byMonth.map(m => m.neutral), itemStyle: { color: "#7f93a8" } },
      { name: "负面", type: "bar", stack: "senti", data: byMonth.map(m => m.negative), itemStyle: { color: theme.danger } },
      { name: "负面率", type: "line", yAxisIndex: 1,
        data: byMonth.map(m => Number(((m.negative / m.total) * 100).toFixed(2))),
        lineStyle: { color: theme.warn, width: 2 }, itemStyle: { color: theme.warn } },
    ],
  });

  /* 10. 关键词 Top30 */
  const kws30 = kws.slice(0, 30);
  if (kws30.length) initChart("d-keywords").setOption({
    tooltip: { ...tooltipStyle(), trigger: "axis" }, grid: { ...baseGrid, bottom: 84 },
    xAxis: { type: "category", data: kws30.map(k => k.word), ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10, rotate: 50 } },
    yAxis: { type: "value", ...axisStyle() },
    series: [{ type: "bar", data: kws30.map(k => Number(k.weight.toFixed(3))),
      itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
        { offset: 0, color: theme.accent }, { offset: 1, color: "rgba(76,194,160,.25)" }]),
        borderRadius: [4, 4, 0, 0] } }],
  });

  /* 11. 词云 */
  const cloud = document.getElementById("d-wordcloud");
  if (cloud) {
    const words = kws.slice(0, 60);
    const maxW = words.length ? words[0].weight : 1;
    cloud.innerHTML = words.map((k, i) => {
      const size = Math.max(13, Math.round(40 * (k.weight / maxW) ** 0.6));
      return `<span style="font-size:${size}px;color:${theme.palette[i % theme.palette.length]};
        opacity:${0.55 + 0.45 * (1 - i / words.length)}">${esc(k.word)}</span>`;
    }).join("");
  }

  /* 12. 主题簇 */
  const clusters = t.clusters || [];
  const clusterName = (c) => {
    const words = (c.terms || []).slice(0, 3).map(x => x.word).join("·");
    return words ? "簇" + c.id + " " + words : "簇" + c.id;
  };
  if (clusters.length) initChart("d-clusters").setOption({
    tooltip: { ...tooltipStyle(), trigger: "item",
      formatter: (p) => "簇" + clusters[p.dataIndex].id + "（" + fmtNum(clusters[p.dataIndex].size) + " 条）<br/>"
        + (clusters[p.dataIndex].terms || []).slice(0, 6).map(x => esc(x.word)).join(" / ") },
    grid: { ...baseGrid, left: 60, bottom: 40 },
    xAxis: { type: "value", ...axisStyle() },
    yAxis: { type: "category", data: clusters.map(clusterName).reverse(), ...axisStyle(),
      axisLabel: { color: theme.muted, fontSize: 10 } },
    series: [{ type: "bar", data: clusters.map(c => c.size).reverse(),
      itemStyle: { color: theme.accent2, borderRadius: [0, 6, 6, 0] }, barWidth: "52%" }],
  });

  /* 13. PCA 散点 */
  const scatter = t.scatter || [];
  const pcaChart = initChart("d-pca");
  if (pcaChart && clusters.length) pcaChart.setOption({
    tooltip: { ...tooltipStyle(), trigger: "item",
      formatter: (p) => esc(p.data[2]) + "<br/>簇" + p.dataIndex + " (" + p.data[0].toFixed(3) + ", " + p.data[1].toFixed(3) + ")" },
    legend: { top: 0, data: clusters.map(clusterName), textStyle: { color: theme.muted, fontSize: 10 } },
    grid: baseGrid,
    xAxis: { type: "value", name: "PC1", nameTextStyle: { color: theme.muted }, ...axisStyle() },
    yAxis: { type: "value", name: "PC2", nameTextStyle: { color: theme.muted }, ...axisStyle() },
    series: clusters.map((c) => ({
      name: clusterName(c), type: "scatter", symbolSize: 7,
      data: scatter.filter(p => p.cluster === c.id).map(p => [p.x, p.y, p.poi]),
      itemStyle: { color: theme.palette[c.id % theme.palette.length], opacity: 0.75 },
    })),
  });

  /* 14. POI 共现网络 */
  const nodes = co.nodes || [];
  const links = co.links || [];
  if (nodes.length) {
    const maxVal = Math.max(...nodes.map(n => n.value || 1), 1);
    const maxCnt = Math.max(...links.map(l => l.count || 1), 1);
    initChart("d-cooccur").setOption({
      tooltip: { ...tooltipStyle() },
      series: [{ type: "graph", layout: "force", roam: true, draggable: true,
        data: nodes.map(n => ({
          name: n.name, value: n.value,
          symbolSize: 10 + 34 * Math.sqrt((n.value || 0) / maxVal),
          label: { show: true, color: theme.text, fontSize: 11 },
          itemStyle: { color: theme.accent },
        })),
        links: links.map(l => ({
          source: l.source, target: l.target,
          lineStyle: { width: 1 + 5 * ((l.count || 0) / maxCnt),
            color: "rgba(139,155,171,.55)", curveness: 0.18 },
          label: { show: (l.lift || 0) >= 1.5,
            formatter: l.count + " · lift " + Number(l.lift).toFixed(2),
            color: theme.muted, fontSize: 10 },
        })),
        force: { repulsion: 260, edgeLength: [70, 190], gravity: 0.08 },
        emphasis: { focus: "adjacency" },
      }],
    });
  }
})();

})();
