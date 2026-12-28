"""An indexed Chinese review sheet followed by vector plots from KiCad."""
from pathlib import Path
import sys,fitz,json,math,itertools
from parts import ROOT,HW,REPORT
sys.path.insert(0,str(ROOT/'tools'))
from pdftext import *
from checknet import CFG
from nets import allboards

if not __debug__:
    raise RuntimeError("Verification requires assertions. Remove -O and PYTHONOPTIMIZE.")

PLOTS=HW/'plots'
FRONT=ROOT/'build/eda/cover.pdf'
OUTPUT=PLOTS/'C18_三板原理图与断电审查.pdf'
bms=[
    ('B1','拾取车主控',['主控与启动','逻辑供电','急停和接触器','电压与通信','执行器信号','编码器与桥','重启锁存']),
    ('B2','四路有刷驱动',['动力与禁能','方向与脉冲选择','前轴电桥','后轴电桥']),
    ('B3','固定发射架主控',['主控与启动','逻辑供电','急停和接触器','电压与通信','执行器信号','供弹与传感','重启锁存'])]
def cover():
    p=Paper(420,297,'C18 | Electrical review')
    p.rect(0,0,420,3,TEAL,0,TEAL)
    p.label(17,15,'ROBOMINI     /     2027      +      ENGINEERING',10,TEAL,'DVB')
    p.label(404,15,'C18     /     KiCad 9.0.2     /     2026.12.27',10,GRAY,'MOB','right')
    p.text(16,32,'电气总图与断电审查',29,DARK,True)
    p.text(245,29,'仅供复核　｜　禁止直接投产、上电或刷入旧固件',15,RUST,True,404)
    p.line(16,39,404,39,DARK,.45)
    p.text(16,49,'01　独立的逻辑支路与动力支路',16,TEAL,True)
    p.text(149,49,'两套装置各用一套独立电源。图中单线表示供电关系，回线分别回到电池负端星点。',11.5,GRAY,limit=402)
    def node(x,y,w,a,b,alert=False):
        col=RUST if alert else DARK
        p.rect(x,y,w,19,col,.27,'#FFF5EE' if alert else LIGHT)
        p.text(x+3,y+7.3,a,12.5,col,True,x+w-1)
        p.text(x+3,y+14.3,b,10.2,GRAY,limit=x+w-1)
    def arrow(pts,c=TEAL,da=None):
        for a,b in zip(pts,pts[1:]):p.line(*a,*b,c,.54,da)
        x,y=pts[-1];x0,y0=pts[-2];arg=math.atan2(y-y0,x-x0)
        for d in [arg+.45,arg-.45]:p.line(x,y,x-2.6*math.cos(d),y-2.6*math.sin(d),c,.52)
    node(16,80,45,'正规 3S 电池','满电 12.6 V')
    node(70,80,64,'就近保险与人工总断路','两条支路一起断开',True)
    arrow([(61,89.5),(70,89.5)])
    p.line(134,89.5,145,89.5,TEAL,.54);p.circle(145,89.5,.86,TEAL,0,TEAL)
    node(156,57,66,'逻辑保险 → J10','反接保护后得到 VB')
    node(236,57,77,'U2 降压 → R21 → U3','5 V 无线，3.3 V 逻辑')
    node(327,57,77,'控制器与监测','断开 K 后保留母线回读')
    arrow([(145,89.5),(145,66.5),(156,66.5)]);arrow([(222,66.5),(236,66.5)]);arrow([(313,66.5),(327,66.5)])
    node(236,86,77,'急停常闭触点 → 线圈','J11.1 → J11.2 → K → J11.3',True)
    node(327,86,77,'独立许可 → Q1','条件齐备后单次脉冲置位 U10')
    arrow([(189,76),(189,95.5),(236,95.5)],RUST)
    arrow([(365.5,76),(365.5,86)])
    arrow([(327,95.5),(313,95.5)],RUST)
    node(156,116,66,'动力保险','独立直流支路')
    node(236,116,77,'K 常开主触点','额定分断能力与反馈待实测',True)
    node(327,116,77,'带保险的动力分配','B2、电调、小舵机和大舵机 BEC')
    arrow([(145,89.5),(145,125.5),(156,125.5)]);arrow([(222,125.5),(236,125.5)]);arrow([(313,125.5),(327,125.5)])
    arrow([(274.5,105),(274.5,116)],RUST,[1.6,1.2])
    p.text(16,112,'急停直接断开线圈，主触点切开动力支路。',11.3,RUST,True,139)
    p.text(16,120,'K 熔焊时须用人工总断路器隔离。',11.3,DARK,limit=139)
    p.text(16,128,'J11.4 仅接受控母线的小保险采样线。',11.3,DARK,limit=139)
    p.text(16,140,'J13 改 XH7。1 为公共激励，3 接急停辅助，5 接钥匙，7 接 K 镜像常闭，2、4、6 接地。旧线束禁用。触点恢复后须重新授权，实物需测。',11,GRAY,limit=404)
    p.line(16,146,404,146,SILVER,.3)
    p.text(16,157,'02　最坏断电时间预算',16,TEAL,True)
    p.text(146,157,'若最新的有效控制即将过期时主循环卡死，必须把各段延迟相加。以下仅为验收要求。',11.5,GRAY,limit=402)
    t=CFG['safety_contract'];x=16;den=388/500
    vals=[t[k] for k in ['frame_to_use_ms','last_fresh_to_inhibit_ms','max_control_gap_ms','watchdog_max_ms','coil_plus_discharge_ms']]
    for i,(v,tt,c) in enumerate(zip(vals+[500-sum(vals)],['帧龄','有效控制期限','','外部监控','释放与放电','余量'],['#264C63','#326A78','#DC7336','#315E95','#077566','#DDECE8'])):
        w=v*den;p.rect(x,164,w,13,c,0,c)
        if i!=2:p.text(x+2.7,172.5,tt+'  '+str(v)+' ms',10.4 if i in (0,5) else 12.5,'#FFFFFF' if i<5 else TEAL,True,x+w)
        else:
            p.line(x+.5*w,177,x+.5*w,181,RUST,.4)
            p.text(x-6,186,'调度 6 ms',9.7,RUST,True)
        x+=w
    p.text(16,196,'436 ms 预算小于规范的 500 ms。还要实测 3S 与 5V 残压、触点熔焊、断电回灌、惯性停转和卡滞。实际堵转不得超过 2 秒。',12,DARK,True,404)
    p.line(16,202,404,202,SILVER,.3)
    p.text(16,213,'03　点击跳到对应的工程页',16,TEAL,True)
    p.text(146,213,'21 张 A3 原理图　／　1,188 个接线端点与源表一致　／　8 组错误接线可通过 ERC，均被网表比对拦截',11.2,GRAY,limit=404)
    links=[];n=1
    for i,(id,name,ls) in enumerate(bms):
        x=16+131*i
        p.line(x,221,x+125,221,DARK,.54)
        p.label(x,231,id,16,TEAL,'MOB')
        p.text(x+15,231,name,14,DARK,True,x+95)
        p.label(x+124,231,'P.%02d  >'%(n+1),11,TEAL,'MOB','right')
        p.text(x,241,'　·　'.join(ls[:3]),11.3,DARK,limit=x+124)
        p.text(x,249,'　·　'.join(ls[3:]),11.3,DARK,limit=x+124)
        p.line(x,255,x+125,255,SILVER,.25)
        links.append((fitz.Rect(x*mm,220*mm,(x+125)*mm,255*mm),n))
        n+=len(ls)+1
    p.text(16,269,'复核重点　　独立核对丝印署名、物料极性、真实封装、接触器和线束。电气规则检查不能证明器件参数、板上布局、机械行程或实物安全。',11.5,DARK,True,404)
    p.text(16,280,'依据　《2027 年机甲杯机器人对抗赛制作规范》第 5 节与比赛规则第 5.7 节。文内 B1、B2、B3 分别指三份独立 KiCad 工程。',10.4,GRAY,limit=390)
    p.label(404,280,'01 / 22',9,GRAY,'MO','right')
    p.save(FRONT)
    return links

