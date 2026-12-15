/* 通用请求封装与格式化工具。 */
const api = {
  async get(path) {
    const resp = await fetch(path, { headers: { Accept: "application/json" } });
    if (!resp.ok) {
      let message = `HTTP ${resp.status}`;
      try {
        const body = await resp.json();
        message = body.message || message;
      } catch (_) {}
      throw new Error(message);
    }
    return resp.json();
  },
};

const fmt = {
  num(value, digits = 0) {
    if (value === null || value === undefined || Number.isNaN(value)) return "-";
    return Number(value).toLocaleString("zh-CN", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  },
  pct(part, total) {
    if (!total) return "0%";
    return ((part / total) * 100).toFixed(1) + "%";
  },
};

/**
 * 把外部文本转义后再插入 innerHTML。
 * 评论正文来自第三方站点，直接拼接等于把对方的 HTML 当代码执行，
 * 这是存储型 XSS 最常见的入口。CSP 只是第二道防线，第一道在这里。
 */
function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const theme = {
  accent: "#4cc2a0",
  accent2: "#5b9dff",
  warn: "#f2b544",
  danger: "#e5645c",
  muted: "#8b9bab",
  line: "#263443",
  text: "#e6edf3",
  palette: ["#4cc2a0", "#5b9dff", "#f2b544", "#e5645c", "#a78bfa", "#38bdf8", "#f472b6"],
};

const baseGrid = { left: 48, right: 24, top: 30, bottom: 40 };

function initChart(id) {
  const node = document.getElementById(id);
  if (!node) return null;
  const chart = echarts.init(node, null, { renderer: "canvas" });
  window.addEventListener("resize", () => chart.resize());
  return chart;
}

function axisStyle() {
  return {
    axisLine: { lineStyle: { color: theme.line } },
    axisLabel: { color: theme.muted, fontSize: 11 },
    splitLine: { lineStyle: { color: "rgba(38,52,67,.6)" } },
  };
}

function tooltipStyle() {
  return {
    backgroundColor: "#17212b",
    borderColor: theme.line,
    textStyle: { color: theme.text, fontSize: 12 },
  };
}
