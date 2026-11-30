from pathlib import Path
import json,re
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,PageBreak,Table,TableStyle,Image
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output';OUT.mkdir(exist_ok=True)
D=json.loads((ROOT/'results/dashboard_data.json').read_text(encoding='utf-8'))
def row(m):return next(r for r in D['summary'] if r['method']==m and r['protocol']=='segmented')
def pm(m,k):r=row(m);return f"{r[k+'_mean']:.2f} ± {r[k+'_std']:.2f}"
src=OUT/'实验流程与复现说明.md';text=src.read_text(encoding='utf-8').split('\n---page---\n\n# 附录A')[0].rstrip()
table='| 方法 | 左邻道 dBc | 右邻道 dBc | NMSE dB |\n| --- | --- | --- | --- |\n'+'\n'.join(f'| {n} | {pm(m,"ACPR_L_dBc")} | {pm(m,"ACPR_R_dBc")} | {pm(m,"NMSE_dB")} |' for m,n in [('No_DPD','无DPD'),('MP_ILA','MP-ILA'),('gru','GRU'),('dgru','DGRU')])
paper='| 指标 | 论文DGRU | 本地DGRU |\n| --- | --- | --- |\n'+'\n'.join(f'| {label} | {D["paper"]["DGRU"][pk][0]:.2f} ± {D["paper"]["DGRU"][pk][1]:.2f} | {pm("dgru",mk)} |' for label,pk,mk in [('左SIM-ACPR','L','ACPR_L_dBc'),('右SIM-ACPR','R','ACPR_R_dBc'),('DPD NMSE','NMSE','NMSE_dB'),('历史SIM-EVM','EVM','EVM_legacy_dB')])
append=f'''
---page---

# 附录A / 本机正式测试结果

数据来自results/metrics_summary.csv。采用分段口径，每个2,560点段重置状态。所有补偿输出来自PA模型仿真。

{table}

本机PA预测相对实测y的NMSE为{pm('PA_DGRU','NMSE_dB')} dB。MP功放模型为{row('PA_MP')['NMSE_dB_mean']:.2f} dB。论文DGRU最佳测试NMSE为-31.61 dB，最佳值和多次均值应区别。

![本地训练曲线](../figures/01_training_curves.png)

看左图学习PA怎样逐渐逼近真实数据，看右图学习补偿怎样降低邻道泄漏。曲线来自验证集，表格来自独立测试集。

---page---

# 附录B / 同一模拟器下的传统与神经网络

![本地频谱](../figures/03_spectrum_comparison.png)

频谱固定seed 0，表A覆盖五次。所有曲线采用同一理想信号功率作归一化。灰色区域对应邻道。

![五次邻道结果](../figures/04_acpr_five_runs.png)

点表示单次结果，横线与误差棒表示均值和标准差。MP-ILA的泄漏低于DGRU，但其NMSE约-31.58 dB，弱于DGRU约-39.56 dB。当前证据说明多指标取舍。

---page---

# 附录C / 本地与论文仿真的数值差异

{paper}

论文仿真与本地使用接近的训练设置，但本地DGRU误差波动更大。保留seed 1较差NMSE，避免只呈现最好结果。论文真实射频实测与本地SIM分开讨论。

![论文对照](../figures/05_paper_comparison.png)

本地左、右平均SIM-ACPR比论文分别高约0.21、0.47 dB，即泄漏略大。本地NMSE均值约高2.29 dB，EVM约高1.90 dB。差异不是“完全复现”的证明。

---page---

# 附录D / 量化、真实数据和交叉评价

![量化敏感性](../figures/07_quantization.png)

以上使用零输入相位特征置0的扩展。原始低位宽NaN失败保存在results/quantization_zero_input_failures.json。内部运算仍为浮点，不等同于完整定点硬件。

![真实测试数据拟合](../figures/06_real_test_fit.png)

左侧是原始测试输入幅度与实测输出幅度关系，右侧是实测I与PA预测I的局部对照。这是波形与行为模型对照，不是解调星座图。

---page---

# 附录E / 模拟器依赖与读数说明

![跨模拟器评价](../figures/08_cross_surrogate.png)

每一行DPD保持固定，只改变评价用PA模型。对角线为训练配对模型，其他格子帮助观察模拟器依赖。各PA仍使用相同数据，因此不能据此声称跨器件泛化。

![评价口径比较](../figures/09_protocol_comparison.png)

segmented表示分段重置，continuous表示整段连续。当前差异小不意味着所有网络都如此。两套逐点输出都已保留，便于进一步分析。
'''
text+='\n'+append;src.write_text(text,encoding='utf-8')
pdfmetrics.registerFont(TTFont('CN','C:/Windows/Fonts/simhei.ttf'))
body=ParagraphStyle('body',fontName='CN',fontSize=10.2,leading=17,wordWrap='CJK',spaceAfter=11,textColor=colors.HexColor('#253847'))
head=ParagraphStyle('head',parent=body,fontSize=20,leading=28,spaceAfter=18,textColor=colors.HexColor('#16394B'))
small=ParagraphStyle('small',parent=body,fontSize=8.9,leading=13.5,spaceAfter=0)
code=ParagraphStyle('code',parent=body,fontSize=8.4,leading=13.5,backColor=colors.HexColor('#EDF2F5'),borderPadding=7,spaceAfter=13)
W=A4[0]-92
def p(t,style=body):return Paragraph(escape(t),style)
story=[]
for pi,pg in enumerate(text.split('---page---')):
    if pi:story.append(PageBreak())
    lines=pg.strip().splitlines();i=0
    while i<len(lines):
      line=lines[i].strip()
      if not line:i+=1;continue
      if line.startswith('# '):story.append(p(line[2:],head));i+=1
      elif line.startswith('~~~'):
        b=[];i+=1
        while i<len(lines) and not lines[i].startswith('~~~'):b.append(lines[i]);i+=1
        story.append(Paragraph('<br/>'.join(escape(a) for a in b),code));i+=1
      elif line.startswith('|'):
        rows=[]
        while i<len(lines) and lines[i].strip().startswith('|'):
          r=[s.strip() for s in lines[i].strip().strip('|').split('|')];i+=1
          if not all(re.fullmatch(r'[-: ]+',v) for v in r):rows.append(r)
        n=len(rows[0]);ww=[W/n]*n
        if n==3:ww=[W*.28,W*.32,W*.40]
        t=Table([[p(c,small) for c in r] for r in rows],colWidths=ww,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E5EEF2')),('LINEBELOW',(0,0),(-1,0),.7,colors.HexColor('#00868C')),('LINEBELOW',(0,1),(-1,-1),.3,colors.HexColor('#D4DEE3')),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]));story.extend([t,Spacer(1,10)])
      elif line.startswith('!['):
        rel=re.search(r'\]\((.+)\)',line).group(1);im=Image(str(OUT/rel));ratio=im.imageHeight/im.imageWidth;im.drawHeight=min(W*ratio,270);im.drawWidth=im.drawHeight/ratio;story.extend([im,Spacer(1,11)]);i+=1
      else:
        b=[line];i+=1
        while i<len(lines) and lines[i].strip() and not lines[i].startswith(('#','|','~~~','![')):b.append(lines[i]);i+=1
        story.append(p(' '.join(b)))
def chrome(c,d):
    c.setFont('CN',8);c.setFillColor(colors.HexColor('#617683'));c.drawString(46,A4[1]-28,'OpenDPD / 从零理解到亲手复现 / 2026.09.24');c.drawString(46,23,'真实数据训练 · 软件仿真评价 · 记录失败与复现边界');c.drawRightString(A4[0]-46,23,str(d.page))
doc=SimpleDocTemplate(str(OUT/'OpenDPD实验报告与学习指南.pdf'),pagesize=A4,leftMargin=46,rightMargin=46,topMargin=54,bottomMargin=43,title='OpenDPD从零理解到亲手复现实验',author='课程实验记录')
doc.build(story,onFirstPage=chrome,onLaterPages=chrome)
print('Created report PDF and full tutorial Markdown')
