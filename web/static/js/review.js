(function () {
  const state = { page: 1, size: 20, sentiment: "", poi: "" };
  const listNode = document.getElementById("review-list");
  const totalNode = document.getElementById("review-total");
  const pageNode = document.getElementById("page-info");

  function tag(label) {
    const text = { positive: "正面", neutral: "中性", negative: "负面" }[label] || label;
    return `<span class="tag ${esc(label)}">${esc(text)}</span>`;
  }

  async function load() {
    const params = new URLSearchParams({
      page: state.page,
      size: state.size,
    });
    if (state.sentiment) params.set("sentiment", state.sentiment);
    if (state.poi) params.set("poi", state.poi);

    try {
      const resp = await api.get("/api/reviews?" + params.toString());
      const data = resp.data;
      totalNode.textContent = `共 ${fmt.num(data.total)} 条`;
      pageNode.textContent = `第 ${data.page} 页`;
      if (!data.rows.length) {
        listNode.innerHTML = `<p class="muted">没有符合条件的评论</p>`;
        return;
      }
      listNode.innerHTML = data.rows
        .map(
          (r) => `<article class="review-item">
            <header>
              ${tag(r.sentiment)}
              <span>${esc(r.poi_name || "未知地点")}</span>
              <span>${esc(r.date || "日期缺失")}</span>
              ${r.rating === null ? "" : `<span>评分 ${esc(r.rating)}</span>`}
              <span class="muted">${esc(r.source)}</span>
            </header>
            <p>${esc(r.text)}</p>
          </article>`
        )
        .join("");
    } catch (err) {
      listNode.innerHTML = `<p class="muted">加载失败：${esc(err.message)}</p>`;
    }
  }

  document.getElementById("btn-query").addEventListener("click", () => {
    state.sentiment = document.getElementById("filter-sentiment").value;
    state.poi = document.getElementById("filter-poi").value.trim();
    state.page = 1;
    load();
  });

  document.getElementById("btn-prev").addEventListener("click", () => {
    if (state.page > 1) {
      state.page -= 1;
      load();
    }
  });

  document.getElementById("btn-next").addEventListener("click", () => {
    state.page += 1;
    load();
  });

  load();
})();
