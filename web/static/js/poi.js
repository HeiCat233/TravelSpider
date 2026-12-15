(async function () {
  const [poiResp, coResp] = await Promise.all([api.get("/api/poi"), api.get("/api/cooccur")]);
  const allRows = poiResp.data.rows || [];
  const co = coResp.data;

  const CATEGORY_CN = { food: "美食", travel: "旅行", "文旅": "文旅" };
  const catName = (k) => CATEGORY_CN[k] || k;

  const categorySelect = document.getElementById("filter-category");
  const keywordInput = document.getElementById("filter-keyword");
  const tableBody = document.querySelector("#poi-table tbody");

  const categories = [...new Set(allRows.map((r) => r.category).filter(Boolean))].sort();
  categories.forEach((c) => categorySelect.add(new Option(catName(c), c)));

  const barChart = initChart("chart-poi-bar");
  const coChart = initChart("chart-cooccur");

  function renderTable(rows) {
    tableBody.innerHTML = rows
      .map(
        (r, i) => `<tr>
          <td>${i + 1}</td>
          <td>${esc(r.name)}</td>
          <td>${esc(catName(r.category) || "-")}</td>
          <td>${fmt.num(r.count)}</td>
          <td>${r.share === undefined ? "-" : (r.share * 100).toFixed(2) + "%"}</td>
        </tr>`
      )
      .join("");
  }

  function renderBar(rows) {
    const top = rows.slice(0, 20).reverse();
    barChart.setOption(
      {
        tooltip: { ...tooltipStyle(), trigger: "axis" },
        grid: { ...baseGrid, left: 110 },
        xAxis: { type: "value", ...axisStyle() },
        yAxis: { type: "category", data: top.map((r) => r.name), ...axisStyle() },
        series: [
          {
            type: "bar",
            data: top.map((r) => r.count),
            itemStyle: { color: theme.accent, borderRadius: [0, 6, 6, 0] },
            barWidth: "62%",
          },
        ],
      },
      true
    );
  }

  function applyFilter() {
    const category = categorySelect.value;
    const keyword = keywordInput.value.trim();
    const rows = allRows.filter(
      (r) =>
        (!category || r.category === category) &&
        (!keyword || (r.name || "").includes(keyword))
    );
    renderTable(rows);
    renderBar(rows);
  }

  categorySelect.addEventListener("change", applyFilter);
  keywordInput.addEventListener("input", applyFilter);
  document.getElementById("btn-reset").addEventListener("click", () => {
    categorySelect.value = "";
    keywordInput.value = "";
    applyFilter();
  });

  applyFilter();

  // 共现网络
  const nodes = (co.nodes || []).map((n) => ({
    name: n.name,
    value: n.value,
    symbolSize: Math.min(46, 14 + Math.sqrt(n.value) * 4),
    itemStyle: { color: theme.accent2 },
  }));
  const links = (co.links || []).map((l) => ({
    source: l.source,
    target: l.target,
    value: l.count,
    lineStyle: { width: Math.min(5, 1 + l.lift / 4), opacity: 0.55 },
  }));
  coChart.setOption({
    tooltip: { ...tooltipStyle() },
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        data: nodes,
        links,
        label: { show: true, color: theme.text, fontSize: 10, position: "right" },
        force: { repulsion: 220, edgeLength: [60, 140], gravity: 0.08 },
        lineStyle: { color: theme.line, curveness: 0.15 },
        emphasis: { focus: "adjacency", lineStyle: { color: theme.accent } },
      },
    ],
  });
})();
