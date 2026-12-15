"""Flask 应用：5 个页面 + 只读 JSON API。

数据全部来自 data/processed/agg/*.json（构建期算好），
接口只做读取和过滤，保证答辩现场点击是毫秒级响应。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request, send_from_directory

from collector import config
from security.tls import ensure_cert, harden

AGG_NAMES = (
    "overview",
    "district",
    "sentiment",
    "keywords",
    "topics",
    "poi",
    "cooccur",
)


def _agg_dir() -> Path:
    return config.get_path("agg_dir")


def load_agg(name: str) -> dict[str, Any] | None:
    path = _agg_dir() / f"{name}.json"
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def has_data() -> bool:
    return all((_agg_dir() / f"{name}.json").exists() for name in AGG_NAMES)


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["JSON_AS_ASCII"] = False
    harden(app)

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        return {
            "has_data": has_data(),
            "project_name": (config.settings().get("project") or {}).get("name", "云南文旅"),
            "city": (config.settings().get("project") or {}).get("city", "云南"),
        }

    @app.route("/")
    def index():
        return render_template("index.html", page="overview")

    @app.route("/dashboard")
    def dashboard_page():
        return render_template("dashboard.html", page="dashboard")

    @app.route("/poi")
    def poi_page():
        return render_template("poi.html", page="poi")

    @app.route("/review")
    def review_page():
        return render_template("review.html", page="review")

    @app.route("/ai")
    def ai_page():
        return render_template("ai.html", page="ai")

    # ---------- API ----------

    @app.route("/api/overview")
    def api_overview():
        data = load_agg("overview")
        if data is None:
            return jsonify({"ok": False, "message": "尚未生成聚合数据，请先运行 build"}), 404
        return jsonify({"ok": True, "data": data})

    @app.route("/api/district")
    def api_district():
        data = load_agg("district") or {"rows": []}
        return jsonify({"ok": True, "data": data})

    @app.route("/api/sentiment")
    def api_sentiment():
        data = load_agg("sentiment") or {}
        return jsonify({"ok": True, "data": data})

    @app.route("/api/keywords")
    def api_keywords():
        data = load_agg("keywords") or {"keywords": []}
        limit = request.args.get("limit", type=int)
        if limit:
            data = {"keywords": data.get("keywords", [])[:limit]}
        return jsonify({"ok": True, "data": data})

    @app.route("/api/topics")
    def api_topics():
        # 主题聚类页面已下线，但数据大屏仍在消费这份聚合结果，接口保留
        data = load_agg("topics") or {"k": 0, "clusters": [], "scatter": []}
        return jsonify({"ok": True, "data": data})

    @app.route("/api/ai")
    def api_ai():
        """深度学习实验产物。训练脚本写 JSON，这里只读，不 import torch。"""
        ml_dir = config.get_path("processed_dir") / "ml"
        metrics_path = ml_dir / "metrics.json"
        if not metrics_path.exists():
            return jsonify(
                {
                    "ok": True,
                    "data": {
                        "ready": False,
                        "message": "尚未生成模型产物，先运行 ml/export_dataset.py → train_textcnn.py → evaluate.py",
                    },
                }
            )
        with open(metrics_path, "r", encoding="utf-8") as fh:
            metrics = json.load(fh)

        robustness = None
        robustness_path = ml_dir / "robustness.json"
        if robustness_path.exists():
            with open(robustness_path, "r", encoding="utf-8") as fh:
                robustness = json.load(fh)

        errors: list[dict] = []
        error_path = ml_dir / "error_samples.json"
        if error_path.exists():
            with open(error_path, "r", encoding="utf-8") as fh:
                errors = json.load(fh)

        return jsonify(
            {
                "ok": True,
                "data": {
                    "ready": True,
                    "metrics": metrics,
                    "robustness": robustness,
                    "error_samples": errors,
                },
            }
        )

    @app.route("/api/poi")
    def api_poi():
        data = load_agg("poi") or {"rows": []}
        rows = data.get("rows", [])
        district = request.args.get("district")
        category = request.args.get("category")
        keyword = request.args.get("q")
        if district:
            rows = [r for r in rows if r.get("district") == district]
        if category:
            rows = [r for r in rows if r.get("category") == category]
        if keyword:
            rows = [r for r in rows if keyword in (r.get("name") or "")]
        return jsonify({"ok": True, "data": {"rows": rows}})

    @app.route("/api/cooccur")
    def api_cooccur():
        data = load_agg("cooccur") or {"nodes": [], "links": []}
        return jsonify({"ok": True, "data": data})

    @app.route("/api/reviews")
    def api_reviews():
        """分页读取清洗后的评论。只在有数据时可读。"""
        path = config.get_path("processed_dir") / "reviews_clean.jsonl"
        if not path.exists():
            return jsonify({"ok": False, "message": "尚无清洗结果"}), 404

        page = max(request.args.get("page", 1, type=int), 1)
        size = min(request.args.get("size", 20, type=int), 200)
        sentiment_filter = request.args.get("sentiment")
        poi_filter = request.args.get("poi")

        rows: list[dict] = []
        total = 0
        start = (page - 1) * size
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                item = json.loads(line)
                if poi_filter and poi_filter not in (item.get("poi_key") or ""):
                    continue
                label = item.get("sentiment")
                if label is None:
                    # 兼容早期没有写入 sentiment 字段的清洗产物
                    from processing.sentiment import label_text

                    label = label_text(item.get("text", ""))
                if sentiment_filter and label != sentiment_filter:
                    continue
                if start <= total < start + size:
                    item["sentiment"] = label
                    rows.append(item)
                total += 1
        return jsonify({"ok": True, "data": {"rows": rows, "total": total, "page": page}})

    @app.route("/api/quality")
    def api_quality():
        path = config.get_path("processed_dir") / "quality_report.json"
        if not path.exists():
            return jsonify({"ok": True, "data": {}})
        with open(path, "r", encoding="utf-8") as fh:
            return jsonify({"ok": True, "data": json.load(fh)})

    @app.route("/api/health")
    def api_health():
        return jsonify(
            {
                "ok": True,
                "has_data": has_data(),
                "agg_dir": str(_agg_dir()),
            }
        )

    @app.route("/favicon.ico")
    def favicon():
        return send_from_directory(app.static_folder, "favicon.svg")

    return app


app = create_app()


def run(
    host: str | None = None,
    port: int | None = None,
    debug: bool = False,
    use_tls: bool | None = None,
) -> None:
    web = config.settings().get("web") or {}
    if use_tls is None:
        use_tls = bool(web.get("tls", False))
    ssl_context = None
    scheme = "http"
    if use_tls:
        cert_path, key_path = ensure_cert(host or web.get("host", "127.0.0.1"))
        ssl_context = (str(cert_path), str(key_path))
        scheme = "https"
    print(f"站点地址: {scheme}://{host or web.get('host', '127.0.0.1')}:{port or web.get('port', 8000)}")
    if use_tls:
        print("  自签证书：浏览器会提示不受信任，选择「继续访问」即可（仅课程演示）")
    app.run(
        host=host or web.get("host", "127.0.0.1"),
        port=port or int(web.get("port", 8000)),
        debug=debug,
        ssl_context=ssl_context,
    )
