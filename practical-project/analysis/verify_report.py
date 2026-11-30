"""Independent numerical review of the report, using the Python standard library."""
import argparse
import bisect
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "reproduction/OpenDPD/datasets/DPA_200MHz"
ORIGINAL = ROOT / "results/original"
RESULTS = ROOT / "results/new"
METRICS = ("NMSE_dB", "ACPR_L_dBc", "ACPR_R_dBc")

def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))

def iq(row, i="I", q="Q"):
    return complex(float(row[i]), float(row[q]))

def energy_error(values, reference):
    error = math.fsum(abs(v - r) ** 2 for v, r in zip(values, reference, strict=True))
    energy = math.fsum(abs(r) ** 2 for r in reference)
    return 10 * math.log10(error / energy)

def agree(actual, expected):
    if not math.isclose(actual, float(expected), rel_tol=0, abs_tol=1e-9):
        raise ValueError(f"Disagreement: {actual} vs {expected}")

def check_data():
    manifest = json.loads((ORIGINAL / "manifest.json").read_text(encoding="utf-8"))
    expected_counts = {"train": 23040, "val": 7680, "test": 7680}
    data = {}
    for split, count in expected_counts.items():
        for side in ("input", "output"):
            file = RAW / f"{split}_{side}.csv"
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            if digest != manifest["data_hashes"][file.name]:
                raise ValueError(f"SHA-256 differs: {file.name}")
            rows = read_rows(file)
            if len(rows) != count or any(set(row) != {"I", "Q"} for row in rows):
                raise ValueError(f"CSV schema or length differs: {file.name}")
            values = [iq(row) for row in rows]
            if any(not (math.isfinite(z.real) and math.isfinite(z.imag)) for z in values):
                raise ValueError(f"Non-finite I/Q data: {file.name}")
            data[split, side] = values
    return data, list(expected_counts.values())

def check_scores():
    source = read_rows(ORIGINAL / "metrics_all_runs.csv")
    scores = {(r["method"], r["protocol"], int(r["seed"])): r for r in source}
    if len(scores) != len(source):
        raise ValueError("Duplicate method, protocol and seed")
    for row in read_rows(RESULTS / "02_model_summary.csv"):
        for metric in METRICS:
            vals = [float(scores[row["method"], row["protocol"], seed][metric]) for seed in range(5)]
            agree(statistics.mean(vals), row[metric + "_mean"])
            agree(statistics.stdev(vals), row[metric + "_sd"])
    differences = {}
    for row in read_rows(RESULTS / "03_paired_comparisons.csv"):
        metric, baseline = row["metric"], row["baseline"]
        delta = [float(scores["dgru", "segmented", i][metric]) -
                 float(scores[baseline, "segmented", i][metric]) for i in range(5)]
        better = sum(d < 0 for d in delta)
        agree(better, row["dgru_better_count"])
        agree(statistics.mean(delta), row["mean_dgru_minus_baseline"])
        agree(min(delta), row["min_delta"])
        agree(max(delta), row["max_delta"])
        differences.setdefault(baseline, {})[metric] = {
            "dgru_better_count": better, "mean_dgru_minus_baseline_db": round(statistics.mean(delta), 6)
        }
    return differences

def check_waveforms(data):
    train_magnitude = sorted(map(abs, data["train", "input"]))
    cuts = [statistics.quantiles(train_magnitude, n=100, method="inclusive")[k-1] for k in (50, 90, 99)]
    gain = max(map(abs, data["train", "output"])) / train_magnitude[-1]
    facts = json.loads((RESULTS / "00_verified_facts.json").read_text(encoding="utf-8"))
    agree(gain, facts["gain"])
    for actual, saved in zip(cuts, facts["training_quantile_thresholds"], strict=True):
        agree(actual, saved)
    x, raw = data["test", "input"], data["test", "output"]
    ref = [gain * z for z in x]
    predictions = []
    for seed in range(5):
        rows = read_rows(ORIGINAL / f"signal_dgru_seed{seed}_segmented.csv")
        for col, values in (("x", x), ("measured_noDPD", raw)):
            for row, value in zip(rows, values, strict=True):
                if abs(iq(row, "I_" + col, "Q_" + col) - value) > 3e-7:
                    raise ValueError(f"Archived waveform is misaligned: seed {seed}, {col}")
        predictions.append([iq(row, "I_sim_output", "Q_sim_output") for row in rows])
    groups = [[] for _ in range(4)]
    for i, z in enumerate(x):
        groups[bisect.bisect_left(cuts, abs(z))].append(i)
    for indices, row in zip(groups, read_rows(RESULTS / "05_amplitude_strata.csv"), strict=True):
        ref_group = [ref[i] for i in indices]
        scores = [energy_error([p[i] for i in indices], ref_group) for p in predictions]
        agree(len(indices), row["points"])
        agree(energy_error([raw[i] for i in indices], ref_group), row["measured_no_dpd_nmse_db"])
        agree(statistics.mean(scores), row["dgru_predicted_nmse_mean_db"])
        agree(statistics.stdev(scores), row["dgru_predicted_nmse_sd_db"])
    errors = [abs(raw[40] - ref[40]), abs(predictions[0][40] - ref[40])]
    agree(errors[0], facts["seed0_sample40"]["measured_complex_error"])
    agree(errors[1], facts["seed0_sample40"]["predicted_complex_error"])
    return {"train_gain": gain, "train_input_quantiles": cuts, "test_bin_sizes": list(map(len, groups)),
            "index_40_complex_errors": errors}

def check_board(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("RESULTS_BEGIN,"))
    end = lines.index("RESULTS_END", start)
    _, reported_count, word_bits, fractional_bits = lines[start].split(",")
    count = end - start - 1
    if count != int(reported_count) or any(not re.fullmatch(r"[0-9A-F]{1,8},[0-9A-F]{1,8}", line)
                                           for line in lines[start + 1:end]):
        raise ValueError("Unexpected UART output count or encoding")
    _, ps_hi, ps_lo, pl_hi, pl_lo, counter_hz, dma_status = next(
        line for line in lines if line.startswith("TIMING,")).split(",")
    ps_ticks = (int(ps_hi, 16) << 32) + int(ps_lo, 16)
    pl_ticks = (int(pl_hi, 16) << 32) + int(pl_lo, 16)
    ps_ms, pl_ms = [1000 * ticks / int(counter_hz) for ticks in (ps_ticks, pl_ticks)]
    agree(round(ps_ms, 3), 63.217)
    agree(round(pl_ms, 3), 13.359)
    return {"uart_rows": count, "word_bits_per_component": int(word_bits),
            "fractional_bits": int(fractional_bits), "dma_status": int(dma_status),
            "ps_ms": ps_ms, "pl_dma_ms": pl_ms, "ps_over_pl": ps_ms / pl_ms,
            "pl_dma_msamples_per_second": count / pl_ms / 1000}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-log", type=Path, help="Optional UART evidence in the local course package")
    args = parser.parse_args()
    data, counts = check_data()
    result = {"status": "pass", "paired_split_counts": counts, "data_files_checked": len(data),
              "paired_differences": check_scores(), "waveform_checks": check_waveforms(data)}
    if args.board_log is not None:
        result["board_uart"] = check_board(args.board_log)
    print(json.dumps(result, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()

