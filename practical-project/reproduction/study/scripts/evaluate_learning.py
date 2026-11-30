from pathlib import Path
import sys,json
import numpy as np,pandas as pd,torch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT.parent/'OpenDPD'))
from models import CoreModel
from modules.data_collector import load_dataset
from utils.metrics import NMSE,EVM,ACLR
from utils.util import set_target_gain
work=Path(sys.argv[1]).resolve();seed=int(sys.argv[2]);Xt,Yt,Xv,Yv,X,Y=load_dataset('DPA_200MHz')
def net(stage):
    p=list((work/'save'/'DPA_200MHz'/stage).glob(f'**/*S_{seed}_M_DGRU_H_8_F_50_P_486.pt'))
    assert len(p)==1,p
    n=CoreModel(2,8,1,'dgru').cuda().eval();n.load_state_dict(torch.load(p[0],map_location='cuda',weights_only=True));return n
pa,dpd=net('train_pa'),net('train_dpd');x=torch.tensor(X.reshape(-1,2560,2),dtype=torch.float32,device='cuda')
with torch.no_grad():u=dpd(x);base=pa(x).cpu().numpy();out=pa(u).cpu().numpy();u=u.cpu().numpy()
ref=(set_target_gain(Xt,Yt)*X).reshape(-1,2560,2)
def score(a):
    l,r=ACLR(a);return {'NMSE_dB':float(NMSE(a,ref)),'ACPR_L_dBc':float(l),'ACPR_R_dBc':float(r),'EVM_legacy_dB':float(EVM(a,ref))}
result={'no_DPD':score(base),'DGRU':score(out),'protocol':'segmented 2560, fresh state per segment; simulated, not RF measured'}
(work/'learning_metrics.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
pd.DataFrame(np.column_stack([X,u.reshape(-1,2),out.reshape(-1,2)]),columns=['I','Q','I_dpd','Q_dpd','I_sim','Q_sim']).to_csv(work/'learning_signals.csv',index=False)
print(json.dumps(result,indent=2),flush=True)
