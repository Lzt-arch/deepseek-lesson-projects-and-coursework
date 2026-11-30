"""Local-only learning interface. Runs fixed, allowlisted experiment commands."""
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
import json,os,subprocess,sys,threading,time,urllib.parse
ROOT=Path(__file__).resolve().parents[1];PORT=8055
STATE={'running':False,'message':'尚未创建学习实验','run':None,'completed':[],'log':''}
LOCK=threading.Lock()
def task(stage,seed,epochs,run):
    work=ROOT/'learning_runs'/run;work.mkdir(parents=True,exist_ok=True)
    if stage=='evaluate':cmd=[sys.executable,str(ROOT/'scripts'/'evaluate_learning.py'),str(work),str(seed)]
    else:cmd=[sys.executable,str(ROOT/'scripts'/'run_study.py'),'--work',str(work),'--seed',str(seed),'--epochs',str(epochs),'--stage',stage]
    log=work/(stage+'_console.log')
    try:
      env=os.environ.copy();env.update(PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
      with log.open('w',encoding='utf-8') as f:
        p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env,cwd=ROOT)
        with LOCK:STATE['pid']=p.pid
        code=p.wait()
      with LOCK:
        STATE['message']=stage+(' 已完成' if code==0 else ' 失败，请看日志')
        if code==0:STATE['completed'].append(stage)
        STATE['running']=False
    except Exception as e:
      with LOCK:STATE.update(running=False,message=str(e))
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def sendjson(self,value,status=200):
      b=json.dumps(value,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
    def do_GET(self):
      if self.path=='/api/status':
        with LOCK:s=dict(STATE)
        if s['run']:
          p=ROOT/'learning_runs'/s['run'];logs=sorted(p.glob('*console.log'),key=lambda f:f.stat().st_mtime)
          text=logs[-1].read_text(encoding='utf-8',errors='replace')[-6000:] if logs else ''
          stages=sorted((p/'execution').glob('*.log'),key=lambda f:f.stat().st_mtime) if (p/'execution').exists() else []
          if stages:text+='\n'+stages[-1].read_text(encoding='utf-8',errors='replace')[-5000:]
          s['log']=text
          if (p/'learning_metrics.json').exists():s['metrics']=json.loads((p/'learning_metrics.json').read_text())
        return self.sendjson(s)
      if self.path=='/':self.path='/学习实验台.html'
      return super().do_GET()
    def do_POST(self):
      origin=self.headers.get('Origin')
      if origin not in (None,f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}'):return self.sendjson({'error':'仅允许本机同源页面'},403)
      if self.headers.get('Host') not in (f'127.0.0.1:{PORT}',f'localhost:{PORT}'):return self.sendjson({'error':'invalid host'},403)
      try:
        size=int(self.headers.get('Content-Length',0))
        if not 0<size<2048:raise ValueError('invalid body')
        data=json.loads(self.rfile.read(size));stage=data.get('stage');seed=int(data.get('seed',0));epochs=int(data.get('epochs',100))
        if not 0<=seed<=99 or not 1<=epochs<=100:raise ValueError('种子0至99，轮数1至100')
        if stage not in ['new','train_pa','train_dpd','run_dpd','evaluate']:raise ValueError('unknown stage')
        with LOCK:
          if STATE['running']:return self.sendjson({'error':'已有训练正在进行'},409)
          if stage=='new':
            run=time.strftime('%Y%m%d_%H%M%S')+f'_{time.time_ns()%1000000:06d}'
            STATE.update(run=run,seed=seed,epochs=epochs,completed=[],message='学习实验已创建，先训练PA',log='')
            return self.sendjson(STATE)
          if STATE['run'] is None:raise ValueError('请先创建学习实验')
          prereq={'train_dpd':'train_pa','run_dpd':'train_dpd','evaluate':'run_dpd'}
          if stage in prereq and prereq[stage] not in STATE['completed']:raise ValueError('请先完成 '+prereq[stage])
          STATE.update(running=True,message='正在运行 '+stage)
          args=(stage,STATE['seed'],STATE['epochs'],STATE['run'])
        threading.Thread(target=task,args=args,daemon=True).start();return self.sendjson({'ok':True})
      except (ValueError,TypeError,json.JSONDecodeError) as e:return self.sendjson({'error':str(e)},400)
if __name__=='__main__':
    print(f'Learning interface: http://127.0.0.1:{PORT}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
