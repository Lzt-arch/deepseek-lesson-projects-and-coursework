"""Reproducible local study. Original OpenDPD source is not modified."""
from pathlib import Path
import argparse, datetime, hashlib, json, os, subprocess, sys, time
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT.parent
REPO=BASE/'OpenDPD'
WORK=ROOT/'experiment'
SEEDS=list(range(5))
def common(seed,epochs,model):
    return ['--dataset_name','DPA_200MHz','--accelerator','cuda','--devices','0',
      '--PA_backbone','dgru','--PA_hidden_size','8','--PA_num_layers','1',
      '--DPD_backbone',model,'--DPD_hidden_size',str(8 if model=='dgru' else 11),'--DPD_num_layers','1',
      '--frame_length','50','--frame_stride','1','--batch_size','64','--batch_size_eval','256',
      '--n_epochs',str(epochs),'--seed',str(seed),'--lr','0.001','--lr_end','0.000001',
      '--opt_type','adamw','--lr_schedule','1','--patience','10','--decay_factor','0.5',
      '--loss_type','l2','--eval_test','0','--metric_profile','legacy-opendpd-v1']
def run_stage(step,seed,epochs,model='dgru',work=WORK):
    work.mkdir(parents=True,exist_ok=True)
    logdir=work/'execution';logdir.mkdir(exist_ok=True)
    key=f'{step}_{model}_seed{seed}'
    done=logdir/(key+'.json')
    if done.exists() and json.loads(done.read_text())['exit_code']==0:
        print('Already complete:',key,flush=True);return
    cmd=[sys.executable,str(REPO/'main.py'),'--step',step]+common(seed,epochs,model)
    log=logdir/(key+'.log')
    env=os.environ.copy();env.update(PYTHONIOENCODING='utf-8',PYTHONUTF8='1',MPLBACKEND='Agg',FORCE_COLOR='0')
    start=time.time(); print('Starting',key,flush=True)
    with log.open('w',encoding='utf-8') as f:
        p=subprocess.run(cmd,cwd=work,stdout=f,stderr=subprocess.STDOUT,env=env)
    record={'stage':step,'model':model,'seed':seed,'epochs':epochs,'command':cmd,'cwd':str(work),
      'seconds':round(time.time()-start,3),'exit_code':p.returncode,'finished':datetime.datetime.now().isoformat()}
    done.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Finished',key,record['seconds'],'seconds',p.returncode,flush=True)
    if p.returncode:raise RuntimeError(log.read_text(encoding='utf-8')[-5000:])
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--seed',type=int);ap.add_argument('--epochs',type=int,default=100)
    ap.add_argument('--stage',choices=['all','train_pa','train_dpd','run_dpd'],default='all')
    ap.add_argument('--model',choices=['dgru','gru'],default='dgru');ap.add_argument('--work')
    a=ap.parse_args();work=Path(a.work).resolve() if a.work else WORK
    for seed in SEEDS if a.seed is None else [a.seed]:
        if a.stage!='all':run_stage(a.stage,seed,a.epochs,a.model,work);continue
        run_stage('train_pa',seed,a.epochs,'dgru',work)
        for model in ['dgru','gru']:
            run_stage('train_dpd',seed,a.epochs,model,work)
            run_stage('run_dpd',seed,a.epochs,model,work)
if __name__=='__main__':main()
