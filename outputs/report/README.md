# 交付文档索引

本项目同一套代码同时服务两门课程，报告按课程要求分别整理。

## 一、大数据课程版

面向《大数据分析及安全》期末大作业，主线是「采集 → 清洗 → 分析 → 可视化 → 系统安全」。

| 文件 | 用途 |
| --- | --- |
| `00-报告正文.md` | 课程报告正文，七章 + 附录（含 5.8 节深度学习扩展） |
| `01-汇报思路与讲稿.md` | 10 分钟答辩逐字稿与演示动线 |
| `02-PPT大纲.md` | 14 页 PPT 结构 |
| `03-组员项目理解.md` | 必背数字与项目理解 |
| `04-答辩问答手册.md` | 37 问，含高危问题 |
| `05-算法原理速查.md` | 公式与算法要点 |
| `06-项目结构与开发过程.md` | 目录树、七+一个开发阶段、测试体系 |
| `_final_numbers.json` | 全部关键数字的唯一来源 |

## 二、人工智能课程版

面向《机器学习 / 深度学习》，主线是「任务定义 → 模型 → 训练 → 评估 → AI 安全」。

| 文件 | 用途 |
| --- | --- |
| `ai/00-AI课程报告.md` | 独立报告，8 章 + 3 附录，约 2.6 万字 |
| `ai/01-AI汇报方案.md` | 答辩方案：选题意义 / 技术方案 / 如何制作 / 14 页 PPT / 演示脚本 / 12 问 |
| `ai/02-AI汇报稿-教师版.md` | 面向教师直接阅读的书面汇报稿：选题意义 / 技术方案 / 制作过程 / 实验结果 / 局限与改进 / 结论 |

## 三、两版的分工

| 维度 | 大数据版 | AI 版 |
| --- | --- | --- |
| 关注对象 | 数据链路与系统 | 模型与安全 |
| 核心方法 | SimHash / TF-IDF / 词典情感 / K-Means | 字符级 TextCNN |
| 评价指标 | 去重率、保留率、分布、lift | accuracy / macro-F1 / 每类召回 |
| 安全范围 | 传输、鉴权、加密、审计 | 对抗鲁棒性、模型文件、兜底 |
| 页面 | 总览 / 大屏 / POI / 评论 / AI / 安全 | 重点看 `/ai` |

两版共用同一批数据与同一套代码，数字全部来自 `data/processed/` 与 `models/manifest.json`，不存在两份互相矛盾的统计口径。

## 四、复现顺序

```powershell
# 主链路（大数据）
D:\develop\pycharm\py\python.exe main.py pipeline
D:\develop\pycharm\py\python.exe main.py serve

# 深度学习（AI，必须用 PyTorch 环境）
D:\develop\agent\pytorch\env\python.exe ml\export_dataset.py
D:\develop\agent\pytorch\env\python.exe ml\train_textcnn.py
D:\develop\agent\pytorch\env\python.exe ml\evaluate.py
D:\develop\agent\pytorch\env\python.exe ml\attack.py

# 测试
D:\develop\pycharm\py\python.exe -m pytest -q
```

页面：`http://127.0.0.1:8000/`（总览）、`/ai`（AI 模型）、`/security`（安全演示入口）。
