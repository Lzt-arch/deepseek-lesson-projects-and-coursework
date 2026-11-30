"""Held-out evaluation, MP ridge/ILA baseline, quantization sensitivity, figures.
No test observations are used for fitting, hyperparameter or checkpoint selection.
"""
from pathlib import Path
import sys,os,json,time,hashlib,copy,types
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT.parent;REPO=BASE/'OpenDPD';WORK=ROOT/'experiment'
sys.path.insert(0,str(REPO))
import numpy as np,pandas as pd,torch
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.signal import welch
from models import CoreModel
from utils.metrics import NMSE,EVM,ACLR
from utils.util import set_target_gain
from modules.data_collector import load_dataset
OUT=ROOT/'results';FIG=ROOT/'figures'
for p in [OUT,FIG,ROOT/'models']:p.mkdir(parents=True,exist_ok=True)
plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':11,'figure.dpi':140,
 'axes.spines.top':False,'axes.spines.right':False,'savefig.bbox':'tight'})
COL=['#526779','#008B91','#DB8230','#6562A8','#B75059']
Xtr,Ytr,Xv,Yv,Xt,Yt=load_dataset('DPA_200MHz');GAIN=float(set_target_gain(Xtr,Ytr));N=2560
def dump(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def seg(x):return np.asarray(x).reshape(-1,N,2)
def iq(z):return np.stack([z.real,z.imag],axis=-1)
def cx(x):return x[...,0]+1j*x[...,1]
def score(y,ref):
    y,r=seg(y),seg(ref);l,rr=ACLR(y,fs=800e6,nperseg=N,bw_main_ch=200e6,n_sub_ch=10)
    return {'NMSE_dB':float(NMSE(y,r)),'EVM_legacy_dB':float(EVM(y,r)),
      'ACPR_L_dBc':float(l),'ACPR_R_dBc':float(rr),'ACPR_AVG_dBc':float((l+rr)/2)}
def loadnet(kind,seed,model='dgru'):
    hidden=8 if model=='dgru' else 11
    pats=list((WORK/'save'/'DPA_200MHz'/kind).glob(f'**/*S_{seed}_M_{model.upper()}_H_{hidden}_F_50_P_*.pt'))
    assert len(pats)==1,pats
    net=CoreModel(2,hidden,1,model).cuda().eval()
    net.load_state_dict(torch.load(pats[0],map_location='cuda',weights_only=True));return net,pats[0]
def infer(net,x,protocol='segmented'):
    shape=seg(x).shape if protocol=='segmented' else (1,len(x),2)
    with torch.no_grad():out=net(torch.tensor(x.reshape(shape),device='cuda',dtype=torch.float32))
    return out.cpu().numpy().reshape(-1,2)
def basis(z,order,memory):
    z=np.asarray(z);a=np.zeros((len(z),memory),complex)
    for m in range(memory):a[m:,m]=z[:len(z)-m]
    return np.concatenate([a*abs(a)**(k-1) for k in range(1,order+1,2)],axis=1)
def fit_basis(A,target,alpha):
    scale=np.sqrt(np.mean(abs(A)**2,axis=0));scale=np.maximum(scale,1e-14)
    Z=A/scale
    c=np.linalg.solve(Z.conj().T@Z/len(Z)+alpha*np.eye(Z.shape[1]),Z.conj().T@target/len(Z))
    return c/scale
def mp_apply(x,c,o,m,protocol='segmented'):
    seqs=seg(x) if protocol=='segmented' else np.asarray(x)[None]
    return iq(np.concatenate([basis(cx(a),o,m)@c for a in seqs]))
def nmse_simple(y,r):return float(10*np.log10(np.mean(abs(y-r)**2)/np.mean(abs(r)**2)))
def savefig(name):
    plt.tight_layout();plt.savefig(FIG/(name+'.png'),dpi=190);plt.savefig(FIG/(name+'.svg'));plt.close()
def train_mp():
    print('MP grid: training only; selection on validation only',flush=True)
    pa0,_=loadnet('train_pa',0)
    candidates=[];fits={};best_forward=None;best_inverse=None
    t=time.time()
    for o in [3,5,7,9]:
      for m in [1,3,5,9]:
        Af=basis(cx(Xtr),o,m);Ai=basis(cx(Ytr)/GAIN,o,m)
        for alpha in [1e-8,1e-5,1e-2]:
          cf=fit_basis(Af,cx(Ytr),alpha);ci=fit_basis(Ai,cx(Xtr),alpha)
          pf=mp_apply(Xv,cf,o,m);u=mp_apply(Xv,ci,o,m);pv=infer(pa0,u)
          sf=score(pf,Yv);sv=score(pv,GAIN*Xv)
          row={'order':o,'memory':m,'ridge':alpha,'real_parameters':2*len(cf),
            'val_PA_NMSE_dB':sf['NMSE_dB'],'val_DPD_ACPR_AVG_dBc':sv['ACPR_AVG_dBc'],
            'val_DPD_NMSE_dB':sv['NMSE_dB']}
          candidates.append(row);key=(o,m,alpha);fits[key]=(cf,ci)
          if best_forward is None or row['val_PA_NMSE_dB']<best_forward['val_PA_NMSE_dB']:best_forward=row
          if best_inverse is None or row['val_DPD_ACPR_AVG_dBc']<best_inverse['val_DPD_ACPR_AVG_dBc']:best_inverse=row
    cf=fits[tuple(best_forward[k] for k in ['order','memory','ridge'])][0]
    ci=fits[tuple(best_inverse[k] for k in ['order','memory','ridge'])][1]
    np.savez(ROOT/'models'/'mp_coefficients.npz',forward=cf,inverse=ci)
    result={'forward':best_forward,'inverse':best_inverse,'seconds':time.time()-t,
      'selection':'Forward: validation NMSE. Inverse: mean L/R validation ACPR in seed0 DGRU PA. No test selection.',
      'method':'Complex odd-order memory polynomial, standardized ridge least squares. One-shot indirect learning from y/G to x. No additional RF measurement iteration.',
      'grid_count':len(candidates),'normal_equation':'Solve (Z^H Z / N + alpha I)c=Z^H target/N; Z columns RMS-normalized.'}
    dump(OUT/'mp_selection.json',result);pd.DataFrame(candidates).to_csv(OUT/'mp_search_all.csv',index=False)
    print('MP selected',result,flush=True);return result,cf,ci
def main():
    start=time.time();mp,cf,ci=train_mp();rows=[];signals={};nets={};pa_models=[];checkpoints=[]
    for seed in range(5):
      pa,p=loadnet('train_pa',seed);pa_models.append(pa);checkpoints.append(str(p))
      nets[seed]={model:loadnet('train_dpd',seed,model)[0] for model in ['dgru','gru']}
      for protocol in ['segmented','continuous']:
        base=infer(pa,Xt,protocol)
        rows.append(dict(seed=seed,method='PA_DGRU',protocol=protocol,**score(base,Yt)))
        rows.append(dict(seed=seed,method='No_DPD',protocol=protocol,**score(base,GAIN*Xt)))
        for model in ['dgru','gru','MP_ILA']:
          if model=='MP_ILA':u=mp_apply(Xt,ci,mp['inverse']['order'],mp['inverse']['memory'],protocol)
          else:u=infer(nets[seed][model],Xt,protocol)
          out=infer(pa,u,protocol)
          rows.append(dict(seed=seed,method=model,protocol=protocol,**score(out,GAIN*Xt)))
          data=np.column_stack([Xt,u,out,Yt]);cols=['I_x','Q_x','I_u','Q_u','I_sim_output','Q_sim_output','I_measured_noDPD','Q_measured_noDPD']
          pd.DataFrame(data,columns=cols).to_csv(OUT/f'signal_{model}_seed{seed}_{protocol}.csv',index=False)
          if seed==0 and protocol=='segmented':signals[model]=(u,out)
        if seed==0 and protocol=='segmented':signals['No_DPD']=(Xt,base)
    for protocol in ['segmented','continuous']:
      p=mp_apply(Xt,cf,mp['forward']['order'],mp['forward']['memory'],protocol)
      rows.append(dict(seed=-1,method='PA_MP',protocol=protocol,**score(p,Yt)))
    rows.append(dict(seed=-1,method='Measured_noDPD',protocol='segmented',**score(Yt,GAIN*Xt)))
    df=pd.DataFrame(rows);df.to_csv(OUT/'metrics_all_runs.csv',index=False)
    metrics=['NMSE_dB','EVM_legacy_dB','ACPR_L_dBc','ACPR_R_dBc','ACPR_AVG_dBc'];summary=[]
    for (method,protocol),d in df.groupby(['method','protocol']):
      summary.append({'method':method,'protocol':protocol,'n':len(d),
       **{k+'_mean':float(d[k].mean()) for k in metrics},**{k+'_std':float(d[k].std(ddof=1)) if len(d)>1 else 0. for k in metrics}})
    pd.DataFrame(summary).to_csv(OUT/'metrics_summary.csv',index=False);dump(OUT/'metrics_summary.json',summary)
    # Cross-evaluation changes only the surrogate observer; diagonal is the training observer.
    cross=np.zeros((5,5))
    for i in range(5):
      u=infer(nets[i]['dgru'],Xt)
      for j in range(5):cross[i,j]=score(infer(pa_models[j],u),GAIN*Xt)['ACPR_AVG_dBc']
    pd.DataFrame(cross,index=[f'DPD_seed{i}' for i in range(5)],columns=[f'PA_seed{i}' for i in range(5)]).to_csv(OUT/'cross_surrogate_ACPR.csv')
    # Fixed numerical experiment: input and weight quantization; internal arithmetic stays float32.
    qrows=[];raw_quant=[];net=nets[0]['dgru'];float_u=infer(net,Xt);input_max=float(abs(Xv).max())
    def zero_safe_forward(self,x,h_0):
      i=x[...,0:1];q=x[...,1:2];a=torch.sqrt(i*i+q*q);den=torch.where(a==0,torch.ones_like(a),a)
      features=torch.cat((i,q,a,a**3,q/den,i/den),dim=-1)
      out,_=self.rnn(features,h_0)
      return self.fc_out(torch.cat((torch.relu(self.fc_hid(out)),features),dim=-1))
    safe=copy.deepcopy(net);safe.backbone.forward=types.MethodType(zero_safe_forward,safe.backbone)
    assert np.max(abs(infer(safe,Xt)-float_u))<1e-6
    def quant(a,b,maxabs=None):
      bound=(1<<(b-1))-1;scale=(float(abs(a).max()) if maxabs is None else maxabs)/bound
      return np.clip(np.round(a/scale),-bound,bound)*scale
    for bits in [16,12,10,8,6,4]:
      qnet=copy.deepcopy(net);sd={}
      for k,v in qnet.state_dict().items():sd[k]=torch.tensor(quant(v.cpu().numpy(),bits),device='cuda',dtype=v.dtype)
      qnet.load_state_dict(sd);qx=quant(Xt,bits,input_max);raw=infer(qnet,qx)
      raw_quant.append({'bits':bits,'zero_IQ_samples':int(np.all(qx==0,axis=1).sum()),'finite_output':bool(np.isfinite(raw).all()),
        'explanation':'Original DGRU computes I/amp and Q/amp. Quantized exact zero causes 0/0. Safe extension maps both phase features to 0 at zero input.'})
      qnet.backbone.forward=types.MethodType(zero_safe_forward,qnet.backbone)
      u=infer(qnet,qx);assert np.isfinite(u).all();out=infer(pa_models[0],u)
      qrows.append({'bits':bits,'weight_storage_bytes_theoretical':486*bits/8,
       'DPD_output_vs_float_NMSE_dB':nmse_simple(cx(u),cx(float_u)),
       'input_clip_fraction':float((abs(Xt)>input_max).mean()),**score(out,GAIN*Xt)})
      torch.save(qnet.state_dict(),ROOT/'models'/f'dpd_seed0_fakequant_{bits}bit_float_container.pt')
    pd.DataFrame(qrows).to_csv(OUT/'quantization_sensitivity.csv',index=False)
    dump(OUT/'quantization_zero_input_failures.json',raw_quant)
    # Exact checks: recompute metrics on selected validation checkpoints and compare training logs.
    checks=[];curves={'PA':{},'dgru':{},'gru':{}}
    for seed in range(5):
      for kind,model in [('train_pa','dgru'),('train_dpd','dgru'),('train_dpd','gru')]:
        hid=8 if model=='dgru' else 11
        hist=list((WORK/'log'/'DPA_200MHz'/kind).glob(f'**/history/*S_{seed}_M_{model.upper()}_H_{hid}_*.csv'))[0]
        best=Path(str(hist).replace(os.sep+'history'+os.sep,os.sep+'best'+os.sep))
        h=pd.read_csv(hist);b=pd.read_csv(best).iloc[-1];stage='PA' if kind=='train_pa' else model
        curves[stage][str(seed)]=h.to_dict('records')
        pred=infer(pa_models[seed],Xv) if stage=='PA' else infer(pa_models[seed],infer(nets[seed][model],Xv))
        s=score(pred,Yv if stage=='PA' else GAIN*Xv)
        diffs={k:abs(s[k]-float(b[col])) for k,col in [('NMSE_dB','VAL_NMSE'),('ACPR_L_dBc','VAL_ACLR_L'),('ACPR_R_dBc','VAL_ACLR_R')]}
        checks.append({'seed':seed,'stage':stage,'epoch_zero_based':int(b['EPOCH']),'max_metric_difference_dB':max(diffs.values()),'differences':diffs})
    assert max(c['max_metric_difference_dB'] for c in checks)<0.002,checks
    dump(OUT/'checkpoint_validation_checks.json',checks);dump(OUT/'training_curves.json',curves)
    paper={
      'source':'OpenDPD arXiv:2401.08318v2 Table I, page 4. Transcribed numeric entries; not new RF measurements.',
      'DGRU':{'parameters':486,'NMSE':[-41.85,.51],'L':[-49.20,.64],'R':[-46.44,.67],'EVM':[-44.20,.56],'measured_L':[-44.69,.57],'measured_R':[-44.47,.27],'measured_EVM':[-35.22,.38]},
      'GRU':{'parameters':488,'NMSE':[-39.63,.51],'L':[-44.84,1.03],'R':[-43.79,.52],'EVM':[-42.66,1.10],'measured_L':[-42.86,.53],'measured_R':[-41.85,1.01],'measured_EVM':[-35.02,.62]},
      'GMP':{'parameters':495,'NMSE':[-21.07,.06],'L':[-42.60,1.40],'R':[-39.72,1.28],'EVM':[-21.50,.27],'measured_L':[-41.37,.67],'measured_R':[-40.59,.24],'measured_EVM':[-31.60,.30]},
      'No_DPD':{'L':[-32.19,.67],'R':[-30.71,.75],'EVM':[-33.06,.73]},'PA_DGRU_best_test_NMSE':-31.61}
    dump(OUT/'paper_table_reference.json',paper)
    # Machine-readable spectrum for editable PPT charts and browser interactions.
    spec={};refpower=np.mean(abs(cx(GAIN*Xt))**2)
    for name,signal in [('Measured_noDPD',Yt),('Ideal',GAIN*Xt)]+[(k,v[1]) for k,v in signals.items()]:
      f,p=welch(cx(seg(signal)),fs=800e6,nperseg=N,return_onesided=False,axis=-1)
      spec[name]=10*np.log10(np.maximum(np.fft.fftshift(p.mean(axis=0))/refpower,1e-30))
    freq=np.fft.fftshift(f)/1e6
    pd.DataFrame({'frequency_MHz':freq,**spec}).to_csv(OUT/'spectrum_seed0.csv',index=False)
    create_figures(df,curves,signals,summary,qrows,cross,mp,paper,freq,spec)
    dashboard={'summary':summary,'runs':rows,'mp':mp,'paper':paper,'quantization':qrows,'quantization_raw_failures':raw_quant,'cross':cross.tolist(),
      'curves':{stage:{seed:{'epoch':[int(r['EPOCH'])+1 for r in hs],
       'train_loss':[r['TRAIN_LOSS'] for r in hs],'val_loss':[r['VAL_LOSS'] for r in hs],
       'nmse':[r['VAL_NMSE'] for r in hs],'acpr':[r['VAL_ACLR_AVG'] for r in hs]} for seed,hs in seeds.items()} for stage,seeds in curves.items()},
      'spectrum':{'frequency':freq[::4].tolist(),**{k:v[::4].tolist() for k,v in spec.items()}},
      'sample':{'x':Xt[:240].tolist(),'y':Yt[:240].tolist(),'u':signals['dgru'][0][:240].tolist(),'output':signals['dgru'][1][:240].tolist()},
      'gain':GAIN,'counts':[len(Xtr),len(Xv),len(Xt)],'protocol':'segmented=3 independent 2560-point sequences, zero GRU state at each segment. continuous=one 7680-point inference.'}
    dump(OUT/'dashboard_data.json',dashboard)
    (ROOT/'dashboard_data.js').write_text('window.STUDY='+json.dumps(dashboard,ensure_ascii=False,allow_nan=False)+';',encoding='utf-8')
    manifest={'created':time.strftime('%Y-%m-%d %H:%M:%S'),'source_commit':'aba888b87199d7ae7802ce931987e3aa3c951410',
      'seed_list':list(range(5)),'epochs_per_model':100,'gain_from_train':GAIN,'test_used_for_selection':False,
      'torch':torch.__version__,'gpu':torch.cuda.get_device_name(),'python':sys.version,'analysis_seconds':time.time()-start,
      'stats':'Arithmetic mean of dB metrics; sample standard deviation ddof=1. Five seeds on one fixed split, not five independent datasets.',
      'MP_ILA':'One deterministic model evaluated with five different PA surrogates. Its std is observer variation, not repeated MP training.',
      'quantization':'Symmetric signed round-to-nearest per-weight-tensor scales; input range calibrated on validation. Zero-safe phase-feature extension used and original failures retained. All intermediate and nonlinear calculations remain float32.',
      'data_hashes':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (REPO/'datasets'/'DPA_200MHz').glob('*.csv')}}
    dump(OUT/'manifest.json',manifest)
    print(pd.DataFrame(summary).to_string(index=False),flush=True);print('ANALYSIS COMPLETE',flush=True)
