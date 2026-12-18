"""Chế độ chơi game: phím/chuột -> điểm chạm (phím giả lập), rồi cả giao diện cài nút với thiết bị giả."""
from harness import *
import game_keys as gk
win.enable_dpi_awareness(); bad=0
def check(n,c,extra=""):
    global bad; print(("PASS " if c else "FAIL ")+n,extra); bad+=not c

# ---- 1. đọc màn hình chính, không nhầm màn hình phụ của scrcpy
out="""  Display: mDisplayId=5\n    init=1x1 cur=2136x3200 app\n  mCurrentFocus=null\n  mImeWindow=null  Display: mDisplayId=0 (organized)
    init=2136x3200 cur=3200x2136 app=3200x2136\n  mCurrentFocus=Window{a93 u0 com.vng.pubgmobile/com.x.Main}\n  Display: mDisplayId=96\n    cur=1x2 a\n  mCurrentFocus=Window{f u0 com.b/c}"""
check("man hinh chinh",gk.parse_focus(out)==("com.vng.pubgmobile",[3200,2136]),gk.parse_focus(out))
check("khong co du lieu",gk.parse_focus("")==("",None))

check("toan man hinh 16:9: bo vien den hai ben",gk.fit(win.Rect(0,0,2560,1440),[3200,2136])==(201,0,2157,1440),gk.fit(win.Rect(0,0,2560,1440),[3200,2136]))
check("may dung tren man ngang",gk.fit(win.Rect(0,0,2560,1440),[2136,3200])==(799,0,961,1440),gk.fit(win.Rect(0,0,2560,1440),[2136,3200]))
check("cua so lech 1 diem do lam tron: giu nguyen",gk.fit(win.Rect(5,6,1689,1127),[3200,2136])==(5,6,1689,1127))
# ---- 2. Player
class Link:
    alive,denied,serial=True,False,"XMPAD"
    def __init__(s,*a): s.log=[]; s.closed=False
    def open(s): return True
    def close(s): s.closed=True; s.alive=False
    def touch(s,a,f,x,y,size): s.log.append((a,f,round(x),round(y)))
K=set(); CUR_=[500,300]
gk.Player.key_state=staticmethod(lambda vk:0x8000 if vk in K else 0)
gk.Player.cursor=staticmethod(lambda:tuple(CUR_))
gk.Player.set_cursor=staticmethod(lambda x,y:CUR_.__setitem__(slice(None),[x,y]))
P,L,T=gk.Player,Link(),[0.0]
lay=[{"type":"move","x":.2,"y":.7,"r":.1},{"type":"look","x":.6,"y":.4,"sens":50},{"type":"tap","vk":32,"x":.9,"y":.6},{"type":"tap","vk":1,"x":.8,"y":.5}]
p=P(L,lay,[2000,1000],win.Rect(0,0,1000,500),1); p.prepare()
def run(n=1):
    for _ in range(n): T[0]+=.004; p.tick(T[0])
