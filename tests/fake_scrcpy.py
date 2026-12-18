import sys, ctypes, ctypes.wintypes, tkinter as tk, winsound, os, json
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
a=dict(x[2:].split("=",1) if "=" in x else (x[2:],True) for x in sys.argv[2:])
cw,ch=map(int,sys.argv[1].split("x"))
mode=os.environ.get("FAKE_MODE","")
if mode=="codec" and a["video-codec"]=="h265":
    print("[server] ERROR: Video encoding error", flush=True); print("ERROR: Encoder failed", flush=True); sys.exit(1)
if mode=="audio" and a["audio-source"]=="playback":
    print("[server] ERROR: Could not capture audio playback", flush=True); print("WARN: Demuxer 'audio': stream explicitly disabled by the device", flush=True)
if mode=="inject": print("[server] ERROR: Injecting input events requires the caller to have the INJECT_EVENTS permission.", flush=True)
W=int(a["window-width"]) if "window-width" in a else int(a["window-height"])*cw//ch
H=int(a["window-height"]) if "window-height" in a else int(a["window-width"])*ch//cw
r=tk.Tk(); r.title(a["window-title"]); r.configure(bg="#35506b")
r.geometry(f"{W}x{H}"); r.update_idletasks(); r.update()
hw=ctypes.windll.user32.GetAncestor(r.winfo_id(),2)
p=ctypes.wintypes.POINT(0,0) if hasattr(ctypes,'wintypes') else None
bx=r.winfo_rootx()-r.winfo_x(); by=r.winfo_rooty()-r.winfo_y()
r.geometry(f"+{int(a['window-x'])-bx}+{int(a['window-y'])-by}")
tk.Label(r,text=f"{cw}x{ch}",fg="white",bg="#35506b",font=("Segoe UI",20)).pack(expand=True)
r.bind_all("<KeyPress>",lambda e:print("KEY",e.keysym,e.state,flush=True))
winsound.PlaySound(os.path.join(os.path.dirname(os.path.abspath(__file__)),"out","sil.wav"),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_LOOP)
FLAG=os.path.join(os.path.dirname(os.path.abspath(__file__)),"out","rotate")
k32=ctypes.WinDLL("kernel32"); k32.OpenProcess.restype=ctypes.c_void_p
PARENT=ctypes.c_void_p(k32.OpenProcess(0x100000,False,os.getppid()))
def poll():
    if k32.WaitForSingleObject(PARENT,0)!=0x102: os._exit(0)  # test đã chết: không ở lại nuốt tín hiệu của lần chạy sau
    # Giống resize_for_content của scrcpy: giữ góc trên trái, đổi cạnh, giới hạn theo vùng làm việc trừ 96 px
    global cw,ch
    if os.path.exists(FLAG):
        os.remove(FLAG); w,h=r.winfo_width(),r.winfo_height(); nw,nh=ch,cw
        rc=ctypes.wintypes.RECT(); ctypes.windll.user32.SystemParametersInfoW(0x30,0,ctypes.byref(rc),0)
        tw,th=min(w*nw//cw,rc.right-96),min(h*nh//ch,rc.bottom-96)
        if nw*th>nh*tw: th=nh*tw//nw
        else: tw=nw*th//nh
        cw,ch=nw,nh; r.geometry(f"{tw}x{th}")
    if os.path.exists(FLAG+"_full"): os.remove(FLAG+"_full"); r.attributes("-fullscreen",not r.attributes("-fullscreen"))
    poll.n=getattr(poll,"n",0)+1
    if "print-fps" in a and poll.n%20==5: print("INFO: 118 fps (+2 frames skipped)",flush=True)
    r.after(50,poll)
if "fullscreen" in a: r.attributes("-fullscreen",True)
poll(); r.mainloop()
