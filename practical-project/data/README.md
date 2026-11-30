# 数据字典与来源

数据是 OpenDPD 项目的 DPA_200MHz，快照提交 `aba888b87199d7ae7802ce931987e3aa3c951410`。上游许可证和引用信息随 `reproduction/OpenDPD` 保留。数据入口：[原始仓库](https://github.com/lab-emi/OpenDPD) · [论文](https://arxiv.org/abs/2401.08318)。

| 原始文件 | 含义 | 对数 |
| --- | --- | ---: |
| train_input.csv / train_output.csv | 训练输入与实测功放输出 | 23,040 |
| val_input.csv / val_output.csv | 仅用于验证选模型及量化输入标定 | 7,680 |
| test_input.csv / test_output.csv | 最终评价的输入与实测无补偿输出 | 7,680 |

每份 CSV 列为 I、Q。同行对应同一采样时刻，各对保持行序。规格文件给出 800 MSa/s、200 MHz 主带、10 个 20 MHz 子载波、2560 点一段。800 MSa/s 是采集数据规格，板端回放的吞吐率另计。

`results/original/signal_*.csv` 包括原始输入 `I_x/Q_x`，补偿输入 `I_u/Q_u`，代理计算的输出 `I_sim_output/Q_sim_output`，以及公开无补偿实测 `I_measured_noDPD/Q_measured_noDPD`。理想参考 (Gx) 由训练集确定峰值增益后计算。原始 CSV 不会被分析脚本改写。所有数据哈希与行数见 `results/new/01_dataset_audit.csv`。

