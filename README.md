# 昆明文旅数据采集、分析与安全存储平台

《大数据分析及安全》与《机器学习 / 深度学习》两门课程的共用项目。选题为昆明市文旅评论的多源采集、清洗去重、情感与主题分析、可视化展示与安全存储；AI 侧在原有数据上从零训练字符级 TextCNN 做情感三分类，并补充对抗鲁棒性、模型文件安全与低置信度兜底三项实验。

## 目录结构

```
main.py                 命令行入口（crawl / import / clean / build / pipeline / serve / demo / status）
config/                 YAML 配置：运行参数、采集源、POI 别名、数据表字段映射
collector/              HTTP 客户端、优先队列调度器、站点解析器、批量导入
processing/             归一化、SimHash/Jaccard 去重、TF-IDF、情感打分、K-Means、PCA、聚合
security/               AES-256-GCM、JWT、审计、TLS、令牌桶、独立安全演示
ml/                     字符级 TextCNN（导出 / 训练 / 评估 / 对抗），独立 PyTorch 环境
models/                 模型 state_dict + SHA-256 + manifest.json
web/                    Flask 站点（6 页面 + 9 个只读 API）与前端静态资源
tests/                  77 项单元与端到端测试
outputs/report/         双课程报告：大数据版（00–06）+ AI 版（ai/）
```

## 快速开始

```powershell
# 0. 安装依赖
pip install -r requirements.txt

# 1. 看采集计划（默认 dry-run，零网络请求）
python main.py crawl

# 2. 小规模实抓（必须显式加 --live 才会发请求）
python main.py crawl --live --limit 20 --source qyer

# 3. 清洗 + 去重 + 聚合
python main.py pipeline

# 4. 启动可视化站点（默认 http://127.0.0.1:8000；要演示加密传输加 --tls 走自签 HTTPS）
python main.py serve

# 5. 启动安全演示（http://127.0.0.1:8100，独立进程、内存数据；同样支持 --tls）
python main.py demo

# 6. 查看当前数据状态
python main.py status
```

## 深度学习扩展（AI 课程）

训练与推理跑在独立的 PyTorch 环境，产物落 JSON，Flask 只读，主环境不安装 torch：

```powershell
D:\develop\agent\pytorch\env\python.exe ml\export_dataset.py
D:\develop\agent\pytorch\env\python.exe ml\train_textcnn.py
D:\develop\agent\pytorch\env\python.exe ml\evaluate.py
D:\develop\agent\pytorch\env\python.exe ml\attack.py
```

跑完后打开 `http://127.0.0.1:8000/ai`。模型为字符级 TextCNN（25.99 万参数），测试集 7,427 条上 accuracy 88.85%、macro-F1 72.83%。

## 设计约定

- **默认不联网。** `HttpClient.fetch()` 在 `allow_network=False` 时直接抛 `NetworkDisabled`，dry-run 只打印计划。
- **失败不造数。** `SourceResult` 在构造时强制校验：状态不是 `ok` 就必须零行，否则抛异常。
- **算法自实现。** SimHash、Jaccard、TF-IDF、情感词典打分、K-Means（k-means++ 初始化 + Lloyd 迭代）、PCA 全部手写在 `processing/`。scikit-learn 只出现在测试里做对拍。
- **聚合前置。** 所有统计在 `build` 阶段算好写 JSON，接口只读不计算，保证点击响应在毫秒级。
- **训练与展示解耦。** AI 产物同样是 JSON，`web/` 不 import torch；模型只存 `state_dict`，加载用 `weights_only=True`。
- **安全与展示分离。** 主系统（8000）只读展示；安全演示（8100）独立进程、独立配置、内存数据，进程退出即清空。

## 数据集接入

如果拿到的是结构化评论表，改 `config/dataset_map.yaml` 里的列映射即可，不用动代码：

```yaml
profiles:
  mydata:
    source: "external"
    required: ["text"]
    columns:
      poi_name: "店铺名"
      rating: "评分"
      text: "评论内容"
      date: "评论时间"
    rating_scale: 5
```

```powershell
python main.py import --path D:/data/reviews.csv --profile mydata
python main.py pipeline
```

## 测试

```powershell
python -m pytest -q
```

77 项全部通过。测试覆盖解析器、去重、情感、TF-IDF、K-Means、加密、鉴权、Cookie 加固、限流、API、端到端流水线，以及 AI 侧的归一化、标签映射、词表、时间切分与混淆矩阵手算。