K|={gk.W,32}; run(30)
check("hai ngon cung luc",{P.MOVE_FINGER,P.FIRST_TAP}<=set(p.fingers) and (0,P.FIRST_TAP,1800,600) in L.log)
check("can day len het co",p.fingers[P.MOVE_FINGER]==(400,500),p.fingers[P.MOVE_FINGER])
K.add(gk.D); run(30); x,y=p.fingers[P.MOVE_FINGER]; check("di cheo: khong ra ngoai vong",abs(((x-400)**2+(y-700)**2)**.5-200)<3)
K.clear(); run(12); check("tha phim: nhac het ngon",not p.fingers and L.log[-1][0]==gk.UP)
K.add(1); run(); check("chuot trai = nut Ban",(0,P.FIRST_TAP+1,1600,500) in L.log); K.clear(); run(12)
L.log.clear(); CUR_[0]+=20; run(2); check("re chuot: cham giua vung roi keo 40 diem",L.log==[(0,2,1200,400),(2,2,1240,400)],L.log)
check("con tro ve giua",CUR_==[500,250])
for _ in range(20): CUR_[0]+=20; run()
check("het cho keo: nhac len dat lai",sum(a==gk.UP for a,f,*_ in L.log)>=1 and max(x for _,_,x,_ in L.log)<=1200+320+41)
run(60); check("dung chuot: nhac ngon",not p.fingers)
K.add(gk.VK_MORE); run(9); K.clear(); run(); check("phim = tang mot nac moi lan bam",lay[1]["sens"]==55,lay[1]["sens"])
lay[1]["sens"]=100; L.log.clear(); CUR_[0]+=20; run(2); check("do nhay gap doi: keo gap doi",L.log==[(0,2,1200,400),(2,2,1280,400)],L.log); run(60)
for _ in range(60): K.add(gk.VK_LESS); run(); K.clear(); run()
check("giam het co thi dung o muc thap nhat",lay[1]["sens"]==gk.SENS_MIN); L.log.clear(); run(60)
for _ in range(25): CUR_[0]+=1; run()
check("do nhay thap: re cham van xoay",L.log[-1][2]==1201,L.log[-1]); run(60)
K.add(gk.VK_CURSOR); run(3); K.clear(); run(); check("Ctrl hien con tro",p.free)
L.log.clear(); CUR_[:]=[100,50]; K.add(1); run(); check("bam tai con tro",L.log==[(0,3,200,100)],L.log); K.clear(); run()
# nút balo: bấm thì hiện chuột, bấm lại thì khoá
m=P(L,lay+[{"type":"tap","vk":9,"x":.1,"y":.9,"name":"Balo"},{"type":"tap","vk":77,"x":.5,"y":.1,"name":"X","menu":True},{"type":"tap","vk":66,"x":.5,"y":.5,"name":"Bản đồ","menu":False}],[2000,1000],win.Rect(0,0,1000,500),1); m.free=False; m.prepare()
p,old=m,p; tap=lambda vk,n=12:(K.add(vk),run(n),K.discard(vk),run(12)); L.log.clear()
tap(9,40); check("Tab: cham balo mot lan, hien chuot",m.free and m.opened and [a for a in L.log if a[1]>=10]==[(0,P.FIRST_TAP+2,200,900),(1,P.FIRST_TAP+2,200,900)],L.log)
tap(9); check("Tab lan nua: khoa chuot",not m.free and not m.opened)
tap(9); tap(77); check("dang mo balo bam ban do: van hien chuot",m.free); tap(77); check("bam lai: khoa",not m.free); tap(9); tap(77); tap(9); check("dong bang phim dau tien: cung khoa",not m.free); tap(66); check("nut da tat tu hien chuot: khong doi",not m.free)
tap(gk.VK_CURSOR,3); tap(9); check("tu bam Ctrl hien chuot roi thi Tab khong khoa",m.free and not m.opened); tap(gk.VK_CURSOR,3)
L.log.clear(); K.add(1); run(3); K.add(9); run(3); check("dang giu ban ma mo balo: nha nut ban, khong cham nham",not {P.FIRST_TAP+1,P.CURSOR_FINGER}&set(m.fingers),m.fingers); K.clear(); run(12)
K.add(1); run(3); check("bam chuot trong balo van an",P.CURSOR_FINGER in m.fingers); K.add(9); run(3); check("dang keo do ma dong balo: khong ban",not m.free and P.FIRST_TAP+1 not in m.fingers); K.clear(); run(12)
K.add(1); run(3); check("bam lai thi ban binh thuong",P.FIRST_TAP+1 in m.fingers); K.clear(); run(12); p=old
# ---- lăn chuột: một PUBG giả có nút "Điều chỉnh" và thanh x3..x6 (hình 1600x1068, máy 3200x2136)
class Scope(Link):
    aiming,opened,knob,held=True,False,860,None
    def touch(s,a,f,x,y,size):
        s.log.append((a,f,round(x),round(y))); y/=2
        if f!=P.ZOOM_FINGER or not s.aiming: return
        if a==gk.DOWN: s.held="knob" if s.opened and abs(y-s.knob)<15 else "button" if abs(y-714.5)<15 else None
        elif a==gk.MOVE and s.held=="knob": s.knob=max(803,min(943,y))
        elif a==gk.UP: s.opened^=s.held=="button"; s.held=None
    def grab(s,x,y,w,h):
        o=bytearray(b"\x46\x50\x50\0"*(w*h))
        for r in range(h):
            for c in range(w):
                if s.aiming and s.opened and (y+r-100-s.knob)**2+(x+c-50-451)**2<=15**2: o[(r*w+c)*4:(r*w+c)*4+3]=b"\xf5\xf5\xf5"
        return bytes(o)
