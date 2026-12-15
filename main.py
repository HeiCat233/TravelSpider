#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""云南文旅数据采集、分析与安全存储平台 —— 命令行入口。

子命令：
    crawl    采集（默认 dry-run，只打印计划；加 --live 才真发请求）
    import   导入外部数据集（按 config/dataset_map.yaml 映射）
    clean    清洗 + 去重
    build    聚合产物（供前端读取）
    serve    启动可视化站点
    demo     启动独立安全演示
    pipeline 一次性跑 clean -> build

约定：
- 默认不联网。任何真实请求都必须显式加 --live。
- 采集失败就是失败，不产出占位数据。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from collector import config
from collector.http import build_client
from collector.models import STATUS_OK, Review, load_jsonl
from collector.scheduler import Scheduler, build_checkpoint_path, save_manifest


def cmd_crawl(args: argparse.Namespace) -> int:
    settings = config.settings()
    live = bool(args.live)
    sources = config.sources()
    if args.source:
        wanted = {s.strip() for s in args.source.split(",") if s.strip()}
        sources = [s for s in sources if s["id"] in wanted]
        if not sources:
            print(f"[错误] 没有匹配的采集源: {args.source}")
            return 2

    print("=" * 74)
    print(f"  云南文旅采集器 · {'LIVE（会真实发请求）' if live else 'DRY-RUN（不联网）'}")
    print("=" * 74)

    client = build_client(settings, allow_network=live)
    scheduler = Scheduler(
        client=client,
        settings=settings,
        limit=args.limit,
        checkpoint_path=None,
    )

    if not live:
        for source in sources:
            if not source.get("enabled", True):
                print(f"[跳过] {source['id']}: 配置为 disabled —— {source.get('note', '')}")
                continue
            plan = scheduler.plan(source)
            print("  " + plan.describe())
        print("-" * 74)
        print("  以上为计划。确认后加 --live 执行，例如：")
        print("    python main.py crawl --live --limit 20 --source qyer")
        print("=" * 74)
        return 0

    total_rows: list[Review] = []
    results = []
    for source in sources:
        if not source.get("enabled", True):
            print(f"[跳过] {source['id']}: 配置为 disabled")
            continue
        scheduler.checkpoint_path = build_checkpoint_path(source["id"])
        result = scheduler.run_source(source)
        results.append(result)
        total_rows.extend(result.rows)
        mark = "OK" if result.status == STATUS_OK else result.status.upper()
        print(
            f"[{mark}] {source['id']}: {len(result.rows)} 行  "
            f"{result.elapsed:.1f}s  {result.note}"
        )

    if total_rows:
        out = config.ensure_dir("data/raw") / "crawl.jsonl"
        written = scheduler.save_output(total_rows, out)
        print(f"\n写入 {written} 行 -> {out}")

    manifest = config.ensure_dir("data/manifests") / "crawl_manifest.json"
    save_manifest(manifest, results, mode="live")
    print(f"运行清单 -> {manifest}")
    client.close()
    return 0 if any(r.status == STATUS_OK for r in results) else 1


def cmd_import(args: argparse.Namespace) -> int:
    from collector.importer import ImportError_, import_dataset

    path = Path(args.path).expanduser()
    try:
        meta = import_dataset(
            path=path,
            profile_name=args.profile,
            out_name=args.name,
            limit=args.limit,
        )
    except ImportError_ as exc:
        print(f"[导入失败] {exc}")
        return 2

    print("=" * 74)
    print("  外部数据集导入完成")
    print("=" * 74)
    print(f"  原始文件: {meta['origin_file']}")
    print(f"  映射配置: {meta['profile']}")
    print(f"  输入行数: {meta['input_rows']}")
    print(f"  有效行数: {meta['output_rows']}")
    print(f"  输出路径: data/raw/{meta['source']}.jsonl")
    print("=" * 74)
    print("  下一步: python main.py clean && python main.py build")
    return 0


def cmd_clean(args: argparse.Namespace) -> int:
    from processing.clean import clean_reviews, load_raw, save_processed

    reviews = load_raw()
    if not reviews:
        print("[提示] data/raw 下没有可清洗的数据。先运行 crawl --live 或 import。")
        return 1

    cleaned, stats = clean_reviews(reviews)
    path = save_processed(cleaned, stats)
    payload = stats.to_dict()
    print("=" * 74)
    print("  清洗完成")
    print("=" * 74)
    print(f"  输入 {payload['input_rows']} 行 -> 保留 {payload['kept']} 行")
    print(f"  空文本 {payload['dropped_empty']} · 过短 {payload['dropped_too_short']}"
          f" · 过长 {payload['dropped_too_long']} · 噪声 {payload['dropped_noise']}"
          f" · 重复 {payload['dropped_duplicate']}")
    print(f"  去重率 {payload['dedup_rate'] * 100:.2f}%")
    print(f"  缺失评分 {payload['missing_rating']} · 缺失日期 {payload['missing_date']}")
    print(f"  输出 -> {path}")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    from processing.aggregate import build_all

    path = config.get_path("processed_dir") / "reviews_clean.jsonl"
    if not path.exists():
        print("[提示] 没有清洗结果，先运行 python main.py clean")
        return 1

    reviews = load_jsonl(str(path))
    if not reviews:
        print("[提示] 清洗结果为空")
        return 1

    outputs = build_all(reviews)
    print("=" * 74)
    print(f"  聚合完成，共 {len(reviews)} 条评论")
    print("=" * 74)
    for name, out in outputs.items():
        print(f"  {name:<10} -> {out.relative_to(config.project_root())}")
    print("=" * 74)
    print("  下一步: python main.py serve")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from web.app import run as run_web

    web = config.settings().get("web") or {}
    host = args.host or web.get("host", "127.0.0.1")
    port = args.port or int(web.get("port", 8000))
    run_web(host=host, port=port, debug=args.debug, use_tls=True if args.tls else None)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    from security.demo.app import run as run_demo

    demo = config.settings().get("demo") or {}
    host = args.host or demo.get("host", "127.0.0.1")
    port = args.port or int(demo.get("port", 8100))
    run_demo(host=host, port=port, use_tls=True if args.tls else None)
    return 0


