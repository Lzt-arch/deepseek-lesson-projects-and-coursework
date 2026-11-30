**清洗方案**：先统一各方法五条记录的文件命名与列名（I/Q、幅度/相位、EVM、ACLR、NMSE 等），剔除空值、重复行和长度不一致的序列；对 I/Q 做去直流、幅度归一化和时延对齐（用互相关找最佳滞后），避免比较时因增益/时延差异失真。区分数据来源：真实采集与 PA 模型计算的结果分开建表，加 `source` 字段，统计时分层报告，不混算均值。对异常值用 3σ 或 IQR 标记而非直接删除，保留可追溯性。

**统计方案**：对每种方法在 train/val/test 上分别计算 NMSE、EVM、ACLR（邻道泄漏比）、增益平坦度等指标，报告均值±标准差及五条记录的离散度；用配对检验（如 Wilcoxon）比较 DGRU 与 GRU、MP-ILA 的差异显著性，并给出置信区间。重点看 test 集泛化，而非 train 拟合。

**可视化**：①时域波形叠加（输入、无DPD、各方法输出）看线性化效果；②频谱对比图突出 ACLR 与带外抑制；③AM-AM/AM-PM 曲线看非线性校正；④箱线图/误差棒展示五条记录的指标分布；⑤按 `source` 分色的散点或小多图，避免真实与仿真混淆。

**选优原则**：以 test 集为主，综合 NMSE、EVM、ACLR 三项（可加权或帕累托前沿），兼顾五条记录的稳定性与计算复杂度；若 DGRU 在真实采集上显著优于 GRU 且离散度小，则判为最佳；若差异不显著，选结构更简单、鲁棒性更好的方法。结论需注明数据来源分层结果。

**Python 清洗示例**：

```python
import pandas as pd, numpy as np
from scipy.signal import correlate

def clean(path):
    df = pd.read_csv(path).dropna().drop_duplicates()
    i, q = df['I'].values, df['Q'].values
    i, q = i - i.mean(), q - q.mean()          # 去直流
    m = np.sqrt(i**2 + q**2).max()
    return i/m, q/m                             # 幅度归一化

def align(x, ref):
    lag = np.argmax(correlate(x, ref, mode='full')) - (len(ref)-1)
    return np.roll(x, -lag)

xi, xq = clean('test_in.csv')
yi, yq = clean('test_out_dgru.csv')
yi = align(yi, xi)                              # 时延对齐
nmse = 10*np.log10(np.sum((yi-xi)**2)/np.sum(xi**2))
print('NMSE(dB):', nmse)
```

按此流程即可在保证可比性的前提下，客观选出效果最好的 DPD 方法。
