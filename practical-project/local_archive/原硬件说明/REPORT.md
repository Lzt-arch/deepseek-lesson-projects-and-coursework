# 基于 OpenDPD 的 DGRU 数字预失真：XC7Z020 离线定点验证报告

## 实验口径

使用 OpenDPD 的 DPA_200MHz 实测功放数据，数据标注采样率 800 MHz，训练/验证/测试长度 23040/7680/7680。选择 seed 0 已训练 DGRU DPD checkpoint 和 seed 0 PA checkpoint。模型为单层 GRU，输入 6 维、隐层 8、输出 I/Q 2 维，共 486 个参数。输入特征依次为 `I, Q, |x|, |x|^3, Q/|x|, I/|x|`；没有另行学习的归一化参数。7680 个测试点连续推理，初始隐状态为零。零输入时最后两个特征设为零。

本报告中的“最终 DPD NMSE/ACPR”均由冻结的 PA 模型评估补偿输出，属于离线代理模型预测。没有接入 DAC/ADC 或功放射频闭环，不能把结果表述为板端实时 800 MSamples/s DPD。

此前软件汇报给出的多 seed DGRU 均值为 NMSE 约 -39.56 ± 4.00 dB，左右 ACPR 约 -48.99 ± 1.10 / -45.97 ± 1.17 dBc；论文所列 DGRU 仿真值为 NMSE -41.85 ± 0.51 dB，左右 ACPR -49.20 ± 0.64 / -46.44 ± 0.67 dBc。此前新增 MP-ILA 软件基线为 NMSE 约 -31.58 dB，左右 ACPR 约 -50.15 / -47.33 dBc。这些是已有软件研究的对照数字，并非本次单 seed 板端重新测得的数据。

## 浮点与定点一致性

| 实现 | 相对 PyTorch DPD 输出 NMSE (dB) | 最终 DPD NMSE (dB) | 左 ACPR (dBc) | 右 ACPR (dBc) |
| --- | ---: | ---: | ---: | ---: |
| PyTorch 浮点 | 基准 | -40.736 | -48.613 | -44.662 |
| 独立 C++ 浮点 | -132.508 | -40.736 | -48.613 | -44.662 |
| HLS Q16 C 仿真 | -41.533 | -37.901 | -47.764 | -44.240 |
| 板端 PL Q16 | -41.533 | -37.901 | -47.764 | -44.240 |
| 板端 PS 浮点（Q3.12 输入/输出） | -67.264 | -40.721 | -48.546 | -44.695 |
| HLS Q12 C 仿真 | -36.596 | -34.913 | -43.544 | -40.948 |
| HLS Q8 C 仿真 | -13.085 | -12.909 | -21.610 | -20.355 |

板端 PL Q16 与 HLS Q16 的 15360 个 I/Q 浮点分量完全相同。Q16 相比浮点有可见损失，Q12 损失更大，Q8 明显失效。本表的 Q12/Q8 是运算和 LUT 都量化的完整 HLS 定点实现，与此前仅量化权重、浮点中间运算的“12 bit 接近浮点”软件实验口径不同。Q8 代理评估中 164 个样本的 DPD 输出恰好为零，PA 代理模型使用零输入保护。

## 板端与实现指标

| 指标 | 实测或报告值 | 定义 |
| --- | ---: | --- |
| 板卡和器件 | 领航者 V3.9，XC7Z020CLG400-2 | JTAG `xc7z020`，COM6 PS UART |
| PL 时钟 | 100 MHz | Vivado PS FCLK0 及 HLS 目标时钟 |
| 实现后时序 | WNS +1.013 ns | 100 MHz 无 setup 违例 |
| Fmax 估计 | 约 111.3 MHz | 由 10 ns - 1.013 ns 粗略换算，非实测超频结果 |
| LUT | 6786 | 整体 PS+DMA+IP 布线后资源 |
| FF | 6966 | 同上 |
| DSP48E1 | 47 | 同上 |
| BRAM Tile | 8.5 | 8 个 RAMB36 + 1 个 RAMB18 |
| 功耗估计 | 1.703 W | Vivado 向量缺省估计，置信度 Medium，非实测功耗 |
| HLS 全帧 latency | 1,336,331 cycles / 13.363 ms | 7680 点综合报告最大值 |
| HLS II | 未实现外层流水化 II=1 | 外层循环不流水化；每点约 174 cycles |
| 纯核心吞吐率 | 约 0.5747 MSamples/s | 7680 ÷ 1,336,331 cycles × 100 MHz |
| PS 浮点运行时间 | 63.217 ms | 裸机 XTime，7680 点，含 Q3.12 打包 |
| PL+DMA 运行时间 | 13.359 ms | 裸机 XTime，7680 点收发、核心完成 |
| 板端端到端吞吐率 | 0.5749 MSamples/s | 7680 ÷ PL+DMA 时间，不含 UART 回传 |
| DMA 有效搬运率 | 单向 2.300 MB/s；收发合计 4.599 MB/s | 每方向 30,720 B ÷ PL+DMA 时间；受核心限制 |
| PS/PL 时间比 | 4.73 倍 | 本次 7680 点离线回放 |
| 定点饱和比例 | 范围审计 0 / 592,360 = 0% | Q16/Q12/Q8 各自审计；PS 输出编码计数 0 |

本 HLS 核心是顺序 GRU，状态反馈阻止跨样本直接并行。实际纯核心吞吐率与板端端到端吞吐率接近，说明当前瓶颈是计算。所谓 DMA 有效搬运率是当前完整路径观察值，不是 DMA 独立峰值。

## 实现结构

```text
PC 保存测试 I/Q → PS DDR → AXI DMA MM2S → PL DGRU AXI4-Stream
                                  ↓ 100 MHz, Q3.12
PC ← COM6 PS UART ← PS DDR ← AXI DMA S2MM ← PL 预失真 I/Q
```

PS 通过 AXI-Lite 设置 `n_samples`、启动 HLS IP；DMA 简单模式一次搬运 7680 个 32 位字，低 16 位 I，高 16 位 Q。PL 返回相同格式并置最后一个 AXI4-Stream 字的 TLAST。PS 端同步运行 C++ 浮点 DGRU 作为板上参考。串口回传的 PL 与 PS 输出分别保存为 `results/board_pl_f32le.bin` 和 `results/board_ps_f32le.bin`。

## 可靠性与范围

- 对本测试向量，独立范围审计中 Q16/Q12/Q8 的预转换最大绝对值分别为 3.054、3.054、3.121，均远离 Q`W`.4 格式的 ±8 边界；审计不是 RTL 内部计数器。
- 本次模型 checkpoint 已从先前训练成果选取；本报告验证了导出、C++、HLS、Vivado 和上板推理链路。用户先前给出的多 seed 软件均值（NMSE 约 -39.56 ± 4.00 dB、左右 ACPR 约 -48.99 ± 1.10/-45.97 ± 1.17 dBc）与本次单 seed、单测试集的数值口径不同，不能直接作为板端实测值。
- 独立上电运行的 FSBL/BOOT.BIN、实时射频输入输出及真实功放闭环仍需外设链路和进一步集成；现有 BIT、XSA、ELF 是可 JTAG 重现的离线实验交付。

详细命令和文件清单见 `HANDOFF.md`；原始数值见 `results/metrics.csv`、`results/board_timing.json`、`results/saturation_audit.json`，频谱与对比图见 `results/pa_surrogate_spectrum.png`、`results/accuracy_latency.png`。
