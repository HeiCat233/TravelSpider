# 云南文旅数据采集、分析与推荐平台

《大数据分析及安全》期末大作业项目（2–3 人小组）。选题：云南（昆明）文旅评论数据的采集、清洗预处理、加密存储、可视化分析与智能推荐。

系统由两部分组成：

- **数据采集与分析工程**（`D:\develop\homework\spider`）：多源爬虫、清洗去重、手写 TF-IDF / K-Means / PCA / 情感词典、AES-256-GCM 加密存储、TLS / JWT / 限流 / 审计等安全模块。
- **智能体问答与展示平台**（本目录 `tourism-agent`）：基于 LangGraph 多智能体工作流的文旅问答、方面级情感分析（ABSA）、差评挖掘、个性化推荐、行程规划与联网检索，配套 FastAPI + ECharts 前端。

---

## 一、课程要求对照（《大数据分析及安全》期末大作业六条要求）

### 1. 大数据爬虫（算法自己实现）

- `D:\develop\homework\spider\collector\`：HTTP 客户端（`http.py`）、优先队列调度器（`scheduler.py`）、站点解析器（携程 / 大众点评 / 马蜂窝 / 穷游 / 小红书）、批量导入（`importer.py`）。
- 默认 dry-run 不联网；必须显式 `--live` 才发真实请求，避免误抓。`SourceResult` 构造时强制校验「状态不是 ok 就必须零行」，失败不造数。
- 本目录数据构建脚本：`data/build_dataset.py`、`data/build_trip_sample.py`、`data/build_rednote_subset.py`、`scripts/build_xhs_data.py`，将公开语料整理为 `data/kunming_reviews.csv`、`data/objects.csv`、`data/aspects_baseline.csv` 三张表；原始语料在 `data/raw/`。
- 数据来源：Hugging Face 公开酒店点评语料（ChnSentiCorp 及携程酒店点评样本），经清洗、去重、脱敏后入库。**该数据获取方式只写在文档中，不体现在页面与报告演示里。**

### 2. 数据清洗、预处理与数据加密

- **清洗预处理**（`D:\develop\homework\spider\processing\`）：文本归一化（`text.py` / `clean.py`）、SimHash + Jaccard 去重（`dedup.py`）、TF-IDF（`tfidf.py`）、情感词典打分（`sentiment.py`）、K-Means（k-means++ 初始化 + Lloyd 迭代，`kmeans.py`）、PCA、聚合（`aggregate.py`）。以上算法全部手写实现，scikit-learn 仅用于测试对拍。
- **方面级情感分析**（本目录 `absa/`）：LLM 抽取 + 枚举校验 + 规则降级（`rule-v2`），SQLite 缓存键含 prompt / 规则版本，支持批处理与并发。
- **数据加密**（`D:\develop\homework\spider\security\crypto.py`）：AES-256-GCM（AEAD），12 字节随机 nonce，AAD 绑定「字段名 + 行主键」防密文搬运；密钥来自环境变量 `KUNMING_SECRET_KEY`，未配置时回落到演示密钥并在启动日志告警。
- **数据脱敏**：分析表只保留评论编号、对象、时间、星级、文本；评论者昵称等身份信息不入库。

### 3. 数据可视化展示及数据分析

前端采用顶栏双栏目切换：**问答链路** 与 **数据大屏**。

- **问答链路**：左侧对话（示例问题芯片、流式输出），右侧数据总览（评论总量、负面评论数、各对象负面占比，点击对象可直接发起提问）。回答由 Kimi 结合本地评论统计与联网检索结果生成，前端渲染为结构化卡片：结论标题 + 一句话摘要 + 4~6 个维度板块（本地口碑 / 避坑提醒 / 实时信息 / 为你推荐 / 行程建议等）。联网检索在后台静默完成，前端不展示搜索状态、引用角标与来源文章（来源仅保留在后端 `structured.sources` 与运行记录中用于对账审计）；生成失败时自动回退规则模板兜底。
- **数据大屏**（`web/assets/dash.js`，ECharts 本地离线渲染，数据来自 `web/assets/agg/*.json` 预聚合结果，页面零计算）：清洗漏斗、来源构成、品类构成、内容长度分布、月度发布量趋势、客源地 Top 12、情感三分类占比、景点提及 Top 12 情感构成、月度情感构成与负面率、TF-IDF 关键词 Top 30、关键词词云、K-Means 主题簇规模与代表词、TF-IDF 向量 PCA 降维散点、POI 共现网络，共 14 张图。
- **数据分析能力**：方面级情感分析、问题挖掘（负面方面排行 + 原始评论例句）、趋势分析（近 3 月与前期对比、预警）、差评挖掘（按负面占比倒序）、个性化推荐（偏好词 × 方面加权 + 场景词加权）、行程规划（两日游 / 一日游路线串联）、联网检索（Kimi 联网搜索 `/v1/tools/search_pro` 多查询并发，覆盖事实类与实时信息问题；带 24 小时内存缓存，失败时降级 Bing 摘要，不阻塞主回答）。

### 4. 防止数据泄露与安全防御措施

| 维度 | 措施 | 代码位置 |
|---|---|---|
| 加密传输 | 自签证书生成 + HTTPS 启动参数（`--tls`）；本地演示仅绑定 `127.0.0.1` 回环 | `security/tls.py`、`start_8768.py` |
| 后端安全设计 | 只读接口、请求参数校验、令牌桶限流、审计日志、异常信息截断不泄露堆栈；SSE 仅同源调用 | `security/ratelimit.py`、`security/audit.py`、`serving/` |
| 敏感信息存储 | API Key 只放 `.env`（已加入 `.gitignore`，不进仓库、不进前端）；敏感字段 AES-256-GCM 加密；模型文件 SHA-256 校验 | `security/crypto.py`、`.env.example` |
| 防数据泄露 | 评论语料脱敏后入库；用户提问仅本地落盘 `cache/runs/` 用于答辩回放，不记录身份信息；日志与前端响应不含密钥 | `workflow/tracing.py`、`cache/` |
| 提示注入防护 | 系统提示词限定职责，工具/节点走固定白名单，LLM 输出做枚举校验与降级 | `absa/prompts.py`、`workflow/planner.py` |

### 5. 主要参考文献

1. NIST SP 800-38D. *Recommendation for Block Cipher Modes of Operation: Galois/Counter Mode (GCM) and GMAC*. 2007.
2. FastAPI Documentation. https://fastapi.tiangolo.com/
3. LangGraph Documentation. https://langchain-ai.github.io/langgraph/
4. Apache ECharts Documentation. https://echarts.apache.org/
5. MacQueen, J. Some Methods for Classification and Analysis of Multivariate Observations. *Proceedings of the Fifth Berkeley Symposium on Mathematical Statistics and Probability*, 1967: 281–297.
6. Salton, G., Buckley, C. Term-weighting Approaches in Automatic Text Retrieval. *Information Processing & Management*, 1988, 24(5): 513–523.
7. Pontiki, M., et al. SemEval-2014 Task 4: Aspect Based Sentiment Analysis. *SemEval 2014*.
8. Tan, S., Zhang, J. An Empirical Study of Sentiment Analysis for Chinese Documents. *Expert Systems with Applications*, 2008, 34(4): 2622–2629.（ChnSentiCorp 语料来源）
9. Charikar, M. S. Similarity Estimation Techniques from Rounding Algorithms. *STOC 2002*: 380–388.（SimHash）
10. 携程酒店点评公开样本数据集（Hugging Face）.

### 6. 小组分工（2–3 人）

| 角色 | 负责模块 |
|---|---|
| 成员 A | 数据采集工程、清洗与去重、ABSA 方面级情感分析、评测体系 |
| 成员 B | LangGraph 多智能体工作流、问题挖掘与趋势分析、决策与推荐节点 |
| 成员 C | Web 平台（FastAPI + ECharts）、数据大屏、安全模块与测试 |

---

## 二、当前项目结构（2026-12 更新）

```
tourism-agent/
├─ start_8768.py              # 独立启动脚本：uvicorn 绑定 127.0.0.1:8768
├─ requirements.txt / .env.example
├─ .env                       # 本地环境变量（LLM_API_KEY / LLM_MODEL 等，不进仓库）
├─ config/                    # settings.py：所有可调参数的唯一出口
├─ contracts/                 # 事件 / 节点 / 工作流契约（enums / events / node_payloads / review / workflow）
├─ core/                      # llm.py：模型客户端唯一实例 + token 记账
├─ data_layer/                # loaders.py 读三张表；repository.py 的 Repository 接口 + CsvRepository
├─ data/                      # kunming_reviews.csv / objects.csv / aspects_baseline.csv
│  ├─ raw/                    # 原始语料（ChnSentiCorp、携程酒店点评样本）
│  └─ build_dataset.py 等     # 数据构建脚本
├─ absa/                      # 任务一：方面级情感分析
│  ├─ prompts.py / rules.py   # 提示词与规则词表
│  ├─ detector.py             # LLM 抽取 + 枚举校验 + 规则降级
│  ├─ cache.py / service.py   # SQLite 缓存 + 批处理
│  └─ metrics.py              # P/R/F1、情感准确率、证据命中
├─ workflow/                  # 任务二：LangGraph 多智能体
│  ├─ planner.py              # supervisor：意图识别 + 任务拆解 + 规则补位
│  ├─ routing.py              # 按 plan + trace 路由，防回跳死循环
│  ├─ state.py / graph.py / entry.py
│  ├─ tracing.py              # 每次运行落 cache/runs/{run_id}.json 可回放
│  └─ nodes/                  # sentiment / issue / trend / websearch / decision / composer / review / compose
├─ services/                  # kimi_search.py：Kimi 联网搜索；websearch.py：Bing 摘要降级兜底
├─ serving/                   # FastAPI 服务
│  ├─ app.py                  # 应用工厂 + 静态资源挂载
│  ├─ routers/                # chat（POST /api/chat/stream，SSE）/ overview / health
│  ├─ bridge.py               # LangGraph → SSE 主链路
│  ├─ baseline.py             # 单模型工具循环（实验二对照组）
│  └─ sse.py                  # 事件编码 + [DONE]
├─ web/                       # 前端
│  ├─ index.html              # 顶栏双栏目：问答链路 / 数据大屏
│  └─ assets/
│     ├─ app.js / app.css     # 问答交互与样式
│     ├─ dash.js              # 数据大屏图表（ECharts）
│     ├─ vendor/echarts.min.js
│     └─ agg/                 # 7 份预聚合 JSON：overview / sentiment / topics / keywords / poi / district / cooccur
├─ cli/                       # main.py：demo / eval / exp / serve / runs / report / build-data / cache
├─ eval/                      # 零人工评测：探针集、公开标签、误差分析、一致性
├─ experiments/               # 实验二（单模型 vs 多智能体）、实验三（节点消融）、实验五（成本与延迟）
├─ results/                   # 实验 JSON 快照
├─ scripts/                   # 数据构建与页面拆分辅助脚本
├─ tests/                     # 68 项 pytest（契约 / 规则 / 节点 / 路由 / 事件 / 指标 / 联网检索 / 结构化生成）
└─ docs/                      # 架构说明、数据字典、实验报告、评测体系、答辩脚本、接口交接
```

---

## 三、运行方式

```powershell
cd D:\develop\homework\spider\rebuildPlan\tourism-agent

# 启动 Web 平台（8768 端口）
.\.venv\Scripts\python.exe start_8768.py

# 运行测试（68 项）
.\.venv\Scripts\python.exe -m pytest -q
```

- 访问地址：`http://127.0.0.1:8768`
- 模型配置（`.env`）：`LLM_MODEL=kimi-k2.7-code-highspeed`、`LLM_BASE_URL=https://api.moonshot.cn/v1`、`LLM_TEMPERATURE=1`
- 联网搜索（复用 `LLM_API_KEY` 调 Moonshot `/v1/tools/search_pro`）：默认开启，`KIMI_SEARCH=0` 可关闭；`KIMI_SEARCH_CACHE_TTL` 控制缓存秒数（默认 86400）
- 接口：`GET /api/health`（服务与模型状态）、`GET /api/overview`（数据总览）、`POST /api/chat/stream`（SSE 问答流）

---

## 四、页面展示与文档说明（不在 Web 页面展示的特点）

以下特点**只在代码与文档中体现，不在 Web 页面展示**：

1. **模型徽标**：右上角不再显示「真实模型 · kimi-k2.7-code-highspeed」/ 演示模式标识；模型名与在线状态仍由 `GET /api/health` 返回，供运维与文档记录。
2. **证据评论编号**：回答下方不再显示「证据评论 C01597 C01579 …」标签；SSE 的 `tool_result` 事件仍携带 `sample_ids`，用于审计与回溯，答辩时口头说明。
3. **安全演示栏目**：前端不设「安全演示」栏目；加密传输、AES-256-GCM、JWT、限流、审计等实现逻辑写在报告与 `D:\develop\homework\spider\security\` 中。
4. **执行轨迹**：不单独展示节点轨迹栏；耗时与 token 数并入回答下方状态行。

---

## 五、数据说明与边界

- 评论文本真实（公开语料清洗后 6,857 条）；对象归属、时间为规则生成的合成字段，非真实商户舆情。
- 项目结论是「方法可行」的证明，不是「昆明某片区真实舆情」的结论。
- 数据仅用于课程实验，笔记已脱敏。

## 六、已知限制

1. 在线抽样只分析 8 条评论做 ABSA，全量分析需离线跑批。
2. 探针集为构造句，指标偏乐观。
3. 一轮一图，暂无多轮追问与并行扇出。
4. 联网搜索优先走 Kimi `search_pro`（按查询词返回结构化结果）；降级链路的 Bing 摘要依赖外部搜索页面结构，站点改版时需调整解析规则。
5. 回答质量依赖联网结果相关性，检索无命中时对应维度会缺少引用；所有统计数字仍只来自本地评论语料。
