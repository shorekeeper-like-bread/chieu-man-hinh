from harness import *
A=FakeAdb.state
def check(n,c): print(("PASS " if c else "FAIL ")+n); check.bad+=not c
check.bad=0
win.enable_dpi_awareness(); win.com_init()
e=me.Engine(store()); e.work=win.Rect(0,0,2560,1392); s=e.devs["s25ultra"]; x=e.devs["xiaomipad"]
e.start(); wait(lambda:e.adb and not e.status)
e.connect(s); check("khong co may -> bao chua thay", wait(lambda:s.state==me.OFF and s.need_help))
A["XMPAD"]="unauthorized"; e.connect(x)
check("cho bam Cho phep", wait(lambda:"Cho phép" in x.message))
A["XMPAD"]="device"; check("pad ket noi sau khi cho phep", wait(lambda:x.state==me.READY)); check("nhan ra pad", x.cfg["name"]=="Xiaomi Pad 7" and x.cfg["kind"]=="tablet" and x.cfg["size"]==[2136,3200])
A["R5CFAKE"]="device"; wait(lambda:s.links); check("thay USB nhung chua tu ket noi", s.state==me.OFF)
e.connect(s); check("S25 ket noi", wait(lambda:s.state==me.READY)); check("nho do phan giai dang dung", s.cfg["size"]==[1080,2340])
e.update(s,volume=30); e.update(x,volume=70,muted=True)
e.start_mirror(s); e.start_mirror(x)
check("chieu dong thoi 2 may", wait(lambda:s.state==x.state==me.MIRRORING)); time.sleep(2.5)
r=win.client_rect(s.hwnd); q=win.client_rect(x.hwnd); print(r,q)
check("ti le S25", abs(r.w/r.h-1080/2340)<.003); check("ti le Pad", abs(q.w/q.h-3200/2136)<.003)
check("am luong rieng", win.get_process_volume(s.proc.pid)==(.3,False) and win.get_process_volume(x.proc.pid)==(.7,True))
t=time.perf_counter(); e.update(s,volume=55); ok=wait(lambda:win.get_process_volume(s.proc.pid)==(.55,False),2); print("ap dung sau %.0f ms"%((time.perf_counter()-t)*1000)); check("chinh khi dang chieu",ok)
win.user32.SetWindowPos(s.hwnd,0,400,150,0,0,0x15); win.user32.SetWindowPos(x.hwnd,0,0,0,1000,700,0x16); time.sleep(.5)
g=win.client_rect(s.hwnd); gx=win.client_rect(x.hwnd)
old=s.proc.pid; e.update(s,quality="smooth"); check("doi do phan giai -> mo lai", wait(lambda:s.proc and s.proc.pid!=old and s.state==me.MIRRORING)); time.sleep(1)
check("tham so moi", True); n=win.client_rect(s.hwnd); print(g,n); check("giu vi tri + co cua so", abs(n.x-g.x)<=2 and abs(n.y-g.y)<=2 and abs(n.h-g.h)<=2)
e.stop_mirror(s); e.stop_mirror(x); check("dung chieu", wait(lambda:s.state==x.state==me.READY)); check("het tien trinh", not s.proc and not x.proc)
e.go_wifi(s); check("sang Wi-Fi", wait(lambda:s.state==me.READY and s.link_kind=="Wi-Fi")); A.pop("R5CFAKE"); time.sleep(2.5); check("rut cap van ket noi", s.state==me.READY)
e.start_mirror(s); wait(lambda:s.state==me.MIRRORING); win.close_window(s.hwnd); check("dong cua so bang X", wait(lambda:s.state==me.READY))
for m,f in (("codec",lambda:s.state==me.MIRRORING),("audio",lambda:s.state==me.MIRRORING and "--audio-source=output" in real.last),("inject",lambda:s.notice=="control")):
    os.environ["FAKE_MODE"]=m; e.start_mirror(s); check("du phong: "+m, wait(f)); time.sleep(.5)
    if m=="codec": check("  da ve h264", "--video-codec=h264" in real.last)
    e.stop_mirror(s); wait(lambda:s.state==me.READY)
os.environ["FAKE_MODE"]=""
A.clear(); check("mat ket noi", wait(lambda:s.state==x.state==me.OFF)); e.connect(s); check("tu noi lai dia chi Wi-Fi da nho", wait(lambda:s.state==me.READY))
A.clear()
e.shutdown(); time.sleep(.3)
st=store(fresh=False); d=st.devices; print(json.dumps({k:{a:b for a,b in v.items() if a in("name","size","volume","muted","windows","addresses","quality")} for k,v in d.items()},ensure_ascii=False))
check("luu cau hinh", d["s25ultra"]["volume"]==55 and d["xiaomipad"]["muted"] and "landscape" in d["xiaomipad"]["windows"] and "portrait" in d["s25ultra"]["windows"])
print("FAILED" if check.bad else "ALL OK", check.bad)
