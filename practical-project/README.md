# 宽带功放数字预失真数据分析

《AI：从零精通 DeepSeek》实践项目 · 选题 2：DeepSeek 辅助数据分析与可视化报告

以 OpenDPD 的 DPA_200MHz 数据为例，分析数字预失真（DPD）对输出波形和邻道泄漏的影响。先用两轮 DeepSeek 对话梳理分析思路和清洗规则，再用 Python 核验原始数据，复算五个随机种子的结果，并按输入幅度分组检查误差。方法对比纳入传统 MP-ILA、GRU 和 DGRU，另外整理了 Zynq 上的定点推理结果。

## 从这里开始

| 内容 | 位置 |
| --- | --- |
| 分析报告与项目说明 | [在线阅读](docs/report.md)。课程压缩包内附 Word 和 PDF |
| 提示词、原始回答与校验 | [DeepSeek 迭代记录](deepseek/迭代与校验记录.md)，[初稿与定稿的修订对照](docs/撰写与校验记录.md) |
| 新增图表与结果 | [图表](figures/new/)，[结果表](results/new/)，[图表与证据索引](docs/图表与证据索引.md) |
| 原始数据与字段 | [数据字典](data/README.md)，[六份 I/Q CSV 与规格](reproduction/OpenDPD/datasets/DPA_200MHz/) |
| 离线演示 | 下载 [HTML](demo/OpenDPD_实验结果离线演示.html)，用浏览器打开，选择「理解流程」→「5 测试评价」 |
| 既有实验与课件 | [历史实验复跑](reproduction/README.md)，本地 ZIP 中另有 PPT、硬件证据与历史资料 |

## 复现数据分析

在本目录安装 Python 3.12 与分析依赖。此流程只需 CPU，无需 DeepSeek 密钥、CUDA 或 Zynq。

```powershell
python -m pip install -r requirements.txt
python analysis/analyze.py
python analysis/verify_report.py
```

脚本先核对六份原始 I/Q CSV 的行数、有限值和 SHA-256，再读取 `results/original/` 的五种子记录与逐点输出。新表格写入 `results/new/`，新图写入 `figures/new/`。复核脚本独立重算数据哈希、分层结果、配对差值和逐点误差。DeepSeek 调用和 GPU 训练分别见迭代记录与复跑说明。

## 结果

DGRU 相比同一 PA 代理中的无补偿基线，五种子平均 NMSE 降低 28.50 dB，左右 ACPR 分别降低 17.07 和 15.58 dB。DGRU 的 NMSE 在 5/5 个配对中低于传统 MP-ILA，左右 ACPR 各只在 1/5 个配对中低于 MP-ILA。四个幅度组的结果由逐点复数 I/Q 重算。补偿后波形由冻结 PA 代理预测，真实射频数据来自原公开无补偿采集。Zynq 部分是固定测试向量的板端数字验证。

数据、方法和接口资料见 [OpenDPD 仓库](https://github.com/lab-emi/OpenDPD)、[OpenDPD 论文](https://arxiv.org/abs/2401.08318) 和 [DeepSeek 接口文档](https://api-docs.deepseek.com/api/create-chat-completion/)。

