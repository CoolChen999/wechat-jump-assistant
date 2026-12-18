"""Read a single-player score and press the game window, with optional milestones."""
from pathlib import Path
import time
from datetime import datetime
import csv
import threading
import os
import tempfile
import json
from vision import normalize, analyze, score, cv2, start_button, CY, ROOT3
from window import Game,getkey
import sys

BASE = Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
MILESTONE=100_000
STARTUP_TIMEOUT=20.0
LANDING_TIMEOUT=5.0
POLL_INTERVAL=.125

def log_root():
    """Prefer portable logs, with a per-user fallback for read-only disks."""
    local=Path(os.environ.get('LOCALAPPDATA') or Path.home()/'AppData'/'Local')
    for path in [BASE/'logs',local/'跳一跳助手'/'logs']:
        try:
            path.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryFile(dir=path):
                pass
            return path
        except OSError:
            continue
    raise RuntimeError('无法保存运行记录，请把助手放在可写的文件夹中')

def save(path,frame):
    path.write_bytes(cv2.imencode('.png',frame,[cv2.IMWRITE_PNG_COMPRESSION,4])[1].tobytes())

def duration(d):
    # Measured on the 661 px reference. Small corrections at the two changes of speed.
    base=2.64*d+1
    if d>270:
        return base-min(19,(d-270)*1.7)-min(21,max(0,d-360)*1.15)
    if 110<d<187:
        return base+min(8,(d-110)*.35,(187-d)*.6)
    return base

def reason(v,settled=False):
    vertical=(2*CY-v.py-v.ty)*ROOT3
    if abs(v.offset)>20 or abs(vertical)>17:
        if not (settled and abs(v.offset)<65 and abs(abs(vertical)-abs(v.offset))<7):
            return '镜头仍在移动或落点偏差较大'
    if not settled and abs(abs(vertical)-abs(v.offset))>8:
        return '镜头仍在移动或落点偏差较大'
    if not 32<v.distance<460 or not 4<v.ty-v.top<105 or v.spread>4:
        return '目标平台轮廓不稳定'
    return ''

def run(goal=MILESTONE,report=print,stop=None,progress=None,retries=2,continue_after_goal=True,game=None,status=None):
    if game is None:
        game=Game()
    stop=stop or threading.Event()
    for turn in range(retries+1):
        if stop.is_set() or getkey(0x77)<0:
            return '已停止'
        f=normalize(game.frame())
        button=start_button(f)
        if button:
            if stop.wait(.22):
                return '已停止'
            if start_button(normalize(game.frame()))!=button:
                return '页面有变化，请进入单人局后再开始'
            if stop.is_set() or getkey(0x77)<0:
                return '已停止'
            game.hold(55,x=button[0]/661,y=button[1]/len(f))
            if status:
                status('已点击开始游戏，正在等待游戏进入…')
            if stop.wait(.25):
                return '已停止'
        elif turn:
            return '本局结束，请进入单人局后重新开始'
        result=play(game,goal,report,stop,progress,continue_after_goal,status)
        if result is not None:
            return result
    return '本局已结束，达到重试次数上限'

def play(game,goal,report,stop,progress,continue_after_goal,status=None):
    folder=log_root()/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True)
    count=0
    last=None
    milestone=-1
    verified=False
    def stopped():
        return stop.is_set() or getkey(0x77)<0
    with (folder/'run.csv').open('w',newline='',encoding='utf-8-sig') as stream:
        log=csv.writer(stream)
        log.writerow(['time','jumps','score','px','py','tx','ty','distance','offset','duration_ms','actual_ms'])
        def finish_pause():
            if last is not None:
                for _ in range(14):
                    frame=normalize(game.frame())
                    value=score(frame)
                    if value is not None and last<value<=last+100:
                        log.writerow([datetime.now().isoformat(),count,value])
                        if progress:
                            progress(value,count,0)
                        time.sleep(.4)
                        final=normalize(game.frame())
                        if score(final)==value:
                            save(folder/f'stop-{value}.png',final)
                        break
                    time.sleep(.08)
            return '已停止'
        while not stopped():
            error=''
            previous=None
            startup=last is None
            timeout=STARTUP_TIMEOUT if startup else LANDING_TIMEOUT
            started=time.monotonic()
            ready=False
            for attempt in range(int(timeout/POLL_INTERVAL)+1):
                if stopped():
                    return finish_pause()
                f=normalize(game.frame())
                points=score(f)
                if points is None or (last is not None and not last<points<=last+100):
                    error='未读到新的游戏分数'
                elif not verified and points>=goal:
                    time.sleep(.18)
                    final=normalize(game.frame())
                    if score(final)==points:
                        save(folder/f'goal-{points}.png',final)
                        save(folder/'check.png',f)
                        verified=True
                        if progress:
                            progress(points,count,0)
                        if not continue_after_goal:
                            log.writerow([datetime.now().isoformat(),count,points])
                            return f'已达标，实测 {points} 分，本次执行 {count} 跳'
                        report(f'已复核 {points} 分，继续无上限运行')
                        continue
                    error='复核分数中'
                else:
                    try:
                        board=analyze(f)
                        settled=(previous is not None and abs(board.px-previous.px)<.65
                                 and abs(board.py-previous.py)<.65 and abs(board.tx-previous.tx)<.7)
                        previous=board
                        error=reason(board,settled and attempt>=3)
                        if abs(board.offset)>6.5 and attempt<3:
                            error='等待镜头稳定'
                        if not error:
                            ready=True
                            break
                    except ValueError as e:
                        error=str(e)
                if status and attempt%8==0:
                    elapsed=round(time.monotonic()-started)
                    status(f'等待游戏进入… {elapsed}/{timeout:.0f} 秒' if startup
                           else f'正在复核落点… {error}')
                remaining=timeout-(time.monotonic()-started)
                if remaining<=0:
                    break
                stop.wait(min(POLL_INTERVAL,remaining))
            if not ready:
                if last is not None:
                    save(folder/'before.png',before)
                    save(folder/'landing.png',landing)
                if points is not None:
                    save(folder/'paused.png',f)
                elif last is not None and start_button(f) in ((410,941),(410,1036)):
                    return None
                if startup:
                    detail=getattr(game,'last_frame_error','') or error
                    error=f'等待游戏进入超时（{detail}）'
                    if f.any():
                        save(folder/'startup.png',f)
                diagnostic={'reason':error,'startup':startup,'score':points,
                            'jumps':count,'wait_seconds':round(time.monotonic()-started,2),
                            'frame_error':getattr(game,'last_frame_error','')}
                (folder/'diagnostic.json').write_text(
                    json.dumps(diagnostic,ensure_ascii=False,indent=2),encoding='utf-8')
                return error+'，已暂停'
            if points//1000!=milestone:
                milestone=points//1000
                save(folder/f'passed-{points}.png',f)
            if abs(board.offset)>9:
                save(folder/f'offset-{points}.png',f)
            ms=round(duration(board.distance),2)
            if stopped():
                return finish_pause()
            report(f'{points} 分   第 {count+1} 跳   {ms:.0f} ms')
            if progress:
                progress(points,count+1,ms)
            actual=game.hold(ms)
            log.writerow([datetime.now().isoformat(),count,points,
                *[round(v,2) for v in (board.px,board.py,board.tx,board.ty,board.distance,board.offset,ms,actual)]])
            stream.flush()
            last=points
            count+=1
            before=f
            if stop.wait(.53):
                break
            landing=normalize(game.frame())
            stop.wait(.55)
        return finish_pause()

if __name__=='__main__':
    print(run())
