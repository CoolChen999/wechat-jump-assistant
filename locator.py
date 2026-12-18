"""Find the game canvas inside a client bitmap; no desktop coordinates or window titles."""
from dataclasses import dataclass
from vision import cv2, np, score, start_button, analyze, W

TOP = 66
HEIGHT = 1176
MIN_WIDTH = 205
MIN_HEIGHT = 340

@dataclass(frozen=True)
class View:
    x: int
    y: int
    width: int
    height: int

    def fits(self, raw):
        h,w=raw.shape[:2]
        return (self.width>=MIN_WIDTH and self.height>=MIN_HEIGHT
                and 0<=self.x<=w-self.width and 0<=self.y<=h-self.height)

    def frame(self,raw):
        if not self.fits(raw):
            raise ValueError('游戏画面超出窗口')
        roi=raw[self.y:self.y+self.height,self.x:self.x+self.width]
        if (self.width,self.height)!=(W,HEIGHT):
            method=cv2.INTER_AREA if self.width>=W and self.height>=HEIGHT else cv2.INTER_LINEAR
            roi=cv2.resize(roi,(W,HEIGHT),interpolation=method)
        return cv2.copyMakeBorder(roi,TOP,0,0,0,cv2.BORDER_CONSTANT,value=(255,255,255))

    def point(self,x,y):
        if not (0<=x<1 and TOP<=y*(TOP+HEIGHT)<TOP+HEIGHT):
            raise ValueError('按压位置不在游戏区域内')
        return (self.x+min(self.width-1,round(self.width*x)),
                self.y+min(self.height-1,round(self.height*(y*(TOP+HEIGHT)-TOP)/HEIGHT)))

def marker(f):
    # Blue outer circle, red inner circle and dark pointer at the bottom of the board.
    band=f[1136:1214,292:370]
    return (cv2.countNonZero(cv2.inRange(band,(216,116,60),(255,202,177)))>320
            and cv2.countNonZero(cv2.inRange(band,(35,35,207),(178,173,255)))>150
            and cv2.countNonZero(cv2.inRange(band,(30,25,25),(153,121,122)))>95)

def scene(f):
    value=score(f)
    if value is None:
        return '菜单' if start_button(f) else None
    try:
        b=analyze(f)
    except (ValueError,cv2.error):
        return None
    if not (abs(b.offset)<65 and 30<b.distance<470 and 3<b.ty-b.top<110 and b.spread<6):
        return None
    strip=f[330:420:12,15:645:12].astype(np.int16)
    if np.mean(np.ptp(strip,axis=1)<14)<.85:
        return None
    return value