def book():
    links=cover()
    toc=[[1,'C18 电气总图与断电审查',1]]
    doc=fitz.open(FRONT)
    for id,name,ls in bms:
        p=fitz.open(PLOTS/(id+'_C18.pdf'))
        assert len(p)==len(ls)+1
        toc.append([1,id+'  '+name,len(doc)+1])
        toc.extend([2,f'{i+1:02d}  {s}',len(doc)+i+2] for i,s in enumerate(ls))
        start=len(doc)
        doc.insert_pdf(p,links=False)
        for i in range(len(ls)):
            col,line=i%2,i//2
            box=fitz.Rect((16+150*col)*1.27*mm,(30+39*line)*1.27*mm,(163+150*col)*1.27*mm,(66+39*line)*1.27*mm)
            doc[start].insert_link({'kind':fitz.LINK_GOTO,'from':box,'page':start+i+1,'to':fitz.Point(0,0)})
            back=fitz.Rect(16*1.27*mm,12*1.27*mm,150*1.27*mm,26*1.27*mm)
            doc[start+i+1].insert_link({'kind':fitz.LINK_GOTO,'from':back,'page':start,'to':fitz.Point(0,0)})
    for box,n in links:
        doc[0].insert_link({'kind':fitz.LINK_GOTO,'from':box,'page':n,'to':fitz.Point(0,0)})
    doc.set_toc(toc)
    doc.set_metadata({'title':'C18 三板原理图与断电审查','author':'ROBOMINI 2027'})
    doc.save(OUTPUT,garbage=4,deflate=True)
    x=fitz.open(OUTPUT)
    assert len(x)==22 and len(x.get_toc())==22
    assert [l['page'] for l in x[0].get_links()]==[1,9,14]
    assert '436 ms' in x[0].get_text()
    for n,count in [(1,7),(9,4),(14,7)]:
        assert {l['page'] for l in x[n].get_links()}==set(range(n+1,n+count+1))
        for j in range(n+1,n+count+1): assert x[j].get_links()[0]['page']==n
    for p in x:
        for l in p.get_links():
            if l['kind']==fitz.LINK_GOTO:assert 0<=l['page']<len(x)
    x[0].get_pixmap().save(str(FRONT.with_suffix('.png')))
    print(OUTPUT.name,len(x),'pages',len(x.get_toc()),'bookmarks',sum(len(p.get_links()) for p in x),'links')
if __name__=='__main__':book()