G=Scope(); zl=lay[:2]+[dict(gk.ZOOM),{"type":"tap","vk":9,"x":.1,"y":.9,"name":"Balo"},{"type":"tap","vk":77,"x":.5,"y":.1,"name":"Bản đồ"}]
z=P(G,zl,[3200,2136],win.Rect(50,100,1600,1068),1); z.grab=G.grab; z.free=False; z.prepare(); old,p=p,z
z.wheel.append(1); run(120); check("lan len: mo thanh phong to roi keo cham len mot nac",G.opened and abs(G.knob-(860-25.6))<2 and not z.fingers,(G.opened,G.knob,z.fingers))
n=sum(a==gk.DOWN for a,*_ in G.log); z.wheel.append(1); run(10); z.wheel.append(1); run(100); check("lan tiep: khong bam lai nut, cong don hai nac",G.opened and G.knob==803 and sum(a==gk.DOWN for a,*_ in G.log)==n+1,(G.knob,G.log[-3:]))
for _ in range(9): z.wheel.append(-1); run(8)
run(100); check("lan xuong het co: dung o x3",G.knob==943 and not z.fingers,G.knob)
G.aiming=False; G.log.clear(); z.wheel.append(1); run(250); check("khong ngam: cham nut mot lan roi thoi",[a for a,*_ in G.log]==[gk.DOWN,gk.UP] and not z.turns,G.log)
G.aiming,G.opened=True,False; z.wheel.append(1); run(60); z.wheel.append(1); K.add(1); CUR_[0]+=9; run(3); check("vua lan vua ban, vua xoay duoc",{P.ZOOM_FINGER,P.LOOK_FINGER}<=set(z.fingers),z.fingers); K.clear(); run(150)
tap(77); G.log.clear(); CUR_[:]=[850,634]; z.wheel.append(1); run(8); a,b=z.fingers[5],z.fingers[6]; check("mo ban do, lan len: hai ngon mo ra quanh con tro",a[0]==b[0]==1600 and abs(a[1]+b[1]-2136)<1 and b[1]-a[1]>180,(a,b))
z.wheel.append(4); run(60); check("het co thi nhac ngon",not z.fingers and G.log[-1][0]==gk.UP and not z.pinch)
G.log.clear(); CUR_[:]=[850,110]; z.wheel.append(-2); run(60); ys=[y for *_,y in G.log]; check("lan xuong: hai ngon chum lai, khong ra ngoai man",min(ys)>=0 and abs((G.log[-1][3]-G.log[-2][3])-427*.64*2)<12 and not z.fingers,(G.log[:2],G.log[-2:]))
z.wheel.append(1); run(3); K.add(1); run(3); check("bam chuot giua chung: thoi phong to",set(z.fingers)=={P.CURSOR_FINGER},z.fingers); K.clear(); run(20); tap(77)
tap(77); G.log.clear(); CUR_[:]=[20,634]; z.wheel.append(1); run(30); check("con tro ngoai hinh: khong lam gi",not G.log,G.log); CUR_[:]=[850,634]; tap(77)
tap(9); G.log.clear(); z.wheel.append(2); run(60); check("trong balo: lan khong keo nham do",not G.log,G.log); tap(9); check("khong con ngon nao",not z.fingers,z.fingers); p=old
# ---- phím F nhận bằng hình: hình giả 24x24, mỗi biểu tượng một dạng nét, nền đổi được
def pic(kind,bg=70):
    o=bytearray(bytes([bg,bg,bg,0])*576)
    for j in range(24):
        for i in range(24):
            if {"cua":8<i<15 and 4<j<20 and not(10<i<13 and 8<j<16),"xe":9<j<16 and 3<i<21 and (i//3)%2,"ra":abs(i-j)<3 or abs(23-i-j)<3}.get(kind): o[(j*24+i)*4:(j*24+i)*4+3]=b"\xe6\xe6\xe6"
    return bytes(o)
ic=lambda kind,x,**k:{"type":"tap","vk":70,"x":x,"y":.5,"icon":gk.icon_feature(pic(kind)),"shots":1,**k}
fl=lay[:2]+[{"type":"tap","vk":70,"x":.7,"y":.5,"name":"Nhặt"},ic("cua",.5),ic("xe",.6),{"type":"tap","vk":32,"x":.9,"y":.6},dict(gk.EYE),ic("ra",.3,car=True),{"type":"tap","vk":gk.W,"x":.9,"y":.9,"car":True},{"type":"tap","vk":gk.S,"x":.9,"y":.95,"car":True}]
seen={}; f=P(L,fl,[2000,1000],win.Rect(0,0,1000,500),1); f.grab=lambda x,y,w,h,size:pic(seen.get(round((x+w/2)/100)),seen.get("bg",70)); f.free=False; f.prepare(); p=f_car=f
at=lambda:[(x,y) for a,n,x,y in L.log if a==0 and n>=10]
def F_(): L.log.clear(); tap(70); return at()
check("F khong thay gi: nhat do",F_()==[(1400,500)],L.log); seen[5]="cua"; check("F thay cua: mo cua",F_()==[(1000,500)],L.log)
seen["bg"]=150; check("nen sang hon van nhan ra",F_()==[(1000,500)],L.log); seen["bg"]=70; seen.pop(5); seen[6]="cua"; check("bieu tuong khac o cho nut len xe: khong nham",F_()==[(1400,500)],L.log)
seen[6]="xe"; check("F thay xe: len xe",F_()==[(1200,500)],L.log); L.log.clear(); K.add(70); run(60); check("giu F: chi cham mot nut",at()==[(1200,500)],L.log)
f.want_car=True; run(3); check("vua len xe ma con giu F: khong bam luon nut xuong xe",f.car and at()==[(1200,500)] and not f.fingers,L.log); K.clear(); run(3); check("F khi lai xe: xuong xe",F_()==[(600,500)],L.log)
L.log.clear(); K.add(gk.W); run(5); check("W khi lai xe: nut ga, khong keo can",at()==[(1800,900)] and P.MOVE_FINGER not in f.fingers,L.log); K.add(gk.VK_CAR); run(3); check("F7: ve di bo, W dang giu chay tiep bang can",not f.car and set(f.fingers)=={P.MOVE_FINGER},f.fingers); K.clear(); run(12)
L.log.clear(); tap(32); check("nut khong co ban lai xe: dung chung",at()==[(1800,600)]); f._car_seen(True); run(); check("thay bieu tuong lai xe: tu doi",f.car); tap(gk.VK_CAR); f._car_seen(True); run(); check("F7 sua tay: khong bi doi lai",not f.car); f._car_seen(False); run(); f._car_seen(True); run(); check("xuong roi len lai: tu doi tiep",f.car); f._switch_car(False)
L.log.clear(); CUR_[:]=list(f._mid); K.add(4); run(2); CUR_[0]+=20; run(); e1=dict(f.fingers); check("giu chuot giua: ngon o nut con mat di theo chuot",f.eye in e1 and P.LOOK_FINGER not in e1 and abs(e1[f.eye][0]-1734-40*lay[1]["sens"]/50)<1,e1)
K.clear(); run(12); CUR_[0]+=20; run(); check("tha ra: xoay binh thuong",not f.eye and P.LOOK_FINGER in f.fingers,f.fingers); run(60); K.add(4); run(2); f._show_cursor(True); run(2); check("hien con tro giua chung: nhac ngon nhin quanh",not f.fingers and f.eye is None,f.fingers); K.clear(); run(3); p=old
# ---- độ nhạy khi ngắm
import math
import random; rnd=random.Random(3)
def ring_pic(on,ox=0,oy=0,leaf=False):
    o=bytearray(b"\x50\x50\x50\0"*2304)
    for j in range(48):
        for i in range(48):
            k=(j*48+i)*4
            if leaf and rnd.random()<.4: o[k:k+3]=b"\x40\x90\x90"
            if abs(math.hypot(i-24-ox,j-24-oy)-12)<1.3: o[k:k+3]=b"\x50\xb0\xb0" if on else b"\xd0\xd0\xd0"
    return bytes(o)
check("nut Ngam vang = dang ngam, ke ca dat lech",min(gk.aim_ring(ring_pic(True,*o)) for o in ((0,0),(3,-3),(-2,3)))>=gk.AIM_MIN); check("nut Ngam trang, hoac nen la cay vang: khong phai ngam",max(gk.aim_ring(ring_pic(False)),gk.aim_ring(ring_pic(False,leaf=True)))<gk.AIM_MIN,(gk.aim_ring(ring_pic(False)),gk.aim_ring(ring_pic(False,leaf=True))))
al_=[{"type":"look","x":.6,"y":.4,"sens":50,"aim":100},{"type":"tap","vk":2,"x":.9,"y":.5,"name":"Ngắm"}]; f=P(L,al_,[2000,1000],win.Rect(0,0,1000,500),1); gold=[False]; f.grab=lambda *a:ring_pic(gold[0]); f.free=False; f.prepare(); keepp,p=p,f
def go(): L.log.clear(); run(60); CUR_[0]+=10; run(2); return L.log[-1][2]-1200
n0=go(); f.scoped=True; n1=go(); check("ngam thi dung do nhay rieng",(n0,n1)==(20,40),(n0,n1)); K.add(gk.VK_LESS); run(); K.clear(); run(); check("bam - luc ngam: chi doi so luc ngam",(al_[0]["sens"],al_[0]["aim"])==(50,90),al_[0])
f.scoped=False; K.add(gk.VK_LESS); run(); K.clear(); run(); check("bam - luc khong ngam: chi doi so thuong",(al_[0]["sens"],al_[0]["aim"])==(45,90),al_[0]); K.add(2); run(2); check("dang giu phim Ngam: cung la ngam",f.aiming and f.sens==90); K.clear(); run(12); check("tha ra",not f.aiming); al_[0].pop("aim"); f.scoped=True; check("chua dat rieng: dung chung",f.sens==45)
import threading
f.scoped=False; th=threading.Thread(target=f._watch_aim,daemon=True); th.start(); gold[0]=True; t0=time.time()
while not f.scoped and time.time()-t0<2: time.sleep(.01)
on_=f.scoped; gold[0]=False; t0=time.time()
while f.scoped and time.time()-t0<2: time.sleep(.01)
check("luong soi nut Ngam: bat, tat theo hinh",on_ and not f.scoped); f.stop.set(); th.join(2); p=keepp; f=next(x for x in [f_car])
low_={"type":"look","x":.7035,"y":.9652,"sens":3}; gk.tidy_look(low_); f2=P(L,[low_],[2000,1000],win.Rect(0,0,1000,500),1); f2.free=False; f2.prepare(); p=f2; L.log.clear(); CUR_[:]=list(f2._mid); run(2)
for _ in range(600): CUR_[1]+=10; run()
went=sum(b[3]-a[3] for a,b in zip(L.log,L.log[1:]) if b[0]!=0); check("nut xoay tung nam sat day: keo xuong mai khong bi dung",abs(went-6000*2*3/50)<40,went); p=keepp
def until(want,t=3):
    end=time.time()+t
    while time.time()<end and f.want_car is not want: time.sleep(.02)
    return f.want_car is want
f.seen_car,f.want_car,f.free=False,None,False; seen[3]="ra"; f.stop.clear(); th=threading.Thread(target=f._watch,daemon=True); th.start(); w1=until(True); f.want_car=None; seen.pop(3); t0=time.time(); w2=until(False); gone=time.time()-t0; f.stop.set(); th.join(2)
check("luong soi hinh: thay nut xuong xe thi len xe, mat han moi xuong",w1 and w2 and gone>.5 and not th.is_alive(),(w1,w2,round(gone,2)))
two=ic("cua",.5); gk.add_shot(two,gk.icon_feature(pic("cua",150))); check("gop hai mau",two["shots"]==2 and gk.likeness(two["icon"],gk.icon_feature(pic("cua",110)))>.9); check("nen phang: khong du net de lam mau",gk.icon_strength(gk.icon_feature(pic(None)))<gk.ICON_MIN)
check("do nhay thap: tung nua so",(gk.step_sens(5,1),gk.step_sens(5,-1),gk.step_sens(10,-1),gk.step_sens(10,1),gk.step_sens(1,-1),gk.sens_text(4.5))==(5.5,4.5,9.5,11,1,"4,5"))
check("W chi gan duoc cho nut lai xe",gk.allowed(gk.W,{"car":True}) and not gk.allowed(gk.W,{}) and not gk.allowed(gk.VK_CAR,{"car":True}))
K.add(32); q=P(L,lay,[2000,1000],win.Rect(0,0,1000,500),1); q.prepare(); q.tick(1); check("phim giu tu truoc khong bi bam",not q.fingers); K.clear()
K.add(gk.VK_F8); run(); check("F8 dung choi",p.stop.is_set()); K.clear()

# ---- 3. giao diện
import mirror_app as ma, game_ui
gk.TouchLink=Link; FOC="mDisplayId=0 \n cur=3200x2136\n mCurrentFocus=Window{a u0 com.vng.pubgmobile/x}"
shell0=FakeAdb.run
def run_(self,*a,serial=None,timeout=15): return (0,FOC) if a[0]=="shell" and a[1]==gk.FOCUS else shell0(self,*a,serial=serial,timeout=timeout)
FakeAdb.run=run_; FakeAdb.state["XMPAD"]="device"
app=ma.App(me.Engine(store("game.json"))); R=app.root; e=app.engine; d=e.devs["xiaomipad"]
R.report_callback_exception=lambda *x:(__import__("traceback").print_exception(*x),check("loi giao dien",False))
def pump(f=None,t=10):
    end=time.time()+t
    while time.time()<end:
        R.update(); time.sleep(.005)
        if f and f(): return True
    return False
pump(lambda:e.adb and d.links); e.connect(d); pump(lambda:d.state==me.READY); e.start_mirror(d); pump(lambda:"xiaomipad" in app.bars); pump(t=1.2)
b=app.bars["xiaomipad"]; check("mac dinh tat",b.game is None)
def shot(name):
    if os.environ.get("SHOT"):  # thư mục chứa shot.py, chỉ dùng khi cần xem giao diện
        sys.path.insert(0,os.environ["SHOT"]); import shot as sh
        pump(t=.4); sh.compose(None,g.setup.hwnd,g.panel.hwnd if g.hint else 0,os.path.join(OUT,name),float(g.setup.attributes("-alpha")))
b._game(); g=b.game; check("bat: vao man cai nut",pump(lambda:g.state=="edit",5) and g.package=="com.vng.pubgmobile"); pump(t=.4)
s=g.setup; r=s.rect; c=win.client_rect(d.hwnd); check("lop phu trung khit hinh",win.frame_rect(s.hwnd)[:]==c[:],(win.frame_rect(s.hwnd),c)); shot("g1.png")
check("chua sua thi chua luu",d.cfg["games"]=={})
class E: pass
def ev(x,y,**k): o=E(); o.x,o.y=int(x),int(y); o.__dict__.update(k); return o
space=next(i for i in g.layout if i.get("vk")==32); x0,y0=space["x"]*r.w,space["y"]*r.h
s._press(ev(x0,y0)); s._motion(ev(x0-100,y0-50)); s._release(ev(x0-100,y0-50)); check("keo nut",abs(space["x"]*r.w-(x0-100))<2 and d.cfg["games"]["com.vng.pubgmobile"])
n=len(g.layout); g.add_tap(); shot("g2.png"); check("them nut, cho phim",len(g.layout)==n+1 and s.waiting)
s._key(ev(0,0,keycode=gk.W)); s._key(ev(0,0,keycode=17)); check("phim dung rieng bi tu choi (W, Ctrl)",s.waiting and g.hint=="reserved")
s._key(ev(0,0,keycode=32)); check("gan Space, nut cu nha phim",g.layout[-1]["vk"]==32 and space["vk"]==0 and not s.waiting)
it=g.layout[-1]; s._press(ev(it["x"]*r.w,it["y"]*r.h)); s._release(ev(0,0)); s._press(ev(it["x"]*r.w,it["y"]*r.h)); check("gan chuot trai",it["vk"]==1 and not s.waiting)
pk=next(i for i in g.layout if i.get("name")=="Nhặt"); g.add_tap(); nw=g.layout[-1]; s.assign(70); check("gan trung phim: nut cu mat phim",pk["vk"]==0 and nw["vk"]==70)
nw["x"],nw["y"]=.3,.3; s.select(nw); g.set_icon(True); check("cho phang: khong nhan mau",g.hint=="flat" and not nw.get("icon"),g.hint); nw["x"],nw["y"]=.5,.5; g.set_icon(True); check("chup mau tu cua so chieu, hai nut chung phim F",g.hint=="shot" and len(nw["icon"])==576 and pk["vk"]==nw["vk"]==70,(g.hint,gk.icon_strength(nw.get("icon",[0])))); shot("g10.png")
g.set_icon(True); check("chup them mau",nw["shots"]==2 and any(i.get("shots")==2 for i in d.cfg["games"]["com.vng.pubgmobile"])); g.set_eye(True); check("bat nhin quanh",nw["eye"]); g.set_eye(False)
g.set_icon(False); check("bo mau: khong con chung phim",not nw.get("icon") and nw["vk"]==0 and pk["vk"]==70); g.remove(nw)
g.flip_page(); check("trang lai xe: co san nut",len(g.page())==13 and all(i["car"] for i in g.page())); shot("g11.png"); g.add_tap(); nw=g.layout[-1]; s.assign(67); check("them nut lai xe: khong lay phim cua nut di bo",nw["car"] and any(i["vk"]==67 and not i.get("car") for i in g.layout if i["type"]=="tap")); s.select(nw,True); s.assign(gk.W); check("gan W cho nut lai xe",nw["vk"]==gk.W); g.remove(nw); next(i for i in g.page() if i["name"]=="Ga")["vk"]=gk.W; g.flip_page(); check("ve trang di bo",not g.car and not any(i.get("car") for i in g.page()))
zo=g._item("zoom"); s.select(zo); shot("g9.png"); g.remove(zo); check("nut lan chuot: co san, khong xoa nham",zo in g.layout and g.hint=="zoom")
s.select(it,True); check("chon nut: hien cong tac",g.panel.menu.winfo_manager()=="pack" and not g.panel.menu.on); g.panel.menu.command(True); check("bat cong tac: da luu, van cho phim",it["menu"] and g.panel.menu.on and s.waiting and any(i.get("menu") for i in d.cfg["games"]["com.vng.pubgmobile"])); shot("g8.png")
s.select(next(i for i in g.layout if i.get("name")=="Balo")); check("Balo bat san",g.panel.menu.on); s.select(None); check("khong chon nut: an cong tac",not g.panel.menu.winfo_manager())
s.select(it); bx,by=s._badge(it); s._press(ev(bx,by)); check("nut x xoa",it not in g.layout)
g.toggle_item("look"); check("bo xoay chuot",not g._item("look")); g.toggle_item("look"); check("them lai",bool(g._item("look")))
look=lambda:g._item("look")["sens"]; saved=lambda:next(i for i in d.cfg["games"]["com.vng.pubgmobile"] if i["type"]=="look")["sens"]
sl=g.panel.slider; sl._drag(ev(sl.pad+(sl.w-2*sl.pad)*.4,5)); sl.dragging=False; check("keo thanh do nhay: 80, da luu",look()==saved()==80 and g.panel.number.get()=="80",look()); shot("g2b.png")
s._wheel(ev(g._item("look")["x"]*r.w,g._item("look")["y"]*r.h,delta=120)); check("lan chuot tren vung xoay",look()==88 and g.panel.number.get()=="88" and sl.value==44)
nb=g.panel.number; put=lambda t:(nb.delete(0,"end"),nb.insert(0,t))
put("37"); g.panel.commit(); check("go so 37: nhan, luu, thanh truot theo",look()==saved()==37 and sl.value==18)
put("12a"); check("chi nhan chu so",nb.get()==""); put("1234"); check("toi da 3 chu so",nb.get()=="")
g.panel.commit(); check("o trong: giu so cu",look()==37 and nb.get()=="37")
put("999"); g.panel.commit(); hi=look(); put("1"); g.panel.commit(); check("ngoai thang: ve muc gan nhat",(hi,look(),nb.get())==(200,1,"1"),(hi,look()))
am=g.panel.aim.number; check("do nhay ngam chua dat: theo so thuong",am.get()==nb.get(),(am.get(),nb.get())); am.delete(0,"end"); am.insert(0,"7,5"); g.panel.commit(); check("go do nhay khi ngam",g._item("look")["aim"]==7.5 and look()!=7.5 and nb.get()==gk.sens_text(look())); lk_=g._item("look"); ox_=lk_["x"],lk_["y"]; s._press(ev(lk_["x"]*r.w,lk_["y"]*r.h)); s._motion(ev(lk_["x"]*r.w,r.h)); s._release(ev(0,0)); check("keo nut xoay xuong day: dung lai de ca vung nam trong hinh",lk_["y"]+gk.LOOK_RANGE[1]<1,lk_["y"]); lk_["x"],lk_["y"]=ox_; g.save(); s.draw()
put("45"); btn=[w for w in g.panel.sens.winfo_children() if isinstance(w,game_ui.ui.Button)]; btn[1]._run(); check("go 45 roi bam +: 46",look()==saved()==46 and nb.get()=="46")
btn[0]._run(); check("bam -: 45",look()==45); put("4,5"); g.panel.commit(); check("go 4,5",look()==saved()==4.5 and nb.get()=="4,5",look()); btn[1]._run(); check("muc thap bam +: them nua so",look()==5 and nb.get()=="5",look()); put("45"); g.panel.commit(); shot("g5.png")
put("70"); s._press(ev(5,r.h-5)); check("go so roi bam ra ngoai: van nhan",look()==70)
g.panel.sens._type(None); typed=pump(lambda:win.foreground_window()==g.panel.hwnd and R.focus_get()==nb,2); print("(o so nhan ban phim that:",typed,")")
if typed:
    shot("g6.png"); pump(t=.1); check("bam vao o: boi den so cu",nb.selection_present())
    put("61"); nb.event_generate("<Return>"); pump(t=.3); check("Enter: nhan so, tra ban phim ve lop phu",look()==61 and R.focus_get()==s.cv)
put("61"); g.panel.commit(); g.toggle_item("look"); g.toggle_item("look"); check("bo roi them lai xoay chuot: giu do nhay",look()==61,look())
put("88")
if not pump(lambda:win.foreground_window()==s.hwnd,2):
    print("(Windows khong dua lop phu len truoc vi dang dung cua so khac: gia lap phan nay)"); gk.Player.active=staticmethod(lambda h:True)
g.play(); check("vao choi ngay sau khi go so: nhan 88",g.state=="play" and g.player.free and g.player.look["sens"]==88); shot("g3.png"); CUR_[:]=[g.player.rect.x+400,g.player.rect.y+500]; s._wheel(type("E",(),{"delta":240})()); pump(t=.1); check("lan chuot khi choi: toi luong choi",g.player.pinch or {5,6}&{f for _,f,*_ in g.link.log},g.link.log[-4:]); pump(t=.2)
K.add(49); pump(t=.1); K.clear(); pump(t=.1); check("phim 1 cham vao may",any(a==0 for a,*_ in g.link.log),g.link.log[:2])
K.add(gk.VK_CURSOR); pump(t=.1); K.clear(); pump(t=.1); check("khoa chuot: an con tro",s.cv["cursor"]=="none")
mk=g.marks; txt=lambda:{mk.cv.itemcget(i,"text") for i in mk.cv.find_all() if mk.cv.type(i)=="text"}; inside=lambda:all(b[0]>=0 and b[1]>=0 and b[2]<=s.rect.w+1 and b[3]<=s.rect.h+1 for b in map(mk.cv.bbox,mk.cv.find_all()))
check("hien phim tren hinh, dung cho, khong nhan chuot",mk.winfo_viewable() and {"W","F","Tab","Chuột giữa"}<=txt() and inside() and win.frame_rect(mk.hwnd)[:]==s.rect[:] and win.user32.GetWindowLongPtrW(mk.hwnd,-20)&0x20,(txt(),win.frame_rect(mk.hwnd)))
if os.environ.get("SHOT"): shot("g12.png"); sh=sys.modules["shot"]; sh.compose(None,mk.hwnd,0,os.path.join(OUT,"g13.png"),1)
import ctypes, ctypes.wintypes as wt
key,al,fl_=wt.DWORD(),wt.BYTE(),wt.DWORD(); win.user32.GetLayeredWindowAttributes(wt.HWND(mk.hwnd),ctypes.byref(key),ctypes.byref(al),ctypes.byref(fl_)); px_=lambda:win.grab(s.rect.x+s.rect.w//3,s.rect.y+s.rect.h//3,1,1)[:3]; on_=px_(); g.set_marks(False); pump(t=.3); off_=px_(); g.set_marks(True); pump(t=.3)
check("lop chu khong lam toi hinh",key.value==0x010101 and fl_.value==3 and on_==off_,(hex(key.value),al.value,fl_.value,on_,off_))
K.add(gk.VK_CAR); pump(t=.1); K.clear(); pump(t=.15); check("F7 khi choi: doi nhan, bao dang lai xe",g.player.car and g.hint=="ride" and g.riding,g.hint); K.add(gk.VK_CAR); pump(t=.1); K.clear(); pump(t=.15); check("F7 lan nua",not g.player.car and g.hint=="walk")
low=next(i for i in g.player.taps if i["vk"]==70 and not i.get("car")); near={"type":"tap","vk":71,"x":low["x"],"y":low["y"]+g.setup.r*1.3/s.rect.h,"icon":[0]*576}; keep=g.player.taps,g.player.keys
def spot(): mk.draw(); t=next(i for i in mk.cv.find_all() if mk.cv.type(i)=="text" and mk.cv.itemcget(i,"text")=="F"); return mk.cv.coords(t)[1]-low["y"]*s.rect.h
a_=spot(); g.player.taps=keep[0]+[near]; b_=spot(); g.player.taps=keep[0]; mk.draw(); check("chu tranh o soi bieu tuong cua nut ben canh",a_>0>b_,(a_,b_))
g.set_marks(False); pump(t=.1); check("tat hien phim",not mk.winfo_viewable() and d.cfg["marks"] is False); g.set_marks(True); pump(t=.1)
K.add(gk.VK_LESS); pump(t=.1); K.clear(); pump(t=.1); check("dang choi bam -: giam, luu, bao so",look()==saved()==79 and g.state=="play" and "79" in g.panel.text["text"] and not g.panel.sens.winfo_ismapped(),look()); shot("g4.png")
check("dong bao tu an",pump(lambda:g.hint is None,3))
K.add(gk.VK_F8); pump(lambda:g.state=="edit",2); K.clear(); check("F8 ve cai nut",g.state=="edit" and s.cv["cursor"]=="arrow")
# toàn màn hình: nút bám theo hình, không theo viền đen
toggle=lambda:open(os.path.join(OUT,"rotate_full"),"w").close()
scr=win.monitor_rects(d.hwnd)[0]; r0,w0=s.r,s.rect.w; old=[dict(i) for i in g.layout]; toggle()
check("toan man hinh: lop phu trung phan co hinh",pump(lambda:win.client_rect(d.hwnd)[:]==scr[:] and win.frame_rect(s.hwnd)[:]==gk.fit(scr,[3200,2136])[:],4),(win.frame_rect(s.hwnd),scr)); pump(t=.3)
check("nut to theo hinh",abs(s.r/r0-s.rect.w/w0)<.05 and g.layout==old,(r0,s.r,w0,s.rect.w)); shot("g7.png")
bt=next(i for i in g.layout if i.get("vk")==49); g.play(); pump(t=.2); pl=g.player; check("dang choi dung vung hinh",pl and pl.rect==s.rect and g.state=="play")
g.link.log.clear(); CUR_[:]=[s.rect.x+s.rect.w//2,s.rect.y+s.rect.h//2]; pl.free=True; K.add(1); pump(t=.1); K.clear(); pump(t=.1); check("bam giua hinh = giua man may",any(a==0 and abs(x-1600)<3 and abs(y-1068)<3 for a,f,x,y in g.link.log),g.link.log[:1])
pump(t=2.6); check("hoi may deu dan khong lam dung game",g.player is pl and g.state=="play")
check("nho dang toan man hinh",pump(lambda:d.cfg["fullscreen"],4))
hw=d.hwnd; e.update(d,quality="balanced"); check("mo lai cua so chieu: van toan man hinh",pump(lambda:d.hwnd and d.hwnd!=hw and "xiaomipad" in app.bars and win.is_fullscreen(d.hwnd),15) and "--fullscreen" in real.last,d.hwnd)
b=app.bars["xiaomipad"]; b._game(); g=b.game; pump(lambda:g.state=="edit",5); s=g.setup; pump(t=.5)
FOC=FOC.replace("3200x2136","2136x3200"); check("xoay may khi toan man hinh: lop phu theo",pump(lambda:s.rect[:]==gk.fit(scr,[2136,3200])[:] and g.state=="edit",5),s.rect)
g.play(); pump(t=.1); check("may dung, man ngang: van choi duoc",g.state=="play"); g.edit()
FOC=FOC.replace("2136x3200","3200x2136"); pump(lambda:g.size==[3200,2136],5); toggle(); check("thoat toan man hinh: ve nhu cu",pump(lambda:s.rect.w==w0 and s.r==r0,4),(s.rect,s.r)); check("nho da thoat toan man hinh",pump(lambda:not d.cfg["fullscreen"],4))
win.send_shortcut=lambda *a:True; b._dark(); check("tat man hinh may tu thanh doc: da nho, hinh khong mo lai",d.cfg["screen_off"] and app.cards["xiaomipad"] and not d.restart); b._dark(); check("bat lai",not d.cfg["screen_off"])
FOC=FOC.replace("com.vng.pubgmobile","com.game.khac"); g.play(); pump(lambda:g.package=="com.game.khac",3); check("doi ung dung: bo cuc rieng",g.package=="com.game.khac" and g.state=="edit" and len(g.layout)==2)
FOC=FOC.replace("com.game.khac","com.vng.pubgmobile")
open(os.path.join(OUT,"rotate"),"w").close(); FOC=FOC.replace("3200x2136","2136x3200"); check("xoay may: lay lai kich thuoc",pump(lambda:g.size==[2136,3200],4)); pump(t=1); check("lop phu theo cua so",win.frame_rect(s.hwnd)[:]==win.client_rect(d.hwnd)[:])
g.link.alive=False; g.play(); check("mat ket noi: bao loi",g.state=="failed"); pump(t=.2)
FOC=FOC.replace("2136x3200","3200x2136")
link=g.link; b._game(); pump(t=.3); check("tat: khong con lop phu, kenh dong",b.game is None and link.closed and not win.is_window(s.hwnd))
d.cfg["fullscreen"]=True; e.store.save(); again=me.Store(e.store.path).devices["xiaomipad"]; mv=os.path.join(OUT,"bo_cuc_moi.json"); open(mv,"w",encoding="utf-8").write('{"xiaomipad":{"quality":"smooth","games":{"com.thu":[{"type":"move","x":0.1,"y":0.7,"r":0.07}]}}}'); im_=me.Store(e.store.path).devices["xiaomipad"]; im=im_["games"]; check("nhan bo cuc soan san, giu bo cuc cu, xoa file",im_["quality"]=="smooth" and "com.thu" in im and "com.vng.pubgmobile" in im and not os.path.exists(mv) and "com.thu" in me.Store(e.store.path).devices["xiaomipad"]["games"]); e.store.save(); again=me.Store(e.store.path).devices["xiaomipad"]; check("doc lai tu dia",(again["fullscreen"],again["sens"],again["quality"])==(True,d.cfg["sens"],"balanced"),again["sens"]); check("luu bo cuc ra dia","com.vng.pubgmobile" in me.Store(e.store.path).devices["xiaomipad"]["games"])
b._game(); pump(lambda:b.game.state=="edit",5); check("bat lai: dung bo cuc da luu",len(b.game.layout)==len(d.cfg["games"]["com.vng.pubgmobile"]))
app.quit(); print("FAILED" if bad else "ALL OK")
