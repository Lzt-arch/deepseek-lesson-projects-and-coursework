# OpenDPD 原实验与复跑

`OpenDPD/` 为固定提交的训练所需源码与数据子集，保留 Apache-2.0 许可证。项目根目录的 CPU 分析不依赖 PyTorch。历史输出、参数和训练日志分别在 `../results/original/` 与 `study/experiment/`。

CUDA 训练建议 Python 3.12、PyTorch 2.5.1 + CUDA 12.1（原实验环境）、兼容 NVIDIA 驱动。其余 CLI 依赖包括 NumPy、SciPy、pandas、Matplotlib、Pillow、tqdm、Rich、pydantic。上游项目同时包含 Studio 开发配置，此处用原实验的 CLI 兼容依赖安装方式。

```powershell
python -m pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cu121
python -m pip install numpy==2.2.6 scipy pandas matplotlib pillow tqdm rich "pydantic>=2.5,<3"
python OpenDPD/main.py --help
python study/scripts/run_study.py --seed 90 --epochs 1 --stage train_pa --work runs/smoke90
python study/scripts/run_study.py --seed 90 --epochs 1 --stage train_dpd --work runs/smoke90
python study/scripts/run_study.py --seed 90 --epochs 1 --stage run_dpd --work runs/smoke90
python study/scripts/evaluate_learning.py runs/smoke90 90
```

以上命令在本目录运行。1 轮只检查流水线。正式训练可使用 `python study/scripts/run_study.py --epochs 100 --work runs/formal`，默认执行五种子及两种 DPD 网络。历史完整评估脚本 `study/scripts/analyze_study.py` 默认读取已保存的 `study/experiment`，输出写进 `study/results`、`study/figures`，课程包的 `../results/original` 不会被覆盖。复跑正式训练时请用新的目录，旧版脚本依据 `execution` 中的成功记录跳过已完成阶段。

Zynq 只作既有证据。板端实现、串口记录、硬件指标、照片和恢复说明在课程 ZIP 的 `evidence`、`local_archive`，硬件工程完整构建目录未找到。软件数据分析与训练复跑均不需要开发板。