def _ring_centers(raw):
    # Undistorted screenshots and stretched mirrors both preserve the two nested colours.
    blue=cv2.inRange(raw,(215,113,58),(255,202,177))
    contours,_=cv2.findContours(blue,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    h,w=raw.shape[:2]
    for contour in contours:
        x,y,bw,bh=cv2.boundingRect(contour)
        if not (15<=bw<=w*.116 and 13<=bh<=h*.075 and .33<=bw/bh<=3):
            continue
        cx=x+bw/2
        cy=y+bh/2
        if cx<4*bw or w-cx<4*bw or cy<14*bh:
            continue
        middle=raw[y+bh//6:y+bh-bh//6,x+bw//6:x+bw-bw//6]
        red=cv2.countNonZero(cv2.inRange(middle,(40,40,207),(182,180,255)))
        if .032<red/(bw*bh)<.235:
            yield cx,cy,bw,bh

def _flat_edges(raw,cx,y):
    if not (0<=y<len(raw)):
        return None
    row=raw[y].astype(np.int16)
    sample=row[cx]
    if min(sample)<88:
        return None
    edges=np.flatnonzero(np.max(abs(row-sample),axis=1)>7)
    i=edges.searchsorted(cx)
    a=int(edges[i-1]+1) if i else 0
    b=int(edges[i]) if i<len(edges) else len(row)
    if b-a>=MIN_WIDTH and abs((a+b)/2-cx)<.03*(b-a)+1:
        return a,b-a
    return None

def _estimate(raw,cx,cy,bw,bh):
    # Refine the initial icon scale with long stretches of the unobstructed sky.
    est=bh*HEIGHT/58
    span=None
    for k in (.69,.64,.72,.78,.84):
        edge=_flat_edges(raw,int(cx),round(cy-est*k))
        if edge and .66*bw*W/58<edge[1]<1.4*bw*W/58:
            span=edge
            break
    if span is None:
        return
    left,width=span
    # The first score digit and the target marker give independent Y anchors.
    start=max(0,round(cy-1.05*est))
    end=round(cy-.57*est)
    if end<=start:
        return
    stripe=raw[start:end,left+round(width*.105):left+round(width*.18),1]
    dark=(stripe<144).sum(axis=1)>=max(1,width//125)
    # A diagonal joint in the game's "7" can lose a row when resampled.
    dark[1:-1]|=dark[:-2]&dark[2:]
    cuts=np.flatnonzero(np.diff(np.r_[False,dark,False].astype(np.int8)))
    for a,b in zip(cuts[::2],cuts[1::2]):
        if not .026*est<b-a<.067*est:
            continue
        mid=start+(int(a)+int(b))/2
        height=round((cy-mid)*HEIGHT/958.5)
        if abs(height-est)>.19*est:
            continue
        uniform=round(width*HEIGHT/W)
        if abs(height-uniform)<=2:
            height=uniform
        top=round(mid-height*150.5/HEIGHT)
        if -2<=top and top+height<=len(raw)+2:
            top=max(0,min(top,len(raw)-height))
            yield View(left,top,width,min(height,len(raw)-top))

def _menus(raw):
    # Use the white button bounding box for menus with a header, toolbar or sidebars.
    whites=cv2.inRange(raw,(234,234,234),(255,255,255))
    contours,_=cv2.findContours(whites,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    for c in contours:
        x,y,w,h=cv2.boundingRect(c)
        if w<95 or h<24 or not 1.3<w/h<6.7:
            continue
        for mx,my in ((331,872),(410,941),(410,1036)):
            sw,sh=w/313,h/95
            left=round(x+w/2-sw*mx)
            top=round(y+h/2-sh*(my-TOP))
            width,height=round(W*sw),round(HEIGHT*sh)
            if left>=-10 and top>=-14 and left+width<=raw.shape[1]+10 and top+height<=len(raw)+16:
                left=max(0,left)
                top=max(0,top)
                yield View(left,top,min(width,raw.shape[1]-left),min(height,len(raw)-top))

def _proposals(raw):
    h,w=raw.shape[:2]
    hg=round(w*HEIGHT/W)
    wg=round(h*W/HEIGHT)
    if abs(h-round(w*1242/W))<=1:
        yield View(0,max(h-hg,0),w,min(hg,h))
    for center in _ring_centers(raw):
        yield from _estimate(raw,*center)
    if hg<=h+1:
        yield View(0,max(h-hg,0),w,min(hg,h))
        yield View(0,max((h-hg)//2,0),w,min(hg,h))
    if wg<=w+1:
        yield View(max((w-wg)//2,0),0,min(wg,w),h)
    if .75<h/w<3:
        yield View(0,0,w,h)

def locate_views(raw,require_marker=True):
    if len(raw)<MIN_HEIGHT or raw.shape[1]<MIN_WIDTH:
        return []
    found=[]
    tried=set()
    def proposals():
        yield from _proposals(raw)
        if not found:
            yield from _menus(raw)
    for view in proposals():
        if view in tried or not view.fits(raw):
            continue
        tried.add(view)
        if any(abs(view.x-old.x)<.12*old.width and abs(view.y-old.y)<.12*old.height
               for old,_ in found):
            continue
        f=view.frame(raw)
        if require_marker and score(f) is not None and not marker(f):
            continue
        value=scene(f)
        if value is not None:
            found.append((view,value))
    return found
