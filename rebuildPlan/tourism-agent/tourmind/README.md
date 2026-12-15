# tourmind · ABSA + 多智能体工作流

> **已迁移（P1 重构）**：这个包现在只是兼容层，每个文件 3 行转发到新位置。
> 真正实现在 `absa/`（任务一）、`workflow/`（任务二）、`data_layer/`、`contracts/`、`core/`、`serving/`。
> 旧路径的 `python -m tourmind.xxx` 与 `from tourmind.xxx import ...` 仍可用；
> 新代码请按 `docs/01_架构说明.md` 第七节的对照表换成新路径。

课程项目《基于大语言模型与多智能体协作的昆明文旅评论智能分析与决策系统》的两条核心链路：
方面级情感分析（ABSA）与 LangGraph 多智能体工作流。

## 一、怎么跑

```powershell
# 环境（已建好）
conda activate kunming-tourism
cd C:\Users\yl杨琳\Doubao\chats\2026-12-06\new-chat-1

# 自检：ABSA + 工作流
python -m tourmind.run_demo

# 只跑一头
python -m tourmind.run_demo absa
python -m tourmind.run_demo graph

# 评估链路冒烟（预测 → 指标）
python -m tourmind.eval_smoke
```

模型配置写在项目根目录 `.env`（见 `.env.example`），当前已接入 DeepSeek `deepseek-flash`。
没填 key 时自动降级为关键词规则（`model` 字段会标 `rule-v2`），链路、接口、评估脚本照常工作，
只是分析质量是基线水平。

| 指标 | 规则基线 | deepseek-flash |
|---|---|---|
| 方面抽取 F1 | 0.800 | 0.889 |
| 方面情感 acc | 0.900 | 1.000 |
| 证据命中率 | 1.000 | 1.000 |
| 整体情感 acc | 0.500 | 1.000 |

（10 条人工标注冒烟集，只证明方向正确，正式结果要等 100 条标注跑完。）

## 二、两个对外接口

```python
from tourmind.absa import analyze_reviews
from tourmind.agents.graph import run_tourism_analysis

# 任务一：方面级情感分析
results = analyze_reviews(reviews)      # reviews: list[Review] 或 list[dict]

# 任务二：多智能体分析
out = run_tourism_analysis("石林景区周边民宿最近游客主要抱怨什么？")
```

### analyze_reviews 的输出

```json
[{
  "review_id": "C06173",
  "overall": "negative",
  "aspects": [
    {"aspect": "服务", "opinion": "服务差", "sentiment": "negative", "evidence": "服务差"}
  ],
  "model": "qwen-plus",
  "prompt_version": "v1",
  "error": null
}]
```

- `aspect` 只能是 9+1 定长枚举（`景色/环境/价格/交通/服务/卫生/排队/设施/餐饮/其他`），模型自造的方面会被丢弃
- `evidence` 是原文片段，评估时会做 substring 命中校验
- `model` 和 `prompt_version` 必须落到结果里，实验才能复现
- 单条失败不抛异常，`error` 字段记原因

### run_tourism_analysis 的输出

```json
{
  "query": "...", "answer": "自然语言结论",
  "intent": "trend_alert", "plan": ["trend", "issue", "decision"],
  "stats": {"used_llm": true, "token_usage": {...}},
  "evidence_reviews": [{"review_id": "C06173", "snippet": "..."}],
  "warnings": ["审核提示..."],
  "trace": [{"node": "supervisor", "ok": true, "ms": 12}]
}
```

`trace` 直接给成员 C 画执行过程，`warnings` 给前端显示黄色提示。

## 三、目录

```
tourmind/
├── schema.py              数据契约（冻结，其他人只读）
├── llm.py                 模型调用统一封装 + token 计数 + JSON 容错解析
├── absa/
│   ├── aspect_detector.py LLM 抽取（主）+ 关键词规则（降级/基线）
│   ├── sentiment.py       分句、方面词表、极性判断（含否定处理）
│   ├── extractor.py       analyze_reviews：批处理 + 缓存 + 错误隔离
│   ├── absa_evaluation.py 四类指标：方面 P/R/F1、情感 acc、证据命中、整体 acc
│   └── __init__.py
├── tools/
│   └── data_access.py     query_reviews / analyze_trends / mine_issues（成员 B 的接口位）
├── agents/
│   ├── state.py           AgentState（Annotated 累加）
│   ├── supervisor.py      意图 + 拆解 + 路由（结构化输出）
│   ├── nodes.py           sentiment / issue / trend / decision / compose
│   ├── review.py          三条审核规则
│   └── graph.py           StateGraph 装配 + run_tourism_analysis
├── eval_smoke.py          预测→指标的端到端冒烟
├── model_compare.py       三模型并列对比（规则 / qwen-plus / deepseek-flash / qwen3.7-plus）
├── exp_common.py          实验二、实验三共用的测试集与自动评测口径
├── exp_single_vs_multi.py 实验二：单模型工具循环 vs 多智能体工作流
├── exp_ablation.py        实验三：节点消融（build_graph(disable=...) 摘节点）
└── run_demo.py            一键自检
```

## 四、给队友的约定

**成员 B（数据）**：只要保证 `data_access.py` 里三个函数签名和返回结构不变，
内部实现随便换（Pandas、SQL、SQLite 都行）。**绝对不要返回 DataFrame** ——
DataFrame 进不了 LangGraph 的 state，checkpoint 会直接崩。需要新增筛选维度就加关键字参数，
不要改已有参数名。

**成员 C（平台）**：调 `run_tourism_analysis(query)` 拿到 dict，字段见上。
`trace` 的每个元素都有 `node` 和 `ms`，直接渲染成执行轨迹；`evidence_reviews` 渲染成证据卡片。

## 五、已知限制（写进报告，不要藏）

1. 当前 `data/` 下的评论是真实酒店点评语料 + 合成昆明元数据，**不是真实昆明景点评论**，
   答辩时要说清"数据管线可替换"，不要暗示数据来源是携程昆明景点。
2. 规则基线（`rule-v2`）的整体情感准确率只有 0.5 左右，这是词表法的正常水平，可作实验一对照组；
   LLM 的数字来自 10 条冒烟集，样本太小，别当成最终结论写进论文。
3. 缓存按 `评论哈希 + prompt 版本 + 引擎` 做键。改词表要升 `RULE_VERSION`，改 prompt 要升
   `PROMPT_VERSION`，否则会命中旧结果。
4. 单次查询只抽样 8 条评论做在线 ABSA（LLM 单条约 8 秒，20 条会让演示卡住）；全量分析走离线批处理
   （`analyze_reviews` 不传 limit）。重复查询命中缓存，第二次几乎不花时间。
5. `排队` 方面在现有语料里几乎没有样本，评估时分母很小，F1 不可信，报告里要注明。
6. 同一条评论的同一个方面只保留一条（`extractor._dedupe`，极性冲突取负面），
   否则模型偶尔输出两条「设施」会让方面分布虚高。