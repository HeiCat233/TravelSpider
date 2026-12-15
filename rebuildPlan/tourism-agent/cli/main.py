# -*- coding: utf-8 -*-
"""
统一命令行入口。

    python -m cli.main demo              # 跑 5 类问法 + 1 个越界问题，验证链路通
    python -m cli.main demo --q "..."    # 只跑一个问题，打印完整答案与轨迹
    python -m cli.main eval              # 零人工评测：探针集 + 公开标签
    python -m cli.main exp               # 实验二 + 实验三（重跑并刷新报告）
    python -m cli.main serve             # 起 Web 服务（8000）
    python -m cli.main build-data        # 重建数据集
    python -m cli.main cache             # 看缓存命中统计
    python -m cli.main runs              # 列出历史运行（答辩回放用）
    python -m cli.main runs --id abc123  # 打印某次运行的完整轨迹

设计原则：子命令只做"编排"，具体逻辑都在各模块里，CLI 里不写业务。
"""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import settings            # noqa: E402
from experiments.datasets import QUERIES        # noqa: E402

PY = sys.executable


def _run_module(mod: str, *args: str) -> int:
    cmd = [PY, "-m", mod, *args]
    print(f"$ {' '.join(cmd)}")
    return subprocess.call(cmd, cwd=str(ROOT))


def cmd_demo(args) -> int:
    from tourmind import llm
    from tourmind.agents.graph import run_tourism_analysis

    queries = [args.q] if args.q else [x["q"] for x in QUERIES]
    print(f"模型：{llm.model_name()}  真实调用：{llm.is_live()}\n")
    for q in queries:
        llm.reset_usage()
        r = run_tourism_analysis(q)
        u = llm.usage()
        nodes = "→".join(t["node"] for t in r.get("trace") or [])
        print(f"■ {q}")
        print(f"  意图 {r['intent']}｜计划 {' → '.join(r['plan'] or [])}")
        print(f"  轨迹 {nodes}")
        print(f"  调用 {u['calls']} 次｜token {u['total_tokens']}")
        print(f"  答案 {(r['answer'] or '')[:300]}")
        if r.get("warnings"):
            print(f"  ⚠ {r['warnings']}")
        print()
    return 0


def cmd_eval(args) -> int:
    rc = _run_module("eval.probe_set", "--n", str(settings.probe_size))
    rc2 = _run_module("eval.public_overall", "--n", str(args.n))
    return rc or rc2


def cmd_exp(args) -> int:
    rc = _run_module("tourmind.exp_single_vs_multi")
    rc2 = _run_module("tourmind.exp_ablation")
    return rc or rc2


def cmd_serve(args) -> int:
    server = ROOT / "webapp" / "server.py"
    print(f"$ {PY} {server}")
    return subprocess.call([PY, str(server)], cwd=str(ROOT / "webapp"))


def cmd_build_data(args) -> int:
    return _run_module("data.build_dataset")


def cmd_cache(args) -> int:
    from tourmind.absa.cache import open_cache
    c = open_cache()
    print(f"缓存文件：{c.path}")
    print(f"条目数：{len(c)}")
    print(f"本次会话 命中 {c.hits} / 未命中 {c.misses} / 写入 {c.writes}")
    return 0


def cmd_report(args) -> int:
    return _run_module("experiments.report")


def cmd_runs(args) -> int:
    from workflow.tracing import list_runs, load_run

    if args.id:
        d = load_run(args.id)
        if not d:
            print(f"没找到 run {args.id}，先用 `python -m cli.main runs` 看列表")
            return 1
        print(f"run_id   {d.get('run_id')}   保存于 {d.get('saved_at')}")
        print(f"query    {d.get('query')}")
        print(f"意图     {d.get('intent')}｜计划 {' → '.join(d.get('plan') or [])}")
        st = d.get("stats") or {}
        tu = st.get("token_usage") or {}
        trace = d.get("trace") or []
        tools = [t for t in trace if t.get("node") in ("sentiment", "issue", "trend")]
        print(f"耗时     {st.get('elapsed')}s｜模型调用 {tu.get('calls')}｜工具 {len(tools)}"
              f"｜token {tu.get('total_tokens')}（出 {tu.get('completion_tokens')}）")
        print("轨迹：")
        for t in trace:
            extra = t.get("engine") or ""
            if t.get("error"):
                extra = f"错误：{t['error']}"
            print(f"  [{t.get('ms', 0):>6}ms] {t.get('node', ''):<10}{'✓' if t.get('ok', True) else '✗'} {extra}")
        print("\n答案：")
        print(d.get("answer", ""))
        if d.get("warnings"):
            print(f"\n⚠ 审核告警：{d['warnings']}")
        return 0

    rows = list_runs(limit=args.limit)
    if not rows:
        print("还没有历史运行。跑一次 `python -m cli.main demo --q \"...\"` 就会生成。")
        return 0
    print(f"最近 {len(rows)} 次运行（cache/runs/）：\n")
    print(f"{'run_id':<14}{'时间':<21}{'节点':>4}{'毫秒':>7}{'token':>7}  问题")
    for r in rows:
        print(f"{r['run_id']:<14}{r['saved_at']:<21}{r['nodes']:>4}{r['ms']:>7}{r['tokens']:>7}  {r['query'][:36]}")
    print(f"\n看单条详情：python -m cli.main runs --id {rows[0]['run_id']}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="kunming-tourism")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("demo", help="跑测试问句，验证链路")
    p.add_argument("--q", default="", help="只跑这一个问题")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("eval", help="零人工评测（探针集 + 公开标签）")
    p.add_argument("--n", type=int, default=settings.eval_sample_size)
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("exp", help="实验二 + 实验三")
    p.set_defaults(func=cmd_exp)

    p = sub.add_parser("serve", help="起 Web 服务")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("build-data", help="重建数据集")
    p.set_defaults(func=cmd_build_data)

    p = sub.add_parser("cache", help="缓存统计")
    p.set_defaults(func=cmd_cache)

    p = sub.add_parser("runs", help="历史运行：列表或看单条详情")
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("--id", default="", help="打印该 run_id 的完整轨迹与答案")
    p.set_defaults(func=cmd_runs)

    p = sub.add_parser("report", help="从 results/ 快照重新生成 docs/03_实验报告.md")
    p.set_defaults(func=cmd_report)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())