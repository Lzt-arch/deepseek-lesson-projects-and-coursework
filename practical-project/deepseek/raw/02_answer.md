## 清洗代码

```python
import csv, hashlib, math
import numpy as np

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

def load_pair(inp_path, out_path, n_expected):
    def load(path):
        with open(path, newline="") as f:
            r = csv.reader(f)
            header = next(r)
            if [c.strip().upper() for c in header] != ["I", "Q"]:
                raise ValueError(f"{path}: 列必须为 I,Q，实际 {header}")
            rows = list(r)
        if len(rows) != n_expected:
            raise ValueError(f"{path}: 行数 {len(rows)} != {n_expected}")
        a = np.asarray(rows, dtype=float)
        if a.shape != (n_expected, 2) or not np.isfinite(a).all():
            raise ValueError(f"{path}: 形状或有限值异常")
        return a
    x_in, x_out = load(inp_path), load(out_path)
    return x_in, x_out, sha256(inp_path), sha256(out_path)

def nmse_vs_Gx(x_in, x_out, G):
    # 全序列、I/Q 同时、相对理想参考 Gx
    ref = G * x_in
    err = x_out - ref
    num = np.sum(err[:, 0]**2 + err[:, 1]**2)
    den = np.sum(ref[:, 0]**2 + ref[:, 1]**2)
    return 10.0 * math.log10(num / den)

# 用法：G = 训练集 max|out| / max|in| ≈ 2.520809
# xin, xout, h1, h2 = load_pair("in.csv", "out.csv", 7680)
# print(nmse_vs_Gx(xin, xout, G), h1, h2)
```

异常即抛错并保留原文件；不删点、不对齐、不独立归一化。该全序列 NMSE 与“逐段转换 dB 再平均”不同：后者对每段先取对数再平均，低误差段被压缩、高误差段被放大，且分段边界与段长影响结果；全序列 NMSE 是能量比，对长序列中大幅样本更敏感。

## 结论边界

- 论文实测、当前公开实测（无补偿）、代理预测、板上数字推理须分开标注；MP-ILA 仅拟合一次，五次差异来自评价用 PA 代理，无补偿后真实射频采集。
- 汇总值（同一固定测试集，五种子/代理）：无 DPD −11.07/−31.92/−30.39；MP-ILA −31.58/−50.15/−47.33；GRU −39.13/−44.80/−43.27；DGRU −39.56/−48.99/−45.97（NMSE/左 ACPR/右 ACPR，dB）。DGRU NMSE 样本标准差 4.00 dB。
- 测试集只做最终描述：报告配对方向计数与差值，不声称统计显著，不排序泛化能力。

## 图表

- 三路输出叠图：输入参考 Gx、无 DPD 输出、DGRU 输出，同一时间轴，标注来源与代理/实测属性。
- 幅度分组图：用训练集输出幅度 P50/P90/P99 划分测试样本组，画各组 NMSE 离散点；明确分组后离散点不能当连续序列重算频谱，频谱仍须用原始连续序列计算。