def create_figures(df,curves,signals,summary,qrows,cross,mp,paper,freq,spec):
    fig,ax=plt.subplots(1,2,figsize=(11.5,4.2))
    for seed,hs in curves['PA'].items():
      ax[0].plot(np.arange(1,101),[r['VAL_NMSE'] for r in hs],label='seed '+seed,lw=1.25)
    ax[0].set(xlabel='训练轮数',ylabel='验证集 NMSE / dB',title='PA模型逐轮学习真实输出');ax[0].legend(ncol=2,fontsize=8);ax[0].grid(alpha=.2)
    for stage,color in [('dgru',COL[1]),('gru',COL[2])]:
      a=np.array([[r['VAL_ACLR_AVG'] for r in h] for h in curves[stage].values()]);mu=a.mean(0);sd=a.std(0,ddof=1)
      ax[1].plot(np.arange(1,101),mu,color=color,label=stage.upper());ax[1].fill_between(np.arange(1,101),mu-sd,mu+sd,color=color,alpha=.15)
    ax[1].set(xlabel='训练轮数',ylabel='验证集平均 SIM-ACPR / dBc',title='DPD训练：5次均值与标准差');ax[1].legend();ax[1].grid(alpha=.2);savefig('01_training_curves')
    fig,ax=plt.subplots(1,2,figsize=(11.5,4.1));h=curves['PA']['0'];h2=curves['dgru']['0']
    for a,hs,title in zip(ax,[h,h2],['PA拟合误差','DPD级联误差']):
      a.semilogy(np.arange(1,101),[r['TRAIN_LOSS'] for r in hs],label='训练帧 MSE');a.semilogy(np.arange(1,101),[r['VAL_LOSS'] for r in hs],label='验证长段 MSE')
      a.set(xlabel='训练轮数',ylabel='均方误差',title=title+'，seed 0');a.legend();a.grid(alpha=.2)
    savefig('02_loss_curves')
    fig,ax=plt.subplots(figsize=(10,4.8))
    for name,label,color in [('No_DPD','无DPD（模型）',COL[0]),('MP_ILA','传统 MP-ILA',COL[2]),('gru','GRU',COL[3]),('dgru','DGRU',COL[1])]:ax.plot(freq,spec[name],label=label,color=color,lw=1)
    ax.axvspan(-120,-100,color='grey',alpha=.10);ax.axvspan(100,120,color='grey',alpha=.10)
    ax.set(xlabel='基带频率 / MHz',ylabel='相对理想信号功率的谱密度 / dB/Hz',title='同一个PA模型上的测试频谱，seed 0',xlim=(-200,200));ax.legend(ncol=2);ax.grid(alpha=.2);savefig('03_spectrum_comparison')
    fig,ax=plt.subplots(1,2,figsize=(11.5,4.3));d=df[df.protocol=='segmented'];methods=['No_DPD','MP_ILA','gru','dgru'];labels=['无DPD','MP-ILA','GRU','DGRU']
    for k,a in zip(['ACPR_L_dBc','ACPR_R_dBc'],ax):
      for i,m in enumerate(methods):
        values=d[d.method==m][k].to_numpy();a.scatter(np.full(len(values),i)+np.linspace(-.10,.10,len(values)),values,color=COL[i],s=23)
        a.errorbar(i,values.mean(),yerr=values.std(ddof=1),fmt='_',ms=22,color='black',capsize=6)
      a.set(xticks=range(4),xticklabels=labels,ylabel='SIM-ACPR / dBc',title='左邻道' if k=='ACPR_L_dBc' else '右邻道');a.grid(axis='y',alpha=.2)
    savefig('04_acpr_five_runs')
    fig,ax=plt.subplots(1,2,figsize=(11.5,4.3))
    for a,metric,pk,title in zip(ax,['ACPR_L_dBc','ACPR_R_dBc'],['L','R'],['左邻道','右邻道']):
      for i,m in enumerate(['gru','dgru']):
        vs=d[d.method==m][metric];a.errorbar(i-.10,paper[m.upper()][pk][0],yerr=paper[m.upper()][pk][1],fmt='o',color=COL[0],capsize=5,label='论文仿真' if i==0 else None)
        a.errorbar(i+.10,vs.mean(),yerr=vs.std(ddof=1),fmt='s',color=COL[1],capsize=5,label='本地分段仿真' if i==0 else None)
      a.set(xticks=[0,1],xticklabels=['GRU','DGRU'],ylabel='SIM-ACPR / dBc',title=title);a.legend();a.grid(alpha=.2)
    savefig('05_paper_comparison')
    fig,ax=plt.subplots(1,2,figsize=(11.5,4.3));base=signals['No_DPD'][1];x=cx(Xt);y=cx(Yt)
    ax[0].scatter(abs(x),abs(y),s=3,alpha=.18,label='真实测试输出',color=COL[0]);ax[0].scatter(abs(x)[::8],abs(cx(base))[::8],s=5,alpha=.35,label='PA模型预测',color=COL[1]);ax[0].set(xlabel='输入幅度',ylabel='输出幅度',title='功放幅度特性');ax[0].legend()
    t=np.arange(160);ax[1].plot(t,Yt[:160,0],label='真实输出 I',color=COL[0]);ax[1].plot(t,base[:160,0],label='PA预测 I',color=COL[1],ls='--');ax[1].set(xlabel='测试采样序号',ylabel='I分量',title='测试序列局部对照');ax[1].legend();savefig('06_real_test_fit')
    fig,ax=plt.subplots(1,2,figsize=(11.5,4.2));q=pd.DataFrame(qrows)
    ax[0].plot(q.bits,q.ACPR_L_dBc,'o-',label='左邻道');ax[0].plot(q.bits,q.ACPR_R_dBc,'s-',label='右邻道');ax[0].axhline(float(d[(d.method=='dgru')&(d.seed==0)].ACPR_AVG_dBc.iloc[0]),ls='--',color='grey',label='浮点左右平均');ax[0].set(xlabel='输入与权重位宽 / bit',ylabel='SIM-ACPR / dBc',title='量化敏感性（内部仍用浮点）');ax[0].legend(fontsize=9)
    ax[1].plot(q.bits,q.DPD_output_vs_float_NMSE_dB,'o-',color=COL[1]);ax[1].set(xlabel='输入与权重位宽 / bit',ylabel='补偿信号相对浮点的 NMSE / dB',title='补偿信号数值误差')
    for a in ax:a.set_xticks(q.bits);a.grid(alpha=.2)
    savefig('07_quantization')
    fig,ax=plt.subplots(figsize=(6.8,5.1));im=ax.imshow(cross,cmap='viridis_r')
    for i in range(5):
      for j in range(5):ax.text(j,i,f'{cross[i,j]:.1f}',ha='center',va='center',color='white' if cross[i,j]>cross.mean() else 'black')
    ax.set(xlabel='评价用PA模型的随机种子',ylabel='DPD训练时配对的随机种子',title='更换功放模拟器后的平均邻道泄漏',xticks=range(5),yticks=range(5));fig.colorbar(im,ax=ax,label='SIM-ACPR / dBc');savefig('08_cross_surrogate')
    fig,ax=plt.subplots(figsize=(9,4.3))
    for i,m in enumerate(['gru','dgru']):
      for p,off in [('segmented',-.10),('continuous',.10)]:
        vs=df[(df.method==m)&(df.protocol==p)].ACPR_AVG_dBc
        ax.errorbar(i+off,vs.mean(),yerr=vs.std(ddof=1),fmt='o',capsize=5,label=p if i==0 else None)
    ax.set(xticks=[0,1],xticklabels=['GRU','DGRU'],ylabel='平均 SIM-ACPR / dBc',title='分段重置与整段连续推理的差异');ax.legend();ax.grid(alpha=.2);savefig('09_protocol_comparison')
if __name__=='__main__':main()
