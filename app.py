"""Small Windows controller for a single WeChat Jump session."""
import os
import queue
import threading
import traceback
import tkinter as tk
from tkinter import messagebox,ttk
from runner import log_root, run, MILESTONE
from window import api, kernel, getkey, H, I, c, w, PauseKey, Game, discover, under_pointer, windows, iconic
from vision import normalize, score

BG='#f1f5f6'
INK='#102c32'
SUB='#50686c'
MINT='#0d7964'
DARK='#103b3d'
WHITE='#ffffff'

def singleton():
    create_mutex=api(kernel,'CreateMutexW',H,H,I,w.LPCWSTR)
    lock=create_mutex(None,False,'Local\\JumpScoreHelper_661_XW')
    if not lock or c.get_last_error()==183:
        return None
    return lock

class Controller:
    def __init__(self,root):
        self.root=root
        self.running=False
        self.scanning=False
        self.targets=[]
        self.game=None
        self.closing=False
        self.events=queue.Queue()
        self.readback=None
        self.current=None
        self.stop=threading.Event()
        root.title('跳一跳助手 v1.0.2')
        root.configure(bg=BG)
        root.resizable(False,False)
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.bind('<KeyPress-F8>',lambda e:self.pause() if self.running else None)
        dpi=min(root.winfo_fpixels('1i')/96,(root.winfo_screenheight()-90)/530)
        self.u=lambda x:round(x*dpi)
        ui=self.u
        self.font=lambda size,bold=False:('Microsoft YaHei UI',-ui(size),'bold' if bold else 'normal')
        full=tk.Frame(root,bg=BG,padx=ui(22),pady=ui(20))
        full.pack()
        def label(parent,text,size,color=INK,bold=False,**kwargs):
            return tk.Label(parent,text=text,font=self.font(size,bold),fg=color,
                            bg=parent['bg'],padx=0,pady=0,**kwargs)
        header=tk.Frame(full,bg=BG)
        header.pack(fill='x',pady=(0,ui(16)))
        label(header,'跳一跳助手',21,INK,True).pack(side='left')
        self.state=label(header,'等待开始',12,MINT,True)
        self.state.pack(side='right')
        controls=tk.Frame(full,bg=BG)
        controls.pack(fill='x',pady=(0,ui(8)))
        label(controls,'游戏窗口',13,INK,True).pack(side='left')
        for text,callback,attr in [('鼠标指定',self.point,'pick'),('重新识别',self.scan,'refresh')]:
            button=tk.Button(controls,text=text,command=callback,font=self.font(12,True),
                             bg=BG,fg=MINT,activebackground=BG,activeforeground=DARK,
                             borderwidth=0,relief='flat',cursor='hand2',padx=ui(4),pady=0)
            button.pack(side='right',padx=(ui(6),0))
            setattr(self,attr,button)
        self.combo=ttk.Combobox(full,state='readonly',font=self.font(12),width=24)
        self.combo.pack(fill='x',ipady=ui(4),pady=(0,ui(14)))
        self.combo.bind('<<ComboboxSelected>>',self.selected)
        scorecard=tk.Frame(full,bg=DARK,padx=ui(20),pady=ui(18))
        scorecard.pack(fill='x')
        first=tk.Frame(scorecard,bg=DARK)
        first.pack(fill='x')
        label(first,'当前得分',12,'#d3e7e4').pack(side='left')
        self.badge=label(first,'无上限模式',12,'#d3e7e4')
        self.badge.pack(side='right')
        self.points=label(scorecard,'—',42,WHITE,True)
        self.points.pack(anchor='w',pady=(0,ui(7)))
        self.bar=tk.Canvas(scorecard,height=ui(6),width=ui(285),bg='#31595a',
                           highlightthickness=0,borderwidth=0)
        self.bar.pack(fill='x')
        self.fill=self.bar.create_rectangle(0,0,0,ui(6),width=0,fill='#75e5b1')
        stats=tk.Frame(scorecard,bg=DARK)
        stats.pack(fill='x',pady=(ui(12),0))
        self.count=label(stats,'本次已跳  0',12,'#ddf5f0')
        self.count.pack(side='left')
        self.duration=label(stats,'蓄力  —',12,'#ddf5f0')
        self.duration.pack(side='right')
        self.note=label(full,'正在识别当前打开的游戏窗口…',13,SUB,anchor='w',justify='left',height=3,wraplength=ui(320))
        self.note.pack(fill='x',pady=ui(9))
        self.btn=tk.Button(full,command=self.toggle,text='开始自动跳',bg=MINT,fg=WHITE,
                       borderwidth=0,relief='flat',activebackground='#0c6253',activeforeground=WHITE,
                       font=self.font(15,True),cursor='hand2',pady=ui(11))
        self.btn.pack(fill='x')
        footer=tk.Frame(full,bg=BG)
        footer.pack(fill='x',pady=(ui(13),0))
        label(footer,'F8 暂停   ·   最多自动重开 2 次',12,SUB).pack(side='left')
        link=label(footer,'查看记录  ↗',12,MINT,True,cursor='hand2')
        link.pack(side='right')
        link.bind('<Button-1>',self.records)
        root.update_idletasks()
        pos=(root.winfo_screenwidth()-root.winfo_width())//2
        root.geometry(f'+{max(0,pos)}+{max(0,(root.winfo_screenheight()-root.winfo_height())//3)}')
        self.poll()
        self.last_windows=set()
        self.root.after(2300,self.watch)
        root.after(100,self.scan)

    def watch(self):
        # When waiting for the game, inspect window handles only. Scan pixels
        # again only on a newly opened/restored window or explicit refresh.
        if not self.closing and not self.running and not self.scanning:
            visible={h for h in windows() if not iconic(h)}
            if not self.targets and visible-self.last_windows:
                self.scan()
            self.last_windows=visible
        if not self.closing:
            self.root.after(2500,self.watch)

    def lock_controls(self,locked):
        for btn in (self.pick,self.refresh):
            btn.config(state='disabled' if locked else 'normal')
        self.combo.config(state='disabled' if locked or not self.targets else 'readonly')

    def selected(self,event=None):
        if self.readback is not None:
            self.root.after_cancel(self.readback)
            self.readback=None
        i=self.combo.current()
        if i<0 or i>=len(self.targets):
            return
        item=self.targets[i]
        self.btn.config(state='normal',text='开始自动跳',bg=MINT)
        self.state.config(text='已识别',fg=MINT)
        self.draw(item.value if isinstance(item.value,int) else None,0,0)
        v=item.view
        self.note.config(text=f'已选择 {item.app or "窗口"}，区域起点 ({v.x}, {v.y})。请确认是正在运行的单人游戏。')

    def point(self):
        self.scan(point=True)

    def scan(self,point=False):
        if self.running or self.scanning or self.closing:
            return
        if self.readback is not None:
            self.root.after_cancel(self.readback)
            self.readback=None
        self.scanning=True
        self.game=None
        self.targets=[]
        self.combo.config(values=[])
        self.combo.set('正在查找游戏画面…')
        self.lock_controls(True)
        self.stop.clear()
        self.draw(None,0,0)
        self.btn.config(state='disabled',text='开始自动跳')
        self.state.config(text='识别中',fg=MINT)
        self.note.config(text='正在本机查找「跳一跳」画面，识别时不会点击任何窗口。')
        def begin(delay):
            if self.closing:
                return
            if delay:
                self.note.config(text=f'请将鼠标停在游戏画面上，不用点击。{delay} 秒后识别。')
                self.root.after(1000,lambda:begin(delay-1))
                return
            pos=under_pointer() if point else None
            def work():
                try:
                    matches=[] if point and not pos else discover(stop=self.stop,pointed=pos)
                    self.events.put(('matches',matches))
                except Exception as exc:
                    self.events.put(('failure',str(exc)))
            threading.Thread(target=work,daemon=True).start()
        begin(3 if point else 0)

    def show_matches(self,items,error=None):
        self.scanning=False
        self.targets=items
        self.last_windows={h for h in windows() if not iconic(h)}
        self.lock_controls(False)
        self.combo.config(values=[f'{i+1}. {t.label}' for i,t in enumerate(items)])
        if not items:
            self.combo.set('没有找到游戏画面')
            self.state.config(text='待识别',fg=SUB)
            self.note.config(text=error or '打开游戏并进入单人局，露出完整画面，点击「重新识别」。也可以用「鼠标指定」。')
        elif len(items)==1:
            self.combo.current(0)
            self.selected()
        else:
            self.state.config(text='请选择',fg=SUB)
            self.combo.set(f'找到 {len(items)} 个画面，请选择…')
            self.note.config(text='选择要控制的窗口，或点击「鼠标指定」后把鼠标停在游戏上。')

    def records(self,event=None):
        try:
            os.startfile(str(log_root()))
        except (OSError,RuntimeError) as e:
            self.note.config(text=str(e))

    def toggle(self):
        if self.running:
            self.pause()
            return
        if self.scanning or self.combo.current()<0:
            return
        self.target=self.targets[self.combo.current()]
        self.running=True
        self.lock_controls(True)
        if self.readback is not None:
            self.root.after_cancel(self.readback)
            self.readback=None
        self.stop.clear()
        self.state.config(text='正在识别',fg=MINT)
        self.btn.config(text='暂停',bg='#b44729',activebackground='#963c24')
        self.note.config(text='正在复查选中的游戏画面。')
        self.draw(None,0,0)
        threading.Thread(target=self.worker,daemon=False).start()

    def pause(self):
        self.stop.set()
        self.state.config(text='正在暂停')
        self.btn.config(text='正在暂停…',state='disabled')

    def close(self):
        self.closing=True
        self.stop.set()
        if self.running:
            self.pause()
        else:
            self.root.destroy()

    def worker(self):
        try:
            with PauseKey(self.stop):
                self.game=Game(self.target)
                result=run(MILESTONE,report=lambda _:None,stop=self.stop,continue_after_goal=True,game=self.game,
                           progress=lambda *args:self.events.put(('data',args)),
                           status=lambda message:self.events.put(('status',message)))
        except Exception as exc:
            result=str(exc)
            try:
                (log_root()/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
            except (OSError,RuntimeError):
                pass
        self.events.put(('end',result))

    def draw(self,points,count,ms):
        self.current=(points,count)
        self.points.config(text='—' if points is None else f'{points:,}')
        self.badge.config(text='已过十万  ·  无上限' if (points or 0)>=MILESTONE else '无上限模式')
        self.bar.coords(self.fill,0,0,self.bar.winfo_width()*min((points or 0)/MILESTONE,1),self.u(6))
        self.count.config(text=f'本次已跳  {count}')
        self.duration.config(text=f'蓄力  {ms:.0f} ms' if ms else '蓄力  —')

    def check_bonus(self):
        # Some special platforms pay a bonus only after the piece stands still.
        self.readback=None
        if self.running or self.closing:
            return
        points,count=self.current
        if points is None:
            return
        try:
            latest=score(normalize(self.game.frame())) if self.game else None
        except (RuntimeError,OSError):
            return
        if latest is not None and latest-points in (5,10,15,20,30):
            self.draw(latest,count,0)
            self.note.config(text=f'已暂停。停留期间额外增加了 {latest-points} 分。')

    def poll(self):
        if self.running and self.btn['state']!='disabled' and (self.stop.is_set() or getkey(0x77)<0):
            self.pause()
        while not self.events.empty():
            tag,msg=self.events.get()
            if tag in ('matches','failure'):
                self.show_matches(msg if tag=='matches' else [],msg if tag=='failure' else None)
            elif tag=='status':
                if not self.stop.is_set():
                    self.state.config(text='等待画面')
                    self.note.config(text=msg)
            elif tag=='data':
                self.draw(*msg)
                if not self.stop.is_set():
                    self.state.config(text='自动跳跃中')
                    if msg[0]>=MILESTONE:
                        self.note.config(text='已达到十万分，正在无上限运行。按 F8 或点击下方按钮即可暂停。')
                    else:
                        self.note.config(text='请保持游戏画面完整可见。十万分时会保存截图并继续跳，不设分数上限。')
            else:
                self.running=False
                self.lock_controls(False)
                if self.closing:
                    self.root.destroy()
                    return
                done=msg.startswith('已达标')
                self.state.config(text='已达标' if done else '已暂停',fg=MINT if done else '#a44c2c')
                self.btn.config(text='开始自动跳' if done else '开始 / 继续',bg=MINT,activebackground='#0c6253',state='normal')
                if msg=='已停止':
                    msg='已暂停。回到游戏中的计分画面后，可以继续本局。'
                    self.readback=self.root.after(3500,self.check_bonus)
                self.note.config(text=msg)
        self.root.after(40,self.poll)

if __name__=='__main__':
    lock=singleton()
    if not lock:
        messagebox.showinfo('跳一跳助手 v1.0.2','助手已在运行，请先关闭现有助手窗口，再启动本版本。')
    else:
        root=tk.Tk()
        app=Controller(root)
        root.mainloop()
