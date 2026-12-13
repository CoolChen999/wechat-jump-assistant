"""Verify a session locally without sending any input to the game."""
import csv
import sys
from pathlib import Path
from vision import cv2, np, score, analyze, normalize

def read_frame(path):
    return normalize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),cv2.IMREAD_COLOR))

def check_session(folder,goal=100000):
    with (folder/'run.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    if not rows:
        raise ValueError('记录为空')
    scores=[int(row['score']) for row in rows]
    for idx,row in enumerate(rows):
        if int(row['jumps'])!=idx:
            raise ValueError(f'第 {idx} 行跳数不连续')
        if idx>0 and not 0<scores[idx]-scores[idx-1]<=100:
            raise ValueError(f'第 {idx} 行分数未增加或变化异常')
    for path in sorted(folder.glob('passed-*.png')):
        value=score(read_frame(path))
        if value!=int(path.stem.split('-')[1]) or value not in scores:
            raise ValueError(f'{path.name} 与记录不符')
    print(f'起始分数 {scores[0]}，最后读数 {scores[-1]}，共确认 {len(rows)-1} 次得分')
    print(f'单跳加 32 分的次数 {sum(b-a==32 for a,b in zip(scores,scores[1:]))}')
    if scores[-1]<goal:
        raise ValueError(f'本段尚未达标，目标 {goal}')
    reached=next(x for x in scores if x>=goal)
    for path in (folder/'check.png',folder/f'goal-{reached}.png'):
        if score(read_frame(path))!=reached:
            raise ValueError(f'{path.name} 与达标读数不符')
    print(f'达标读数 {reached}，两张截图与记录一致')
    if scores[0]!=0:
        print('这是中途开始或续跑的记录。')

def replay(folder):
    # Test the recognizer against the original calibration session only.
    frames=[folder/'start.png']+[folder/f'j{i}.png' for i in range(1,76)]
    expected=0
    for n,path in enumerate(frames):
        if n>0:
            expected+=1 if n==1 else min(32,(n-1)*2)
        frame=read_frame(path)
        value=score(frame)
        v=analyze(frame)
        if value!=expected or abs(v.offset)>(14 if n==1 else 10) or not 65<v.distance<400:
            raise ValueError(f'{path.name} 得分 {value}，参考 {expected}，{v}')
    print(f'通过 {len(frames)} 张实机截图回放')

if __name__=='__main__':
    folder=Path(sys.argv[1])
    if (folder/'start.png').exists():
        replay(folder)
    else:
        check_session(folder,int(sys.argv[2]) if len(sys.argv)>2 else 100000)
