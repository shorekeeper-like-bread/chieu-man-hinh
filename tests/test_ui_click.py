from harness import *
import mirror_app as ma
win.enable_dpi_awareness(); A=FakeAdb.state; A["R5CFAKE"]="device"
app=ma.App(me.Engine(store("click.json"))); R=app.root; e=app.engine; s=e.devs["s25ultra"]; c=app.cards["s25ultra"]
def pump(f=None,t=10):
    end=time.time()+t
    while time.time()<end:
        R.update(); time.sleep(.01)
        if f and f(): return True
    return False
def click(w,x=None,y=None):
    x=w.winfo_width()//2 if x is None else x; y=w.winfo_height()//2 if y is None else y
    w.event_generate("<Enter>"); w.event_generate("<ButtonPress-1>",x=x,y=y); w.event_generate("<ButtonRelease-1>",x=x,y=y); pump(t=.1)
pump(lambda:e.adb and s.links)
click(c.primary); print("Ket noi:",pump(lambda:s.state==me.READY), "| chua chieu:", s.proc is None)
click(c.primary); print("Chieu:",pump(lambda:s.state==me.MIRRORING)); pump(t=1)
b=app.bars["s25ultra"]
click(c.slider,c.slider.winfo_width()//4); print("keo am luong the:",s.cfg["volume"]); pump(t=.5); print("  Windows:",win.get_process_volume(s.proc.pid), "| thanh:",b.percent["text"])
click(b.slider,None,20); print("thanh ben:",s.cfg["volume"],"| the:",c.percent["text"])
b.slider.event_generate("<MouseWheel>",delta=-120); pump(t=.2); print("lan chuot:",s.cfg["volume"])
click(b.mute); pump(t=.4); print("tat tieng:",win.get_process_volume(s.proc.pid)); click(c.mute); pump(t=.4); print("bat tieng:",win.get_process_volume(s.proc.pid))
click(c.always); print("toggle:",s.cfg["always_audio"], "-> mo lai", pump(lambda:s.state==me.MIRRORING and "--audio-source=output" in real.last)); pump(t=1)
click(c.primary); print("Dung:",pump(lambda:s.state==me.READY)); click(c.third); print("Ngat:",pump(lambda:s.state==me.OFF))
app.quit()
