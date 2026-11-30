"""Explicit OpenDPD 2024-style stages. Smoke results are not paper results."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
REPO = ROOT / 'OpenDPD'
EXPECTED_COMMIT = 'aba888b87199d7ae7802ce931987e3aa3c951410'
GIT = Path('C:/Users/A/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/git/cmd/git.exe')

def common(seed, epochs):
    return ['--dataset_name', 'DPA_200MHz', '--accelerator', 'cuda', '--devices', '0',
            '--PA_backbone', 'dgru', '--PA_hidden_size', '8', '--PA_num_layers', '1',
            '--DPD_backbone', 'dgru', '--DPD_hidden_size', '8', '--DPD_num_layers', '1',
            '--frame_length', '50', '--frame_stride', '1', '--batch_size', '64',
            '--batch_size_eval', '256', '--n_epochs', str(epochs), '--seed', str(seed),
            '--lr', '0.001', '--lr_end', '0.000001', '--opt_type', 'adamw',
            '--lr_schedule', '1', '--patience', '10', '--decay_factor', '0.5',
            '--loss_type', 'l2', '--eval_test', '0', '--metric_profile', 'legacy-opendpd-v1']

def check():
    import torch
    import numpy as np
    import pandas as pd
    data = REPO / 'datasets' / 'DPA_200MHz'
    info = {'python': sys.version, 'executable': sys.executable,
            'torch': torch.__version__, 'cuda_runtime': torch.version.cuda,
            'cuda_available': torch.cuda.is_available(),
            'gpu': torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            'git_commit': subprocess.check_output([str(GIT) if GIT.exists() else 'git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
            'dataset': {}}
    for split in ('train','val','test'):
        arrays=[]
        for kind in ('input','output'):
            p=data / f'{split}_{kind}.csv'
            df=pd.read_csv(p)
            assert list(df.columns)==['I','Q'], (p, df.columns)
            assert np.isfinite(df.to_numpy()).all(), p
            arrays.append(df)
            info['dataset'][p.name]={'rows':len(df),'columns':list(df.columns),
                'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
                'first_two_rows':df.head(2).to_dict('records')}
        assert len(arrays[0])==len(arrays[1])
    (ROOT/'environment_and_data.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in info.items() if k!='dataset'},ensure_ascii=False,indent=2))
    print('Rows:',{k:v['rows'] for k,v in info['dataset'].items()})
    if info['git_commit']!=EXPECTED_COMMIT:
        raise RuntimeError('Repository version changed; recheck instructions before training.')
    if not info['cuda_available']:
        raise RuntimeError('CUDA is unavailable in this interpreter.')

def stage(step, seed, epochs, smoke=False):
    tag='smoke' if smoke else 'formal'
    logs=ROOT/'run_logs'/tag
    logs.mkdir(parents=True,exist_ok=True)
    cmd=[sys.executable,str(REPO/'main.py'),'--step',step]+common(seed,epochs)
    stamp=time.strftime('%Y%m%d_%H%M%S')
    path=logs/f'{stamp}_{step}_seed{seed}.log'
    env=os.environ.copy()
    env.update(PYTHONIOENCODING='utf-8', PYTHONUTF8='1', MPLBACKEND='Agg', FORCE_COLOR='0')
    print(f'Running {step}; seed={seed}; epochs={epochs}; log={path}',flush=True)
    start=time.time()
    with path.open('w',encoding='utf-8') as stream:
        proc=subprocess.run(cmd,cwd=REPO,env=env,stdout=stream,stderr=subprocess.STDOUT)
    record={'stage':step,'seed':seed,'epochs':epochs,'smoke_only':smoke,
            'command':cmd,'seconds':round(time.time()-start,2),'exit_code':proc.returncode,'log':str(path)}
    path.with_suffix('.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(record,ensure_ascii=False,indent=2),flush=True)
    if proc.returncode:
        print('\n'.join(path.read_text(encoding='utf-8',errors='replace').splitlines()[-35:]))
        raise SystemExit(proc.returncode)

def evaluate(seed, smoke=False):
    # This is a separate evaluation protocol: one continuous held-out sequence.
    # It is explicitly not the historical padded-frame training metric protocol.
    import numpy as np
    import pandas as pd
    import torch
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from scipy.signal import welch
    sys.path.insert(0,str(REPO))
    from models import CoreModel
    from utils.util import set_target_gain
    from utils.metrics import ACLR, EVM, NMSE
    from modules.data_collector import load_dataset
    Xtr,Ytr,_,_,X,Y=load_dataset('DPA_200MHz')
    pa_files=list((REPO/'save'/'DPA_200MHz'/'train_pa').glob(f'PA_S_{seed}_M_DGRU_H_8_F_50*.pt'))
    dpd_files=list((REPO/'save'/'DPA_200MHz'/'train_dpd').glob(f'**/DPD_S_{seed}_M_DGRU_H_8_F_50*.pt'))
    if len(pa_files)!=1 or len(dpd_files)!=1:
        raise RuntimeError(f'Expected one PA and one DPD checkpoint: {pa_files}, {dpd_files}')
    def load(p):
        net=CoreModel(2,8,1,'dgru').cuda().eval()
        net.load_state_dict(torch.load(p,map_location='cuda',weights_only=True))
        return net
    pa,dpd=load(pa_files[0]),load(dpd_files[0])
    with torch.no_grad():
        tx=torch.tensor(X,dtype=torch.float32,device='cuda')[None]
        u=dpd(tx)
        base=pa(tx)[0].cpu().numpy()
        cascade=pa(u)[0].cpu().numpy()
        u=u[0].cpu().numpy()
    assert np.isfinite(u).all() and np.isfinite(cascade).all()
    gain=float(set_target_gain(Xtr,Ytr))
    ref=gain*X
    n=2560
    def seg(a): return a[:len(a)//n*n].reshape(-1,n,2)
    def metrics(a):
        s=seg(a);r=seg(ref)
        left,right=ACLR(s,fs=800e6,nperseg=n,bw_main_ch=200e6,n_sub_ch=10)
        return {'NMSE_to_linear_target_dB':float(NMSE(s,r)),
                'EVM_dB':float(EVM(s,r,sample_rate=800000000,bw_main_ch=200e6,n_sub_ch=10,nperseg=n)),
                'ACPR_left_dBc':float(left),'ACPR_right_dBc':float(right)}
    out=ROOT/'results'/('smoke_seed90' if smoke else f'formal_seed{seed}')
    out.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(np.column_stack((X,u,base,cascade,Y)),columns=[
        'I','Q','I_dpd','Q_dpd','I_pa_sim','Q_pa_sim','I_cascade_sim','Q_cascade_sim','I_measured','Q_measured'
    ]).to_csv(out/'test_signal_chain.csv',index=False)
    report={'smoke_only':smoke,'protocol':'continuous-held-out-v1; fresh zero state at test start; no state resets between 2560-point metric segments',
        'gain_from_training_only':gain,'test_rows':len(X),'PA_checkpoint':str(pa_files[0]),'DPD_checkpoint':str(dpd_files[0]),
        'PA_model_NMSE_vs_measured_dB':float(NMSE(seg(base),seg(Y))),
        'no_DPD_simulated':metrics(base),'with_DPD_simulated':metrics(cascade),
        'no_DPD_measured_reference':metrics(Y),
        'note':'With-DPD output is simulated, not measured. One-epoch smoke results cannot establish paper performance.'}
    (out/'metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    plt.rcParams['font.family']='DejaVu Sans'
    fig,ax=plt.subplots(figsize=(9,4.8))
    series=[(base,'PA model: no DPD'),(cascade,'PA model: with DPD'),(ref,'Ideal linear reference')]
    ref_power=np.mean(np.sum(ref**2,axis=1))
    for signal,label in series:
        c=signal[:,0]+1j*signal[:,1]
        f,p=welch(c,fs=800e6,nperseg=2560,return_onesided=False)
        ax.plot(np.fft.fftshift(f)/1e6,10*np.log10(np.maximum(np.fft.fftshift(p)/ref_power,1e-30)),label=label,linewidth=1)
    ax.set(xlabel='Baseband frequency (MHz)',ylabel='PSD / ideal signal power (dB/Hz)',
           title='ONE-EPOCH SMOKE CHECK - NOT FINAL RESULTS' if smoke else 'Held-out signal-chain simulation')
    ax.legend();ax.grid(alpha=.2);fig.tight_layout();fig.savefig(out/'simulated_spectrum.png',dpi=170);plt.close(fig)
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['check','smoke','train-pa','train-dpd','export','evaluate','full'])
    p.add_argument('--seed',type=int,default=0)
    p.add_argument('--epochs',type=int,default=100)
    args=p.parse_args()
    if args.seed==90 and args.action!='smoke': p.error('Seed 90 is reserved for smoke checks.')
    if args.action=='check': return check()
    if args.action=='smoke':
        check()
        for name in ('train_pa','train_dpd','run_dpd'): stage(name,90,1,True)
        return evaluate(90,True)
    if args.action=='full':
        check()
        for name in ('train_pa','train_dpd','run_dpd'): stage(name,args.seed,args.epochs)
        return evaluate(args.seed)
    if args.action=='evaluate': return evaluate(args.seed)
    stage({'train-pa':'train_pa','train-dpd':'train_dpd','export':'run_dpd'}[args.action],args.seed,args.epochs)

if __name__=='__main__': main()
