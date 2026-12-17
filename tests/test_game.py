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
check("do nhay thap: re cham van xoay",L.log[-1][2]==1202,L.log[-1]); run(60)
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
put("999"); g.panel.commit(); hi=look(); put("1"); g.panel.commit(); check("ngoai thang: ve muc gan nhat",(hi,look(),nb.get())==(200,2,"2"),(hi,look()))
put("45"); btn=[w for w in g.panel.sens.winfo_children() if isinstance(w,game_ui.ui.Button)]; btn[1]._run(); check("go 45 roi bam +: 46",look()==saved()==46 and nb.get()=="46")
btn[0]._run(); check("bam -: 45",look()==45); shot("g5.png")
put("70"); s._press(ev(5,r.h-5)); check("go so roi bam ra ngoai: van nhan",look()==70)
g.panel._type(None); typed=pump(lambda:win.foreground_window()==g.panel.hwnd and R.focus_get()==nb,2); print("(o so nhan ban phim that:",typed,")")
if typed:
    shot("g6.png"); pump(t=.1); check("bam vao o: boi den so cu",nb.selection_present())
    put("61"); nb.event_generate("<Return>"); pump(t=.3); check("Enter: nhan so, tra ban phim ve lop phu",look()==61 and R.focus_get()==s.cv)
put("61"); g.panel.commit(); g.toggle_item("look"); g.toggle_item("look"); check("bo roi them lai xoay chuot: giu do nhay",look()==61,look())
put("88")
if not pump(lambda:win.foreground_window()==s.hwnd,2):
    print("(Windows khong dua lop phu len truoc vi dang dung cua so khac: gia lap phan nay)"); gk.Player.active=staticmethod(lambda h:True)
g.play(); check("vao choi ngay sau khi go so: nhan 88",g.state=="play" and g.player.free and g.player.look["sens"]==88); shot("g3.png"); pump(t=.2)
K.add(49); pump(t=.1); K.clear(); pump(t=.1); check("phim 1 cham vao may",any(a==0 for a,*_ in g.link.log),g.link.log[:2])
K.add(gk.VK_CURSOR); pump(t=.1); K.clear(); pump(t=.1); check("khoa chuot: an con tro",s.cv["cursor"]=="none")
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
d.cfg["fullscreen"]=True; e.store.save(); again=me.Store(e.store.path).devices["xiaomipad"]; check("doc lai tu dia",(again["fullscreen"],again["sens"],again["quality"])==(True,d.cfg["sens"],"balanced"),again["sens"]); check("luu bo cuc ra dia","com.vng.pubgmobile" in me.Store(e.store.path).devices["xiaomipad"]["games"])
b._game(); pump(lambda:b.game.state=="edit",5); check("bat lai: dung bo cuc da luu",len(b.game.layout)==len(d.cfg["games"]["com.vng.pubgmobile"]))
app.quit(); print("FAILED" if bad else "ALL OK")
