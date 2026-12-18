import os, sys, time, wave, pathlib, json
HERE=os.path.dirname(os.path.abspath(__file__)); APP=os.path.dirname(HERE); sys.path.insert(0,APP); sys.path.insert(0,HERE); sys.stdout.reconfigure(encoding="utf-8")
OUT=os.path.join(HERE,"out"); os.makedirs(OUT,exist_ok=True)
import s25_mirror as core, mirror_engine as me, win_native as win
with wave.open(os.path.join(OUT,"sil.wav"),"wb") as f: f.setnchannels(2);f.setsampwidth(2);f.setframerate(48000);f.writeframes(b"\0"*48000*4*2)
me.LOG_DIR=pathlib.Path(OUT)/"logs"
def probe(sn,br,mo,mk,sz,dn,cur,sdk=36):
    return f"ro.serialno={sn}\nro.product.manufacturer={br}\nro.product.model={mo}\nro.product.marketname={mk}\nro.build.version.release=16\nro.build.version.sdk={sdk}\nPhysical size: {sz[0]}\nOverride size: {sz[1]}\nPhysical density: {dn}\ncur={cur}\n" if sz[1] else f"ro.serialno={sn}\nro.product.manufacturer={br}\nro.product.model={mo}\nro.product.marketname={mk}\nro.build.version.release=15\nro.build.version.sdk={sdk}\nPhysical size: {sz[0]}\nPhysical density: {dn}\ncur={cur}\n"
P={"R5CFAKE":probe("R5CFAKE","samsung","SM-S938B","",("1440x3120","1080x2340"),450,"1080x2340"),
   "192.168.1.50:5555":probe("R5CFAKE","samsung","SM-S938B","",("1440x3120","1080x2340"),450,"1080x2340"),
   "XMPAD":probe("XMPAD","Xiaomi","24091RPADG","Xiaomi Pad 7",("2136x3200",None),400,"3200x2136",35)}
CUR={"R5CFAKE":"1080x2340","192.168.1.50:5555":"1080x2340","XMPAD":"3200x2136"}
class FakeAdb(core.Adb):
    state={}
    held=[]
    def run(self,*a,serial=None,timeout=15):
        if a[0]=="devices": return 0,"List of devices attached\n"+"\n".join(f"{s} {st} usb:1" for s,st in self.state.items())
        if a[0]=="shell":
            if a[1] in (me.HOLD_ON,me.HOLD_OFF): self.held.append((serial,a[1]==me.HOLD_ON))
            if "ip -f" in a[1]: return 0,"inet 192.168.1.50/24 brd"
            return (0,P[serial]) if "getprop" in a[1] and serial in self.state else (0,"")
        if a[0]=="connect":
            if a[1]=="192.168.1.50:5555": self.state[a[1]]="device"; return 0,"connected to "+a[1]
            return 1,"failed to connect"
        if a[0]=="disconnect": self.state.pop(a[1],None)
        return 0,""
core.Adb=FakeAdb
core.find_tools=lambda *a,**k: core.Tools("scrcpy","adb",(5,0,1))  # test chạy được khi chưa tải scrcpy
real=me.build_command
def fake_cmd(scr,dev,info,opts,work):
    c=real(scr,dev,info,opts,work); real.last=c
    return [sys.executable,os.path.join(HERE,"fake_scrcpy.py"),CUR[dev.link]]+c[1:]
me.build_command=fake_cmd
def store(name="cfg.json",fresh=True):
    p=pathlib.Path(OUT)/name
    if fresh and p.exists(): p.unlink()
    return me.Store(p)
def wait(f,t=15):
    e=time.time()+t
    while time.time()<e:
        if f(): return True
        time.sleep(.05)
    return False
