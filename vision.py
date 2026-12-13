"""Image measurements are in 661px-wide reference coordinates."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'.deps'))
import cv2
import numpy as np
from dataclasses import dataclass
import math

cv2.setNumThreads(1)
W=661
CX=345.0
CY=666.0
ROOT3=math.sqrt(3)

DIGITS = {
    # A row is a four-bit mask, except for the narrow digit one.
    (15,9,9,9,15):'0', (3,1,1,1,1):'1', (15,1,15,8,15):'2',
    (15,1,15,1,15):'3', (9,9,9,15,1):'4', (15,8,15,1,15):'5',
    (14,8,15,9,15):'6', (15,1,2,4,4):'7', (15,9,15,9,15):'8',
    (15,9,15,1,7):'9'
}

def score(f):
    # Read as many complete digit cells as the score occupies.
    mask=(f[165:273,55:-8,1]<147).astype(np.uint8)
    digits=[]
    for left in range(17,mask.shape[1],49):
        item=mask[:,left:left+49]
        ys,xs=np.nonzero(item)
        if not len(xs):
            if mask[:,left:left+98].any():
                return None
            break
        w=xs.max()-xs.min()+1
        h=ys.max()-ys.min()+1
        if not 47<=h<=55 or not 18<=w<=44 or xs.min()>8:
            return None
        y,x=ys.min(),xs.min()
        vals=item[y+5:y+51:10,x+5:x+w:10]
        key=tuple(int(''.join(map(str,row)),2) for row in vals)
        if key not in DIGITS:
            return None
        digits.append(DIGITS[key])
    return int(''.join(digits)) if digits else None

def normalize(frame):
    h,w=frame.shape[:2]
    if w!=W:
        frame=cv2.resize(frame,(W,round(h*W/w)),interpolation=cv2.INTER_AREA)
    return frame

def start_button(f):
    """Identify the single-player pill. Never use location alone to select a button."""
    if score(f) is not None or abs(len(f)-1242)>12:
        return None
    white=cv2.inRange(f,(241,241,241),(255,255,255))!=0
    if not white[832:1078,175:568].any():
        return None
    black=cv2.inRange(f,(0,0,0),(61,61,61))!=0
    b,g,r=cv2.split(f)
    green=(g>158)&(r<65)&(b<170)&(b>40)
    blue=(b>200)&(r<70)&(g>105)
    def pill(x,y):
        return (white[y-40:y-29,x-112:x+112].mean()>.95
                and white[y+28:y+40,x-112:x+112].mean()>.95
                and green[y-23:y+23,x-111:x-60].sum()>235
                and 580<black[y-25:y+25,x-56:x+103].sum()<3100
                and white[y-25:y+25,x-120:x+120].mean()>.54)
    if pill(331,872) and white[280:390,154:510].sum()>6000:
        return (331,872)
    for y in (941,1036):
        if (pill(410,y) and blue[y-28:y+28,91:155].sum()>320
            and white[y-26:y+27,94:152].mean()>.45
            and (white[243:350,116:548].sum()>2400 or green[397:496,80:577].sum()>3000)):
            return (410,y)
    return None

def piece(f):
    b,g,r=[p.astype(np.int16) for p in cv2.split(f[455:830])]
    purple=(b-g>=11)&(b-r>=10)&(g<105)&(r<115)&(b<175)&(b>=46)
    gold=(r-b>70)&(g-b>48)&(r-g>6)&(r-g<73)&(g>100)&(r>145)&(r<235)&(b<149)
    candidates=[]
    for mask in (purple,gold):
        _,_,stats,centers=cv2.connectedComponentsWithStats(mask.astype(np.uint8))
        for i,(x,y,w,h,area) in enumerate(stats[1:],1):
            if 29<=w<=43 and 29<=h<=43 and 660<area<1275 and abs(w-h)<7:
                px,py=centers[i]
                tail=mask[int(py+43):int(py+90),int(px-13):int(px+13)]
                if tail.size and tail.mean()>.68:
                    candidates.append((abs(area-1060),px,py+455+97.8))
    if not candidates:
        raise ValueError("未识别棋子")
    return min(candidates)[1:]

def target(f,px,py):
    # Take the horizontal midpoint of the top contour at multiple heights.
    y0=325
    close=abs(px-CX)<55
    end=int(py)-(10 if close else 37)
    block=f[y0:end,5:-5].astype(np.int16)
    bg=np.median(block[:,::10,:],axis=1)
    fg=(np.max(abs(block-bg[:,None,:]),axis=2)>7).astype(np.uint8)
    pad=26 if close else 43
    fg[:,max(0,int(px)-5-pad):min(651,int(px)-4+pad)]=0
    if px<320:
        fg[:,:335]=0
    elif px>370:
        fg[:,345:]=0
    fg=cv2.morphologyEx(fg,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    n,labels,stats,_=cv2.connectedComponentsWithStats(fg)
    tops=sorted((y,i) for i,(x,y,w,h,a) in enumerate(stats[1:],1)
                if w>20 and h>10 and a>(195 if close else 550))
    if not tops:
        raise ValueError("未识别目标平台")
    top,idx=tops[0]
    xs=[]
    depth=10 if close else 23
    for row in (labels[top:top+depth]==idx):
        xx=np.flatnonzero(row)
        if len(xx)>=3:
            xs.append(5+(xx[0]+xx[-1])/2)
    tx=float(np.median(xs))
    ty=CY-abs(tx-CX)/ROOT3
    return tx,ty,top+y0,float(np.std(xs))

@dataclass
class Board:
    px:float
    py:float
    tx:float
    ty:float
    top:int
    spread:float

    @property
    def direction(self):
        return 1 if self.tx>self.px else -1

    @property
    def offset(self):
        return self.px+self.tx-2*CX

    @property
    def distance(self):
        a=abs(self.tx-self.px)
        b=(self.py-self.ty)*ROOT3
        return math.hypot(a,b)/math.sqrt(2)

    def __str__(self):
        return (f'P({self.px:.1f},{self.py:.1f}) T({self.tx:.1f},{self.ty:.1f}) '
                f'top={self.top} var={self.spread:.1f} dx={self.offset:+.1f} d={self.distance:.2f}')

def analyze(f):
    px,py=piece(f)
    return Board(px,py,*target(f,px,py))

if __name__=='__main__':
    for path in sys.argv[1:]:
        f=normalize(cv2.imread(path))
        try:
            print(path,score(f),analyze(f))
        except ValueError as e:
            print(path,e)