def cmd_pipeline(args: argparse.Namespace) -> int:
    code = cmd_clean(args)
    if code != 0:
        return code
    return cmd_build(args)


def cmd_status(args: argparse.Namespace) -> int:
    """打印当前数据状态，方便确认各阶段是否已跑过。"""
    raw_dir = config.get_path("raw_dir")
    processed = config.get_path("processed_dir")
    agg_dir = config.get_path("agg_dir")

    raw_files = sorted(raw_dir.glob("*.jsonl")) if raw_dir.exists() else []
    raw_rows = sum(_count_lines(p) for p in raw_files)
    clean_path = processed / "reviews_clean.jsonl"
    clean_rows = _count_lines(clean_path) if clean_path.exists() else 0
    agg_files = sorted(agg_dir.glob("*.json")) if agg_dir.exists() else []

    print("=" * 74)
    print("  数据状态")
    print("=" * 74)
    print(f"  raw 文件      {len(raw_files)} 个，共 {raw_rows} 行")
    for path in raw_files:
        print(f"    - {path.name:<28} {_count_lines(path):>8} 行")
    print(f"  清洗结果      {clean_rows} 行  ({clean_path.name if clean_path.exists() else '未生成'})")
    print(f"  聚合产物      {len(agg_files)} 个")
    for path in agg_files:
        print(f"    - {path.name}")
    print("=" * 74)
    return 0


def _count_lines(path: Path) -> int:
    if not path.exists():
        return 0
    with open(path, "r", encoding="utf-8") as fh:
        return sum(1 for line in fh if line.strip())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="云南文旅数据采集、分析与安全存储平台",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python main.py crawl                 # 只看计划，不联网\n"
            "  python main.py crawl --live --limit 20 --source qyer\n"
            "  python main.py import --path data.csv --profile demo\n"
            "  python main.py pipeline              # clean + build\n"
            "  python main.py serve                 # 可视化站点\n"
            "  python main.py demo                  # 安全演示\n"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_crawl = sub.add_parser("crawl", help="采集（默认 dry-run）")
    p_crawl.add_argument("--live", action="store_true", help="真正发网络请求")
    p_crawl.add_argument("--limit", type=int, default=None, help="每个源最多保留多少行")
    p_crawl.add_argument("--source", type=str, default="", help="只跑指定源，逗号分隔")
    p_crawl.set_defaults(func=cmd_crawl)

    p_import = sub.add_parser("import", help="导入外部数据集")
    p_import.add_argument("--path", required=True, help="数据集文件路径")
    p_import.add_argument("--profile", default="demo", help="dataset_map.yaml 里的 profile 名")
    p_import.add_argument("--name", default=None, help="输出名，默认取 profile 的 source")
    p_import.add_argument("--limit", type=int, default=None, help="只导入前 N 行")
    p_import.set_defaults(func=cmd_import)

    p_clean = sub.add_parser("clean", help="清洗与去重")
    p_clean.set_defaults(func=cmd_clean)

    p_build = sub.add_parser("build", help="生成聚合产物")
    p_build.set_defaults(func=cmd_build)

    p_pipeline = sub.add_parser("pipeline", help="clean + build")
    p_pipeline.set_defaults(func=cmd_pipeline)

    p_serve = sub.add_parser("serve", help="启动可视化站点")
    p_serve.add_argument("--host", default=None)
    p_serve.add_argument("--port", type=int, default=None)
    p_serve.add_argument("--debug", action="store_true")
    p_serve.add_argument("--tls", action="store_true", help="启用自签 HTTPS（默认 HTTP）")
    p_serve.set_defaults(func=cmd_serve)

    p_demo = sub.add_parser("demo", help="启动独立安全演示")
    p_demo.add_argument("--host", default=None)
    p_demo.add_argument("--port", type=int, default=None)
    p_demo.add_argument("--tls", action="store_true", help="启用自签 HTTPS（默认 HTTP）")
    p_demo.set_defaults(func=cmd_demo)

    p_status = sub.add_parser("status", help="查看数据状态")
    p_status.set_defaults(func=cmd_status)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        print("\n[中断]")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
