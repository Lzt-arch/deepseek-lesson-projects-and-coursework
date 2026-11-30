# OpenDPD DGRU XC7Z020 交接说明

工程绝对路径：`F:\projects\ZYNQ\FPGA\OpenDPD_DGRU_Z020`

## 已验证状态

- 开发板：正点原子领航者 V3.9 底板、XC7Z020CLG400-2；JTAG 已识别 `xc7z020`，PS UART 跳帽为 3&1、4&2，CH340 串口为 COM6，波特率 115200。**不需要将串口跳帽切换到 PL。**
- 软件输入：作者提供的 200 MHz 实测 PA 数据，800 MHz 离线采样，训练/验证/测试分别 23040/7680/7680 点。使用保存的 seed 0 DGRU DPD 与 PA checkpoint；本工程不重新声称进行了物理射频闭环测量。
- 已生成并在开发板通过 JTAG 下载 `output/dgru_z020.bit` 和 `output/dpd_replay.elf`。PS 向 AXI DMA 提交 7680 个 I/Q 点，PL DGRU 推理后 DMA 写回 DDR；COM6 完整回收 7680 点。板端 PL 输出与 HLS 16 位 C 仿真逐点完全一致。
- 16 位 HLS C 仿真、综合、C/RTL 协同仿真通过；12 位与 8 位做了 C 仿真对比。Vivado 布线后 100 MHz 时序通过。Vitis 2020.2 平台 BSP 从修补后的 XSA 在全新工作区重建通过，ARM ELF 由相同 Vitis ARM 工具链和 BSP 编译。

## 主要文件

| 路径 | 内容 |
| --- | --- |
| `REPORT.md` | 实验设置、指标、局限与结论 |
| `model/export.py`, `model/manifest.json` | checkpoint、权重、偏置、测试向量导出与来源哈希 |
| `model/float_infer.cpp` | 独立 C++ 浮点推理实现 |
| `model/evaluate.py`, `model/saturation_audit.py` | PA 代理模型评估与定点范围审计 |
| `hls/dgru_axis.cpp`, `hls/dgru_axis.h` | AXI4-Stream DGRU HLS IP，Q16/Q12/Q8 参数化 |
| `hls/run_hls.tcl`, `hls/run_csim.tcl`, `hls/package_ip.ps1` | HLS 构建、仿真和 2020.2 IP 打包 |
| `vivado/build.tcl`, `vivado/board_dma_reference.tcl` | 从开发板参考 PS 配置重建 Vivado 工程 |
| `ps/main.cpp`, `ps/build_ps.ps1`, `ps/run_board.tcl`, `ps/capture_board.py` | PS 裸机程序、编译、JTAG 运行和串口采集 |
| `output/dgru_z020.bit`, `output/dgru_z020.xsa`, `output/dpd_replay.elf` | 可直接使用的硬件与软件产物 |
| `output/{utilization,timing,power}.rpt` | 布线后资源、时序、功耗报告 |
| `results/metrics.csv`, `results/board_timing.json` | 实验数值 |
| `results/pa_surrogate_spectrum.png`, `results/accuracy_latency.png` | 频谱与性能图 |
| `results/board_pl_f32le.bin`, `results/board_ps_f32le.bin` | 板端返回的 7680 点 I/Q，交错 little-endian float32 |
| `results/board_uart.log` | 完整板端串口记录 |

## 重建与运行

以下命令在工程根目录的 PowerShell 中执行。工具路径已按本机 `G:\vivado` 设置；Python 使用 `D:\Python\python.exe`。重建 HLS、Vivado 需要数分钟。

```powershell
D:\Python\python.exe model\export.py
& 'G:\vivado\Vitis_HLS\2020.2\bin\vitis_hls.bat' -f hls\run_hls.tcl
& hls\package_ip.ps1
& 'G:\vivado\Vivado\2020.2\bin\vivado.bat' -mode batch -source vivado\build.tcl
& ps\build_ps.ps1
```

`ps/build_ps.ps1` 会修补 XSA 中 HLS 2020.2 自带驱动 Makefile 的 Windows CMD 兼容问题，并在缺少 BSP 时通过 `ps/build_platform.tcl` 建立 Vitis 平台。HLS 2020.2 在 2026 年将日期编码成超出 32 位的 IP revision；`hls/package_ip.ps1` 在打包时固定 revision 为 1。两项兼容修补均已实际验证。

12 位与 8 位 C 仿真：

```powershell
$env:DPD_W='12'; & 'G:\vivado\Vitis_HLS\2020.2\bin\vitis_hls.bat' -f hls\run_csim.tcl
$env:DPD_W='8';  & 'G:\vivado\Vitis_HLS\2020.2\bin\vitis_hls.bat' -f hls\run_csim.tcl
Remove-Item Env:DPD_W
```

板端运行时先启动 `D:\Python\python.exe -u ps\capture_board.py --port COM6`，再在另一个 PowerShell 中执行 `& 'G:\vivado\Vitis\2020.2\bin\xsct.bat' ps\run_board.tcl`。采集脚本会生成板端结果和时间记录；然后运行 `D:\Python\python.exe model\evaluate.py` 与 `D:\Python\python.exe model\plot_summary.py` 更新报告数据和图。

## 数据解释与限制

- 800 MHz 是离线数据的采样率，**不是**本板实时流吞吐率。板端 Q16 的 7680 点处理耗时 13.359 ms，端到端 DMA+PL 吞吐率约 0.575 MSamples/s。
- `results/metrics.csv` 的最终 DPD NMSE 和 ACPR 均是将板端输出送入已冻结 PA 神经网络后的**模型预测**，不是实际功放或射频闭环测量。
- 原 OpenDPD 网络在零 I/Q 点产生 0/0；本工程对相位特征定义零输入为 0。Q8 输出存在 164 个全零点，PA 代理评估也用同一零安全扩展。
- `results/saturation_audit.json` 是量化范围独立审计，不是 RTL 内部饱和计数器。审计的每种 Q 格式 592360 次缩窄检查均为 0 次越界，最大预转换绝对值低于 3.13，距 ±8 表示边界有明显裕量。PS 输出编码的饱和计数为 0。
- PS/PL 计时不包含串口传回 PC 的时间。DMA 吞吐率按同一实际计算区间内收发总字节数计算，表示当前 DGRU 路径的有效搬运率，不是孤立 DMA 峰值。
- PS 应用在开发板运行的是 JTAG 下载的裸机 ELF；未制作 SD 卡独立上电启动镜像。

## 原 LED 工程核查

`F:\projects\ZYNQ\FPGA\led\Project\led.runs\impl_1\led.bit` 已存在（2026-09-25 11:57），`impl_1/runme.log` 显示 `Bitgen Completed Successfully`。该工程先前的“没有 bit”并非当前综合失败，实际输出位于 `Project\led.runs\impl_1`。
