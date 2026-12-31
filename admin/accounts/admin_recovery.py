"""Open a local, Windows-user-bound handoff for a temporary CallGuard password."""
import http.client
import json
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import webbrowser
from admin.models.policy_providers import protect

ticket=Path(__file__).resolve().parents[2]/"data"/"admin-recovery.bin"
url="http://127.0.0.1:8017"

def post(action,body,cookie=""):
    conn=http.client.HTTPConnection("127.0.0.1",8017,timeout=8)
    try:
        conn.request("POST","/policy-auth/"+action,json.dumps(body),
                     {"Origin":url,"Content-Type":"application/json","X-CG-Policy":"1","Cookie":cookie})
        res=conn.getresponse()
        res.read()
        return res.status,(res.getheader("Set-Cookie") or "").split(";")[0]
    finally:
        conn.close()

def change():
    pw=new.get()
    if len(pw.strip())<12 or len(pw)>128:
        status.set("새 비밀번호를 12~128자로 입력해 주세요.")
        return
    if pw!=again.get():
        status.set("입력한 비밀번호가 서로 다릅니다.")
        return
    if pw==temporary:
        status.set("임시 비밀번호와 다른 비밀번호를 입력하세요.")
        return
    try:
        code,cookie=post("login",dict(login="admin",password=temporary))
        if code!=200 or not cookie:
            status.set("임시 비밀번호가 만료됐거나 로그인이 제한됐습니다.")
            return
        code,_=post("password",dict(old=temporary,password=pw),cookie)
        if code!=200:
            post("logout",{},cookie)
            status.set("저장하지 못했습니다. 입력 내용을 확인하세요.")
            return
    except OSError:
        status.set("정책 관리센터 서버 연결을 확인하세요.")
        return
    try:
        ticket.unlink(missing_ok=True)
    except OSError:
        pass
    root.destroy()
    webbrowser.open(url+"/admin")

if __name__=="__main__":
    root=tk.Tk()
    root.withdraw()
    try:
        temporary=protect(ticket.read_bytes(),True).decode()
    except Exception:
        messagebox.showinfo("CallGuard","이 Windows 계정에서 사용할 임시 비밀번호가 없습니다.")
        raise SystemExit
    root.title("CallGuard  ·  관리자 비밀번호 재설정")
    root.configure(bg="white",padx=26,pady=20)
    root.option_add("*Font","{Malgun Gothic} 10")
    root.resizable(False,False)
    def label(text):
        tk.Label(root,text=text,bg="white",fg="#173254",anchor="w").pack(fill="x",pady=(8,3))
    tk.Label(root,text="admin  ·  새 비밀번호 설정",font=("Malgun Gothic",15,"bold"),bg="white",fg="#133256").pack(anchor="w")
    label("새 비밀번호를 저장하면 정책 관리센터 로그인 화면이 열립니다.")
    label("새 비밀번호  ·  12~128자")
    new=tk.Entry(root,show="●",width=48)
    new.pack(fill="x",ipady=5)
    label("새 비밀번호 확인")
    again=tk.Entry(root,show="●")
    again.pack(fill="x",ipady=5)
    status=tk.StringVar()
    tk.Label(root,textvariable=status,bg="white",fg="#ac3535").pack(pady=4)
    tk.Button(root,text="저장하고 로그인 화면 열기",command=change,bg="#205ccc",fg="white",relief="flat",pady=7).pack(fill="x")
    label("나중에 변경하려면 아래 임시 비밀번호로 로그인하세요.")
    shown=tk.BooleanVar()
    temp=tk.Entry(root,show="●",readonlybackground="#f3f6fa")
    temp.insert(0,temporary)
    temp.configure(state="readonly")
    temp.pack(fill="x",ipady=4)
    tk.Checkbutton(root,text="임시 비밀번호 표시",variable=shown,bg="white",command=lambda:temp.configure(show="" if shown.get() else "●")).pack(anchor="w")
    root.update_idletasks()
    root.geometry("+%d+%d"%((root.winfo_screenwidth()-root.winfo_reqwidth())//2,(root.winfo_screenheight()-root.winfo_reqheight())//2))
    root.deiconify()
    root.attributes("-topmost",True)
    root.after(1500,lambda:root.attributes("-topmost",False))
    new.focus_set()
    root.mainloop()
