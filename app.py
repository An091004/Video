from __future__ import annotations
import json, os, queue, sqlite3, subprocess, sys, threading, traceback
from pathlib import Path
from tkinter import Tk, StringVar, BooleanVar, DoubleVar, IntVar, Text, Frame, Label, END, messagebox, filedialog, ttk
from pipeline import Config, Pipeline, Cancelled, DATA, tool


def connect_history():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA/'history.sqlite3')
    db.execute('CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP, source TEXT NOT NULL, status TEXT NOT NULL, output TEXT, detail TEXT)')
    db.commit()
    return db


def record(source, status, output=None, detail=''):
    with connect_history() as db:
        db.execute('INSERT INTO jobs(source,status,output,detail) VALUES(?,?,?,?)', (source,status,str(output) if output else None,detail))


def open_path(path):
    if sys.platform == 'win32': os.startfile(str(path))
    else: subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open', str(path)])


class App(Tk):
    def __init__(self):
        super().__init__()
        self.title('DoRa Studio 2.0 | AI Video Translator'); self.geometry('960x760'); self.minsize(820,650)
        self.configure(bg='#f3f6fa'); self.events=queue.Queue(); self.stop=threading.Event(); self.worker=None; self.last=None
        self.output=StringVar(value=str(Path.home()/'Videos'/'DoRaStudio')); self.whisper=StringVar(value='small'); self.keep=BooleanVar(value=True)
        self.music=DoubleVar(value=35); self.mask=IntVar(value=0); self.progress=DoubleVar(value=0); self.status=StringVar(value='Sẵn sàng')
        style=ttk.Style(self); style.theme_use('clam'); style.configure('TFrame',background='#f3f6fa'); style.configure('TLabel',background='#f3f6fa',foreground='#18324a',font=('Segoe UI',10)); style.configure('TCheckbutton',background='#f3f6fa',font=('Segoe UI',10)); style.configure('TButton',padding=7,font=('Segoe UI',10)); style.configure('Accent.TButton',background='#1467b4',foreground='white',font=('Segoe UI',11,'bold')); style.map('Accent.TButton',background=[('active','#0c508e'),('disabled','#a6b8ca')]); style.configure('Horizontal.TProgressbar',background='#1467b4')
        main=ttk.Frame(self,padding=16); main.pack(fill='both',expand=True); main.columnconfigure(0,weight=1); main.rowconfigure(6,weight=1)
        header=Frame(main,bg='#14283e',padx=16,pady=11); header.grid(row=0,column=0,sticky='ew',pady=(0,10))
        Label(header,text='DoRa Studio  /  2.0',bg='#14283e',fg='white',font=('Segoe UI',21,'bold')).pack(anchor='w'); Label(header,text='TRUNG → VIỆT   •   GIỌNG NỮ OFFLINE   •   FULL HD   •   KHÔNG CẦN CAPCUT',bg='#14283e',fg='#adcbe6',font=('Segoe UI',10)).pack(anchor='w')
        source=ttk.Frame(main); source.grid(row=1,column=0,sticky='ew'); source.columnconfigure(0,weight=1)
        ttk.Label(source,text='Nguồn video — mỗi dòng một URL hoặc đường dẫn file').grid(row=0,column=0,sticky='w'); ttk.Button(source,text='Thêm video từ máy',command=self.pick).grid(row=0,column=1,padx=(8,0))
        self.sources=Text(source,height=4,wrap='none',font=('Segoe UI',10),relief='solid',bd=1); self.sources.grid(row=1,column=0,columnspan=2,sticky='ew',pady=(3,8))
        out=ttk.Frame(main); out.grid(row=2,column=0,sticky='ew'); out.columnconfigure(1,weight=1); ttk.Label(out,text='Thư mục kết quả').grid(row=0,column=0,padx=(0,10)); ttk.Entry(out,textvariable=self.output).grid(row=0,column=1,sticky='ew'); ttk.Button(out,text='Chọn',command=self.pick_out).grid(row=0,column=2,padx=(8,0))
        opts=ttk.Frame(main); opts.grid(row=3,column=0,sticky='ew',pady=8); opts.columnconfigure(1,weight=1); opts.columnconfigure(3,weight=1)
        ttk.Label(opts,text='Whisper CPU').grid(row=0,column=0,sticky='w'); ttk.Combobox(opts,textvariable=self.whisper,values=['tiny','base','small','medium'],state='readonly',width=10).grid(row=0,column=1,sticky='w',padx=8); ttk.Checkbutton(opts,text='Giữ nhạc nền (Demucs)',variable=self.keep).grid(row=0,column=2,columnspan=2,sticky='w')
        ttk.Label(opts,text='Nhạc nền (%)').grid(row=1,column=0,sticky='w',pady=5); ttk.Spinbox(opts,from_=0,to=100,textvariable=self.music,width=8).grid(row=1,column=1,sticky='w',padx=8); ttk.Label(opts,text='Che vùng dưới (%)').grid(row=1,column=2,sticky='w'); ttk.Spinbox(opts,from_=0,to=40,textvariable=self.mask,width=8).grid(row=1,column=3,sticky='w',padx=8)
        ttk.Label(opts,text='0 = không che; vùng che cố định, không tự nhận diện chữ. Video xuất có cả bản phụ đề và bản sạch.').grid(row=2,column=0,columnspan=4,sticky='w')
        actions=ttk.Frame(main); actions.grid(row=4,column=0,sticky='ew',pady=(0,8)); self.startbtn=ttk.Button(actions,text='▶  Bắt đầu xử lý',style='Accent.TButton',command=self.start); self.startbtn.pack(side='left'); self.stopbtn=ttk.Button(actions,text='Dừng',state='disabled',command=self.cancel); self.stopbtn.pack(side='left',padx=6)
        ttk.Button(actions,text='Lịch sử',command=self.history).pack(side='right'); ttk.Button(actions,text='Xem video',command=self.preview).pack(side='right',padx=5); ttk.Button(actions,text='Mở kết quả',command=self.open_output).pack(side='right')
        progress=ttk.Frame(main); progress.grid(row=5,column=0,sticky='ew'); ttk.Progressbar(progress,variable=self.progress,maximum=100).pack(fill='x'); ttk.Label(progress,textvariable=self.status).pack(anchor='w',pady=4)
        logs=ttk.Frame(main); logs.grid(row=6,column=0,sticky='nsew'); self.log=Text(logs,height=8,wrap='word',font=('Consolas',10),bg='white',fg='#23354a',state='disabled',relief='flat',padx=8,pady=6); bar=ttk.Scrollbar(logs,command=self.log.yview); self.log.configure(yscrollcommand=bar.set); bar.pack(side='right',fill='y'); self.log.pack(side='left',fill='both',expand=True)
        ttk.Label(main,text='Lần đầu cần Internet tải mô hình. Chỉ xử lý video có quyền sử dụng; không vượt DRM/đăng nhập.').grid(row=7,column=0,sticky='w',pady=(8,0))
        self.protocol('WM_DELETE_WINDOW',self.close); self.after(100,self.poll)
        self.append('Sẵn sàng. Không yêu cầu API key. Mô hình sẽ được lưu trong LocalAppData/DoRaStudio/models.')
    def pick(self):
        files=filedialog.askopenfilenames(filetypes=[('Video','*.mp4 *.mkv *.mov *.avi *.webm *.flv *.m4v *.ts'),('Tất cả','*.*')]);
        if files: self.sources.insert(END, ('\n' if self.sources.get('1.0',END).strip() else '')+'\n'.join(files)+'\n')
    def pick_out(self):
        path=filedialog.askdirectory();
        if path: self.output.set(path)
    def append(self,text):
        self.log.configure(state='normal'); self.log.insert(END,str(text)+'\n'); self.log.see(END); self.log.configure(state='disabled')
    def start(self):
        if self.worker and self.worker.is_alive(): return
        sources=list(dict.fromkeys(s.strip().strip('"') for s in self.sources.get('1.0',END).splitlines() if s.strip()))
        try:
            if not sources or not self.output.get().strip(): raise ValueError('Nhập ít nhất một nguồn và thư mục kết quả.')
            music, mask = float(self.music.get()), int(self.mask.get())
            if not 0<=music<=100 or not 0<=mask<=40: raise ValueError('Nhạc nền 0–100%, vùng che 0–40%.')
            tool('ffmpeg'); tool('ffprobe')
            opts=dict(output=Path(self.output.get()).expanduser(),whisper=self.whisper.get(),keep_music=self.keep.get(),music_volume=music/100,mask_percent=mask)
        except Exception as exc: messagebox.showerror('Cấu hình',str(exc)); return
        self.stop.clear(); self.startbtn.configure(state='disabled'); self.stopbtn.configure(state='normal'); self.progress.set(0); self.last=None
        def job():
            success=fail=0
            try:
                for i,source in enumerate(sources):
                    if self.stop.is_set(): break
                    self.events.put(('log',f'--- Video {i+1}/{len(sources)} ---')); pipe=None
                    try:
                        pipe=Pipeline(Config(source=source,**opts),lambda s:self.events.put(('log',s)),lambda p:self.events.put(('progress',100*i/len(sources)+p/len(sources))),self.stop)
                        dest=pipe.run(); success+=1; self.events.put(('path',str(dest))); record(source,'Hoàn tất',dest)
                    except Cancelled as exc:
                        record(source,'Đã dừng',pipe.dest if pipe else None,str(exc)); break
                    except Exception as exc:
                        fail += 1
                        self.events.put(('log', f'Lỗi: {exc}'))
                        if pipe and pipe.dest:
                            error_log = pipe.dest / 'error.log'
                            try:
                                error_log.write_text(traceback.format_exc(), encoding='utf-8')
                            except OSError as log_error:
                                self.events.put(('log', f'Không ghi được chi tiết lỗi: {log_error}'))
                            else:
                                self.events.put(('log', f'Chi tiết lỗi: {error_log}'))
                        record(source, 'Lỗi', pipe.dest if pipe else None, str(exc))
                    self.events.put(('progress',100*(i+1)/len(sources)))
            except Exception as exc: self.events.put(('log',f'Lỗi điều phối: {exc}'))
            finally: self.events.put(('done',f'{"Đã dừng" if self.stop.is_set() else "Kết thúc"}: {success} thành công, {fail} lỗi / {len(sources)} video.'))
        self.worker=threading.Thread(target=job,daemon=True); self.worker.start(); self.status.set('Đang xử lý…')
    def cancel(self): self.stop.set(); self.stopbtn.configure(state='disabled'); self.status.set('Đang dừng ở bước an toàn…')
    def poll(self):
        try:
            while True:
                key,val=self.events.get_nowait()
                if key=='log': self.append(val)
                elif key=='path': self.last=Path(val)
                elif key=='progress':
                    self.progress.set(val)
                    if not self.stop.is_set(): self.status.set(f'Đang xử lý… {val:.0f}%')
                elif key=='done': self.status.set(val); self.append(val); self.startbtn.configure(state='normal'); self.stopbtn.configure(state='disabled')
        except queue.Empty: pass
        self.after(100,self.poll)
    def open_output(self):
        try:
            p=self.last or Path(self.output.get()); p.mkdir(parents=True,exist_ok=True); open_path(p)
        except Exception as exc: messagebox.showerror('Lỗi',str(exc))
    def preview(self):
        if not self.last: messagebox.showinfo('Xem video','Chưa có kết quả thành công trong phiên này.'); return
        try: open_path(self.last/'video_vi_sub.mp4')
        except Exception as exc: messagebox.showerror('Lỗi',str(exc))
    def history(self):
        from tkinter import Toplevel
        win=Toplevel(self); win.title('Lịch sử xử lý'); win.geometry('900x420'); cols=('date','status','source','out'); tree=ttk.Treeview(win,columns=cols,show='headings')
        for col,caption,width in zip(cols,['Thời gian UTC','Trạng thái','Nguồn','Kết quả'],[150,110,260,350]): tree.heading(col,text=caption); tree.column(col,width=width)
        with connect_history() as db:
            for row in db.execute('SELECT created,status,source,COALESCE(output,\'\') FROM jobs ORDER BY id DESC LIMIT 500'): tree.insert('',END,values=row)
        def open_selected(event=None):
            if tree.selection():
                p=tree.item(tree.selection()[0],'values')[3]
                if p and Path(p).exists(): open_path(Path(p))
        tree.bind('<Double-1>',open_selected); tree.pack(fill='both',expand=True); ttk.Button(win,text='Mở thư mục đã chọn',command=open_selected).pack(pady=5)
    def close(self):
        if self.worker and self.worker.is_alive(): messagebox.showinfo('Đang xử lý','Bấm Dừng và đợi bước hiện tại kết thúc trước khi đóng.'); return
        self.destroy()

if __name__=='__main__': App().mainloop()
