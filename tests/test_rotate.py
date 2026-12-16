"""Xoay máy khi cửa sổ nằm sát mép: cửa sổ phải nằm gọn trong màn hình; đang nằm gọn thì không bị dời."""
from harness import *
win.enable_dpi_awareness(); win.com_init(); bad=0
def check(n,c):
    global bad; print(("PASS " if c else "FAIL ")+n); bad+=not c
def inside(h):
    f,(_,w)=win.frame_rect(h),win.monitor_rects(h); return f.x>=w.x and f.y>=w.y and f.right<=w.right and f.bottom<=w.bottom
def move(h,x,y): win.user32.SetWindowPos(h,0,x,y,0,0,0x15); time.sleep(.4)
def rotate(h):
    k=me.Engine._geometry(h)["key"]; open(os.path.join(OUT,"rotate"),"w").close()
    wait(lambda:me.Engine._geometry(h)["key"]!=k,3); time.sleep(.9); return win.frame_rect(h)
A=FakeAdb.state; A["R5CFAKE"]="device"; A["XMPAD"]="device"
e=me.Engine(store("rotate.json")); e.start(); wait(lambda:e.adb and all(d.links for d in e.devs.values()))
for key in ("s25ultra","xiaomipad"):
    d=e.devs[key]; _,e.work=win.monitor_rects(0); e.connect(d); wait(lambda:d.state==me.READY); e.start_mirror(d); wait(lambda:d.state==me.MIRRORING); time.sleep(1)
    h=d.hwnd; W=e.work; f=win.frame_rect(h)
    if key=="s25ultra":
        move(h,200,20); a=win.frame_rect(h); b=rotate(h); check("dang nam gon: giu nguyen goc",(a.x,a.y)==(b.x,b.y)); rotate(h)
        move(h,W.right-f.w-5,20); b=rotate(h); check(f"{key} sat mep phai -> ngang {b}",inside(h) and b.w>b.h)
        move(h,W.right-b.w-5,W.bottom-b.h-5)
    else:
        move(h,W.right-f.w-5,W.bottom-f.h-5)
    b=rotate(h); check(f"{key} sat goc duoi phai -> doc {b}",inside(h) and b.h>b.w)
    move(h,W.right-150,300); time.sleep(1); check("tu keo ra ngoai: app khong keo lai",not inside(h))
    e.stop_mirror(d); wait(lambda:d.state==me.READY)
e.shutdown(); print("FAILED" if bad else "ALL OK")
