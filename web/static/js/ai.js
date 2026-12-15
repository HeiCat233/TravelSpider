/* AI 模型页：只读 /api/ai 返回的 JSON，不依赖 torch。 */
(async function () {
  const resp = await api.get("/api/ai");
  const d = resp.data || {};

  if (!d.ready) {
    document.getElementById("ai-empty").hidden = false;
    return;
  }
  document.getElementById("ai-body").hidden = false;

  const m = d.metrics || {};
  const model = m.model || {};
  const dataset = m.dataset || {};
  const test = m.test || {};
  const labels = ["负面", "中性", "正面"];
  const pct = (v) => (v === undefined || v === null ? "-" : (v * 100).toFixed(1) + "%");

  /* ---------- 模型卡 ---------- */
  const rawName = String(model.name || "char-textcnn");
  document.getElementById("card-model").textContent =
    rawName.indexOf("char-textcnn") === 0 ? "char-TextCNN" : rawName;
  document.getElementById("card-params").textContent = fmt.num(model.param_count);
  document.getElementById("card-vocab").textContent = fmt.num(model.vocab_size);
  document.getElementById("card-len").textContent = dataset.max_len ?? "-";
  document.getElementById("card-time").textContent =
    model.elapsed_sec === undefined ? "-" : model.elapsed_sec + "s";
  document.getElementById("card-device").textContent =
    model.device && model.device.indexOf("cuda") >= 0 ? "GPU · CUDA" : "CPU";
  document.getElementById("card-epoch").textContent =
    (m.train_history && m.train_history.best_epoch) || "-";
  document.getElementById("card-test").textContent = fmt.num(test.total);

  /* ---------- 指标卡 + 每类表 ---------- */
  document.getElementById("m-acc").textContent = pct(test.accuracy);
  document.getElementById("m-f1").textContent = pct(test.macro_f1);
  document.getElementById("m-wf1").textContent = pct(test.weighted_f1);

  const tbody = document.getElementById("per-class");
  tbody.innerHTML = (test.per_class || [])
    .map(
      (row) => `
      <tr>
        <td>${esc(row.label_zh)}</td>
        <td>${(row.precision * 100).toFixed(1)}%</td>
        <td>${(row.recall * 100).toFixed(1)}%</td>
        <td>${(row.f1 * 100).toFixed(1)}%</td>
        <td>${fmt.num(row.support)}</td>
      </tr>`
    )
    .join("");

  /* ---------- 混淆矩阵 ---------- */
  const confusionChart = initChart("chart-confusion");
  if (confusionChart) {
    const mat = test.confusion_matrix || [];
    let maxV = 1;
    mat.forEach((row) => row.forEach((v) => (maxV = Math.max(maxV, v))));
    const cells = [];
    mat.forEach((row, i) => row.forEach((v, j) => cells.push([j, i, v])));
    // 正类样本量是负类的 14 倍，线性色阶会把小格子压成纯黑；
    // 用 log1p 映射颜色，标签仍显示真实条数。
    const scaled = cells.map(([x, y, v]) => [x, y, Math.log1p(v)]);
    confusionChart.setOption({
      tooltip: {
        position: "top",
        ...tooltipStyle(),
        formatter: (p) => `${labels[p.value[1]]} → ${labels[p.value[0]]}<br/>${fmt.num(p.value[2])} 条`,
      },
      grid: { left: 60, right: 24, top: 30, bottom: 60 },
      xAxis: { type: "category", data: labels, ...axisStyle(), name: "预测" },
      yAxis: { type: "category", data: labels, ...axisStyle(), name: "真实" },
      visualMap: {
        min: 0,
        max: Math.log1p(maxV),
        calculable: false,
        orient: "horizontal",
        left: "center",
        bottom: 0,
        inRange: { color: ["#17212b", "#27564c", "#4cc2a0"] },
        text: ["多", "少"],
        textStyle: { color: theme.muted },
        formatter: (v) => fmt.num(Math.round(Math.expm1(v))),
      },
      series: [
        {
          type: "heatmap",
          data: scaled,
          label: {
            show: true,
            color: "#ffffff",
            fontSize: 12,
            fontWeight: 600,
            textBorderColor: "rgba(0,0,0,.65)",
            textBorderWidth: 2,
            formatter: (p) => fmt.num(cells[p.dataIndex][2]),
          },
          emphasis: { itemStyle: { shadowBlur: 8, shadowColor: "rgba(0,0,0,.4)" } },
        },
      ],
    });
  }

  /* ---------- 训练曲线 ---------- */
  const history = (m.train_history || {});
  const epochs = history.epochs || [];
  const trainingChart = initChart("chart-training");
  if (trainingChart && epochs.length) {
    trainingChart.setOption({
      tooltip: { ...tooltipStyle(), trigger: "axis" },
      legend: {
        data: ["train loss", "val loss", "val macro-F1"],
        textStyle: { color: theme.muted, fontSize: 11 },
        top: 0,
      },
      grid: { ...baseGrid, top: 44, right: 56 },
      xAxis: { type: "category", data: epochs, ...axisStyle() },
      yAxis: [
        { type: "value", name: "loss", ...axisStyle() },
        { type: "value", name: "macro-F1", min: 0, max: 1, ...axisStyle(), splitLine: { show: false } },
      ],
      series: [
        {
          name: "train loss",
          type: "line",
          smooth: true,
          data: history.train_loss,
          lineStyle: { color: theme.accent, width: 2 },
          itemStyle: { color: theme.accent },
        },
        {
          name: "val loss",
          type: "line",
          smooth: true,
          data: history.val_loss,
          lineStyle: { color: theme.warn, width: 2 },
          itemStyle: { color: theme.warn },
        },
        {
          name: "val macro-F1",
          type: "line",
          smooth: true,
          yAxisIndex: 1,
          data: history.val_macro_f1,
          lineStyle: { color: theme.accent2, width: 2, type: "dashed" },
          itemStyle: { color: theme.accent2 },
        },
      ],
    });
  }

  /* ---------- 鲁棒性 ---------- */
  const robust = d.robustness;
  const robustChart = initChart("chart-robust");
  const attacks = (robust && robust.attacks) || [];
  // 否定注入是固定攻击（只有一个强度），单独说明，不混进强度轴
  const intensityAttacks = attacks.filter((a) => a.name !== "negate");
  const negateAttack = attacks.find((a) => a.name === "negate");
  const negateNode = document.getElementById("negate-note");
  if (negateAttack && negateNode && negateAttack.levels.length) {
    const lv = negateAttack.levels[0];
    negateNode.textContent =
      `否定注入（固定攻击，不计入强度轴）：准确率 ${(lv.accuracy * 100).toFixed(1)}%，` +
      `较基线下降 ${((robust.baseline.accuracy - lv.accuracy) * 100).toFixed(1)} 个百分点，` +
      `平均置信度从 ${(robust.baseline.mean_confidence * 100).toFixed(1)}% 降到 ${(lv.mean_confidence * 100).toFixed(1)}%。`;
  }
  if (robustChart && intensityAttacks.length) {
    const allLevels = Array.from(
      new Set(
        intensityAttacks.flatMap((a) => a.levels.map((l) => l.level))
      )
    ).sort((a, b) => a - b);
    const series = intensityAttacks.map((attack, idx) => {
      const map = {};
      attack.levels.forEach((l) => (map[l.level] = l.accuracy));
      return {
        name: attack.name_zh,
        type: "line",
        smooth: true,
        connectNulls: false,
        data: allLevels.map((lv) => (map[lv] === undefined ? null : map[lv])),
        lineStyle: { color: theme.palette[idx % theme.palette.length], width: 2 },
        itemStyle: { color: theme.palette[idx % theme.palette.length] },
      };
    });
    robustChart.setOption({
      tooltip: {
        ...tooltipStyle(),
        trigger: "axis",
        valueFormatter: (v) => (v === null ? "-" : (v * 100).toFixed(1) + "%"),
      },
      legend: { textStyle: { color: theme.muted, fontSize: 11 }, top: 0 },
      grid: { ...baseGrid, top: 44 },
      xAxis: {
        type: "category",
        data: allLevels.map((v) => (v * 100).toFixed(0) + "%"),
        ...axisStyle(),
        name: "扰动强度",
      },
      yAxis: {
        type: "value",
        min: 0.5,
        max: 1,
        ...axisStyle(),
        axisLabel: { color: theme.muted, fontSize: 11, formatter: (v) => (v * 100).toFixed(0) + "%" },
      },
      series,
    });
  }

  /* ---------- 兜底阈值扫描 ---------- */
  const fallback = m.fallback || {};
  const fallbackChart = initChart("chart-fallback");
  if (fallbackChart && (fallback.curve || []).length) {
    const curve = fallback.curve;
    fallbackChart.setOption({
      tooltip: { ...tooltipStyle(), trigger: "axis" },
      legend: {
        data: ["回退率", "兜底后准确率"],
        textStyle: { color: theme.muted, fontSize: 11 },
        top: 0,
      },
      grid: { ...baseGrid, top: 44, right: 56 },
      xAxis: {
        type: "category",
        data: curve.map((p) => p.threshold.toFixed(2)),
        ...axisStyle(),
        name: "阈值",
      },
      yAxis: [
        {
          type: "value",
          name: "回退率",
          ...axisStyle(),
          axisLabel: { color: theme.muted, fontSize: 11, formatter: (v) => (v * 100).toFixed(0) + "%" },
        },
        {
          type: "value",
          name: "准确率",
          min: 0.6,
          max: 1,
          ...axisStyle(),
          splitLine: { show: false },
          axisLabel: { color: theme.muted, fontSize: 11, formatter: (v) => (v * 100).toFixed(0) + "%" },
        },
      ],
      series: [
        {
          name: "回退率",
          type: "bar",
          data: curve.map((p) => p.rate),
          itemStyle: { color: "rgba(91,157,255,.45)", borderRadius: [4, 4, 0, 0] },
          barWidth: "50%",
        },
        {
          name: "兜底后准确率",
          type: "line",
          smooth: true,
          yAxisIndex: 1,
          data: curve.map((p) => p.accuracy),
          lineStyle: { color: theme.accent, width: 2 },
          itemStyle: { color: theme.accent },
          markLine: {
            symbol: "none",
            label: { color: theme.muted, fontSize: 10, formatter: "当前阈值" },
            lineStyle: { color: theme.warn, type: "dashed" },
            data: [{ xAxis: curve.findIndex((p) => Math.abs(p.threshold - fallback.threshold) < 1e-6) }],
          },
        },
      ],
    });
  }

  /* ---------- 错误样例 ---------- */
  const list = document.getElementById("error-list");
  const samples = d.error_samples || [];
  const zh = { negative: "负面", neutral: "中性", positive: "正面" };
  list.innerHTML = samples.length
    ? samples
        .map(
          (s) => `
        <div class="review-item">
          <header>
            <span class="tag ${esc(s.true)}">真实 ${zh[s.true] || esc(s.true)}</span>
            <span class="tag ${esc(s.pred)}">预测 ${zh[s.pred] || esc(s.pred)}</span>
            <span class="muted">置信 ${(s.prob * 100).toFixed(1)}%</span>
            <span class="muted">${esc(s.poi_key || "")}</span>
            <span class="muted">星级 ${s.rating ?? "-"} · 词典 ${zh[s.rule_label] || esc(s.rule_label || "-")}</span>
          </header>
          <p>${esc(s.text)}</p>
        </div>`
        )
        .join("")
    : '<p class="muted">没有收集到误判样例。</p>';

  /* ---------- 模型文件安全 ---------- */
  const safety = document.getElementById("model-safety");
  safety.innerHTML = `
    <div class="kv"><span>文件</span><code>${esc(model.file || "-")}</code></div>
    <div class="kv"><span>哈希</span><code>${esc(model.sha256 || "-")}</code></div>
    <div class="kv"><span>框架</span><code>${esc(model.framework || "-")}</code></div>
    <p class="muted" style="margin-top: 10px;">
      只保存 state_dict（纯张量），加载时使用 weights_only=True，避免 pickle 反序列化执行任意代码；
      模型文件 SHA-256 与清单一起留存，加载前可校验完整性。
    </p>
    <pre style="margin: 8px 0 0;">torch.load("models/${esc(model.file || "textcnn.pt")}", map_location="cpu", weights_only=True)</pre>
  `;
})();
