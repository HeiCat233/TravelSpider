# 多智能体协作工作台（本地 Web 版）

> **已迁移（P1 重构）**：服务端在 `serving/`，前端在 `web/`。
> 本目录现在只剩兼容入口：`server.py` 是启动器，`agent_bridge.py` / `agent_core.py` 是 3 行转发，
> `static/index.html` 是拆分前的单文件（保留备查，服务已不再使用）。
> 新代码请改 `serving/` 与 `web/`，对应说明见 `docs/01_架构说明.md`。

命令行版本看不出"智能体在工作"，这个版本把每一步都摆在界面上：规划 → 节点执行 → 结果 → 生成回答。

## 启动

```powershell
conda activate kunming-tourism
cd "D:\人工智能及安全大作业\kunming-tourism"
python -m cli.main serve
```

浏览器访问 `http://127.0.0.1:8000`（`python webapp/server.py` 仍可用，内部调 `serving.app`）。

**注意：直接双击 `static/index.html` 是打不开的**，页面要通过后端服务访问，否则拿不到数据和流式事件。

## 两条链路，一个开关（实验二用得上）

```powershell
# 默认：走 tourmind 的 LangGraph 多智能体（本文方案）
python server.py

# 对照：走单模型 + 工具调用循环（基线）
$env:WEB_MODE='baseline'; python server.py
```

同一个问题在两种模式下各问一遍，对比答案质量和调用次数，就是实验二「单模型 vs 多智能体」的数据。

| 模式 | 实现 | 特点 |
|---|---|---|
| `graph`（默认） | `agent_bridge.py` → `tourmind.agents.graph` | 节点固定，可复现，能逐步展示；带审核节点 |
| `baseline` | `agent_core.py` | 模型自由决定调几次工具，灵活但不可复现 |

## 接入真实模型

配置在项目根目录 `.env`（不在 `webapp/` 下），当前指向百炼 `qwen-plus`。
判断依据看右上角徽标：

- 灰点「Mock 演示模式」= 没读到 key
- 绿点「真实模型 · qwen-plus」= 已接通

## 文件职责

| 文件 | 职责 | 对应分工 |
|---|---|---|
| `agent_bridge.py` | 把 LangGraph 的节点执行翻译成 SSE 事件 | 本人（任务二） |
| `agent_core.py` | 单模型工具循环，兼作实验二对照组 | 本人（任务二） |
| `server.py` | FastAPI 接口 + SSE 推送 + 模式切换 | 成员 C 的后端 |
| `static/index.html` | 单文件前端：对话区、执行轨迹、数据总览 | 成员 C 的前端 |

## 给成员 C 的交接说明

前端只认 SSE 事件，不含业务逻辑。事件类型共 8 种：

```
start        {mode, model}      切换右上角徽标
plan         {round, text}      任务规划
thinking     {round, node}      节点开始执行
tool_call    {round, tool, args}
tool_result  {round, tool, args, result}
answer       {round, content}
error        {message}
done         {stats: {llm_calls, tool_calls, tokens, elapsed, intent, plan}}
```

`graph` 模式下 `tool` 字段是节点名（supervisor / sentiment / issue / trend / decision / review / compose），
前端把它当"第几步做了什么"展示即可。要加图表，在对应节点的 `tool_result` 里多塞字段，前端不用改协议。

## 已知未做

- 数据：评论正文是真实的（携程酒店点评公开语料 6,857 条），但**对象归属、时间、星级是规则生成的**，详见 `../data/data_dictionary.md`
- 语料是酒店点评，抽不到"景色""排队"这类景点特有方面
- 没有多对象对比、报告导出、登录和权限