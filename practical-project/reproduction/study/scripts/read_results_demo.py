from pathlib import Path
import pandas as pd
root=Path(__file__).resolve().parents[1]
d=pd.read_csv(root/'results/metrics_all_runs.csv')
print(d[(d.method=='dgru')&(d.protocol=='segmented')].to_string(index=False))
print(pd.read_csv(root/'results/signal_dgru_seed0_segmented.csv').head().to_string(index=False))
