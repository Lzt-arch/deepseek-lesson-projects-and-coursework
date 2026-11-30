
"""Recompute the course analysis from archived OpenDPD data without GPU or training."""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "reproduction/OpenDPD/datasets/DPA_200MHz"
ORIG = ROOT / "results/original"
OUT = ROOT / "results/new"
FIG = ROOT / "figures/new"
COLORS = ("#2b5273", "#c94e4e", "#008c83", "#c8802d", "#7666a6")
METHODS = ("No_DPD", "MP_ILA", "gru", "dgru")
METRICS = ("NMSE_dB", "ACPR_L_dBc", "ACPR_R_dBc")

def records(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def iq(path):
    rows = records(path)
    if not rows or any(list(row) != ["I", "Q"] or None in row.values() for row in rows):
        raise ValueError(f"Unexpected I/Q schema: {path}")
    return np.array([complex(float(row["I"]), float(row["Q"])) for row in rows])

def nmse(y, target):
    return float(10 * np.log10(np.sum(np.abs(y-target)**2) / np.sum(np.abs(target)**2)))

def score_row(rows, method, protocol, seed):
    matches = [r for r in rows if r["method"] == method and r["protocol"] == protocol and int(r["seed"]) == seed]
    if len(matches) != 1:
        raise ValueError((method, protocol, seed, len(matches)))
    return matches[0]

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": ["Microsoft YaHei", "DejaVu Sans"], "axes.unicode_minus": False,
                         "axes.spines.top": False, "axes.spines.right": False})
    manifest = json.loads((ORIG / "manifest.json").read_text(encoding="utf-8"))
    spec = json.loads((DATA / "spec.json").read_text(encoding="utf-8"))
    audit, pairs = [], {}
    for split, count in (("train", 23040), ("val", 7680), ("test", 7680)):
        for side in ("input", "output"):
            path = DATA / f"{split}_{side}.csv"
            values = iq(path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            row = dict(split=split, side=side, points=len(values),
                       nonfinite=int((~np.isfinite(values)).sum()), exact_zero=int((values==0).sum()),
                       rms_amplitude=float(np.sqrt(np.mean(abs(values)**2))),
                       peak_amplitude=float(max(abs(values))), sha256=digest,
                       archived_hash_match=digest == manifest["data_hashes"][path.name])
            if len(values) != count or row["nonfinite"] or not row["archived_hash_match"]:
                raise ValueError(f"Dataset check failed: {path.name}")
            audit.append(row)
            pairs[split,side] = values
    write_csv(OUT/"01_dataset_audit.csv", audit)
    train_x, train_y = pairs["train","input"], pairs["train","output"]
    x, measured = pairs["test","input"], pairs["test","output"]
    gain = manifest["gain_from_train"]
    gain_check = float(max(abs(train_y))/max(abs(train_x)))
    assert np.isclose(gain, gain_check, atol=1e-6)
    target = gain*x
    cuts = np.quantile(abs(train_x), [0.5, 0.9, 0.99])
    bands = np.searchsorted(cuts, abs(x), side="left")
    method_rows, pair_rows, sensitivity = [], [], []
    runs = records(ORIG/"metrics_all_runs.csv")
    summary = {}
    for method in METHODS:
        for protocol in ("segmented", "continuous"):
            vals = np.array([[float(score_row(runs, method, protocol, seed)[m]) for m in METRICS] for seed in range(5)])
            summary[method, protocol] = vals
            method_rows.append({"method": method,"protocol": protocol,"n":len(vals),
                                **{f"{m}_{stat}":float(v[i]) for stat,v in
                                   (("mean",vals.mean(axis=0)),("sd",vals.std(axis=0,ddof=1)))
                                   for i,m in enumerate(METRICS)}})
        diff = summary[method,"continuous"] - summary[method,"segmented"]
        sensitivity.append(dict(method=method, **{f"{m}_max_abs_delta":float(max(abs(diff[:,i]))) for i,m in enumerate(METRICS)}))
    for i, m in enumerate(METRICS):
        a = summary["dgru","segmented"][:,i]
        for ref in ("No_DPD","MP_ILA","gru"):
            b = summary[ref,"segmented"][:,i]
            delta = a-b
            pair_rows.append(dict(metric=m, baseline=ref, n=5, dgru_better_count=int((delta<0).sum()),
                                  mean_dgru_minus_baseline=float(delta.mean()), min_delta=float(delta.min()),max_delta=float(delta.max())))
    write_csv(OUT/"02_model_summary.csv",method_rows)
    write_csv(OUT/"03_paired_comparisons.csv",pair_rows)
    write_csv(OUT/"04_protocol_sensitivity.csv",sensitivity)
    def waveform(seed):
        rows=records(ORIG/f"signal_dgru_seed{seed}_segmented.csv")
        values={k:np.array([complex(float(r["I_"+k]),float(r["Q_"+k])) for r in rows])
                for k in ("x","sim_output","measured_noDPD")}
        assert np.allclose(values["x"],x,atol=2e-7,rtol=0)
        assert np.allclose(values["measured_noDPD"],measured,atol=2e-7,rtol=0)
        return values["sim_output"]
    pred=[waveform(seed) for seed in range(5)]
    band_rows=[]
    labels=("≤P50","P50–P90","P90–P99",">P99")
    for i,label in enumerate(labels):
        mask=bands==i
        scores=np.array([nmse(p[mask],target[mask]) for p in pred])
        raw=nmse(measured[mask],target[mask])
        band_rows.append(dict(band=label,points=int(mask.sum()),measured_no_dpd_nmse_db=raw,
                              dgru_predicted_nmse_mean_db=float(scores.mean()),dgru_predicted_nmse_sd_db=float(scores.std(ddof=1)),
                              decrease_vs_measured_reference_db=float(raw-scores.mean())))
    write_csv(OUT/"05_amplitude_strata.csv",band_rows)
    result=dict(total_paired_samples=len(x)+len(train_x)+len(pairs["val","input"]),
                data_files=len(audit), data_hashes_match=all(r["archived_hash_match"] for r in audit),
                gain=gain,gain_recomputed=gain_check,fs_hz=spec["input_signal_fs"],bandwidth_hz=spec["bw_main_ch"],
                training_quantile_thresholds=cuts.tolist(), stratum_counts=[r["points"] for r in band_rows],
                seed0_sample40={"measured_complex_error":float(abs(measured[40]-target[40])),
                                "predicted_complex_error":float(abs(pred[0][40]-target[40]))})
    (OUT/"00_verified_facts.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

    fig, (ax,bx) = plt.subplots(1,2,figsize=(10,3.6),layout="constrained",gridspec_kw={"width_ratios":[1.45,1]})
    sl=slice(24,104)
    ax.plot(np.arange(len(x))[sl],measured.real[sl],color=COLORS[1],lw=1.2,label="实测无补偿")
    ax.plot(np.arange(len(x))[sl],pred[0].real[sl],color=COLORS[2],lw=1.7,label="补偿后预测（种子 0）")
    ax.plot(np.arange(len(x))[sl],target.real[sl],"--",color=COLORS[0],lw=1.3,label="理想线性输出")
    ax.set(xlabel="测试样本序号",ylabel="I 分量（数据集尺度）",title="同一测试序列的三路输出")
    ax.legend(fontsize=8,loc="lower left")
    ix=np.arange(4)
    bx.plot(ix,[r["measured_no_dpd_nmse_db"] for r in band_rows],"o-",color=COLORS[1],label="实测无补偿")
    bx.errorbar(ix,[r["dgru_predicted_nmse_mean_db"] for r in band_rows],
                yerr=[r["dgru_predicted_nmse_sd_db"] for r in band_rows],fmt="o-",capsize=4,color=COLORS[2],label="补偿后预测（5种子）")
    bx.set_xticks(ix,[f"{label}\nn={r['points']}" for label,r in zip(labels,band_rows)])
    bx.set(xlabel="按训练集输入幅度分位数划组",ylabel="全组复数 NMSE（dB）",title="按输入幅度检查误差")
    bx.legend(fontsize=8)
    for a in (ax,bx):a.grid(axis="y",alpha=.2)
    fig.savefig(FIG/"01_waveforms_and_strata.png",dpi=180)
    fig.savefig(FIG/"01_waveforms_and_strata.svg")
    plt.close(fig)

    fig, axes = plt.subplots(1,3,figsize=(10,3.5),layout="constrained",sharey=True)
    for i,(a,title) in enumerate(zip(axes,("波形 NMSE / dB","左邻道 ACPR / dBc","右邻道 ACPR / dBc"))):
        for j,m in enumerate(METHODS):
            v=summary[m,"segmented"][:,i]
            a.scatter(v,j+np.linspace(-.12,.12,len(v)),s=20,color=COLORS[j],alpha=.82)
            a.scatter(v.mean(),j,s=80,marker="|",color="black")
        a.set_title(title,fontsize=11)
        a.grid(axis="x",alpha=.2)
        a.set_yticks(range(4),["无 DPD","MP-ILA","GRU","DGRU"])
        a.set_xlabel("更负表示该指标更小")
    axes[0].invert_yaxis()
    fig.savefig(FIG/"02_seed_comparison.png",dpi=180)
    fig.savefig(FIG/"02_seed_comparison.svg")
    plt.close(fig)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()

