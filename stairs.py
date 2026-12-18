import ctypes as ct
from ctypes import wintypes as wt
import sys
from pathlib import Path
import time
import json
import zipfile
from collections import deque
sys.path.insert(0, str(Path(__file__).parent / "lib"))
import cv2 as cv
import numpy as np
import mss

u = ct.windll.user32
u.SetProcessDPIAware()
cv.setNumThreads(2)
TITLE = "Mini App: Game"
MAX_OFFSET = 296
VERSION = "Landing 3.5.8"

def circle_ball(frame, expected_x, expected_y):
    # Search a small neighbourhood of the predicted ball, independent of hue.
    left = max(14,int(expected_x)-124)
    right = min(588,int(expected_x)+124)
    gray = cv.cvtColor(frame[409:764,left:right,:3],cv.COLOR_BGR2GRAY)
    circles = cv.HoughCircles(cv.GaussianBlur(gray,(5,5),1.3),cv.HOUGH_GRADIENT,
                              1.2,48,param1=65,param2=26,minRadius=39,maxRadius=54)
    if circles is None:
        return []
    found = [(round(float(x))+left,round(float(y))+409) for x,y,r in circles[0]
             if abs(x+left-expected_x)<86 and abs(y+409-expected_y)<105]
    return sorted(found,key=lambda p:abs(p[1]-expected_y)+abs(p[0]-expected_x))[:1]

def boxes(mask):
    for c in cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h = cv.boundingRect(c)
        if w >= 12 and h >= 6:
            yield x+w//2, y+h//2+340, w,h,cv.contourArea(c)/(w*h)

def detect(frame):
    roi = frame[340:795, :,:3]
    hsv = cv.cvtColor(roi,cv.COLOR_BGR2HSV)
    balls = [(x,y) for x,y,w,h,f in boxes(cv.inRange(hsv,(0,0,68),(180,27,255)))
             if 56<w<114 and 51<h<115 and .73<w/h<1.36 and .50<f<.92 and 415<y<755]
    yellow = cv.inRange(hsv,(18,120,49),(38,255,255))
    for x,y,w,h,f in boxes(yellow):
        if 65<w<116 and 58<h<115 and .76<w/h<1.42 and .56<f<.91 and 420<y<720:
            balls.append((x,y))
    dark = cv.inRange(hsv,(0,0,6),(180,89,66))
    for x,y,w,h,f in boxes(dark):
        if 62<w<116 and 58<h<114 and .72<w/h<1.43 and .52<f<.91 and 420<y<715:
            balls.append((x,y))
    # A translucent white mark raises even the darkest channel on a coloured step.
    gray = cv.cvtColor(roi,cv.COLOR_BGR2GRAY)
    low = cv.min(cv.min(roi[:,:,0],roi[:,:,1]),roi[:,:,2])
    kernel = np.ones((1,99),np.uint8)
    contrast = cv.max(cv.morphologyEx(low,cv.MORPH_TOPHAT,kernel),
                      cv.morphologyEx(gray,cv.MORPH_TOPHAT,kernel))
    mask = cv.inRange(contrast,9,255)
    dots = []
    for x,y,w,h,f in boxes(mask):
        if (x<70 or x>532) and hsv[y-340,x,1]>120:
            continue
        if y>565 and (x-w//2<=15 or x+w//2>=586) and 18<h<61 and 15<w<74 and .4<f<.95:
            radius = round(.085*y-24)
            centre = x+w//2-radius if x<301 else x-w//2+radius
            # A sloping edge of a grey tread has the same brightness as its interior.
            inner = min(580,x+w//2+10) if x<301 else max(21,x-w//2-10)
            if abs(centre-301)>236 and int(gray[y-340,x])>max(100,int(gray[y-340,inner])+12):
                dots.append((centre,y))
            continue
        if not (25<w<95 and 7<h<64 and 1.15<w/h<4.9 and .54<f<.92 and 369<y<743):
            continue
        if y>600 and (h<21 or w<43 or w/h<1.28):
            continue
        row = roi[y-340].astype(np.int16)
        sides = [row[i] for i in (x-w//2-5,x+w//2+5) if 0<=i<602]
        if any(min(row[x]-p)>=-6 and max(row[x]-p)>=10 for p in sides):
            dots.append((x,y))
    # Recover pale discs joined to a shadow in the horizontal contrast mask.
    white = cv.inRange(hsv,(0,0,199),(180,45,255))
    for x,y,w,h,f in boxes(white):
        if not (580<y<742 and 43<w<84 and 20<h<59 and 1.27<w/h<2.45 and .60<f<.89):
            continue
        if x-w//2<16 or x+w//2>585:
            continue
        row = gray[y-340]
        surround = max(int(row[x-w//2-4]),int(row[x+w//2+4]))
        if int(row[x])>surround+11:
            dots = [(a,b) for a,b in dots if abs(b-y)>14 or abs(a-x)>44]
            dots.append((x,y))
    # A clipped disc has no darker neighbour on its outer side.
    for x,y,w,h,f in boxes(cv.inRange(hsv,(0,0,222),(180,35,255))):
        # Grey stairs can merge with the disc at the lower threshold.
        if (610<=y<=730 and 56<=x<=546 and 48<=w<=79 and 25<=h<=51
                and 1.38<w/h<2.18 and .62<f<.84):
            row = gray[y-340]
            if int(row[x])>max(int(row[x-w//2-4]),int(row[x+w//2+4]))+14:
                dots = [(a,b) for a,b in dots if abs(b-y)>13 or abs(a-x)>38]
                dots.append((x,y))
        if 605<=y<=730 and (x<56 or x>546) and 22<=w<=79 and 22<=h<=57 and .48<f<.92:
            inner = x+(w//2+7)*(1 if x<301 else -1)
            if int(gray[y-340,x])-int(gray[y-340,inner])>=14:
                radius = round(.085*y-24)
                centre = x+(w//2-radius)*(1 if x<301 else -1)
                dots.append((min(586,max(16,centre)),y))
    spikes = []
    hazard = cv.inRange(hsv,(118,80,32),(159,255,240))
    # Red cones fade toward grey during the palette transition.
    b,g,r = cv.split(roi)
    redness = cv.subtract(r,cv.max(g,b))
    red = cv.inRange(redness,12,255) & cv.inRange(r,39,255)
    red = cv.morphologyEx(red,cv.MORPH_CLOSE,np.ones((3,3),np.uint8))
    hazard |= red
    # Keep the blue stair riser from joining adjacent purple cones.
    blue = cv.inRange(hsv,(99,110,32),(117,255,169))
    blue = cv.subtract(blue,cv.morphologyEx(blue,cv.MORPH_OPEN,np.ones((1,85),np.uint8)))
    # Blue cones occur on neutral stairs. On cyan stairs the shadow is blue too.
    if yellow[80:330].mean()>1 or np.median(hsv[230:320,:,1])<85:
        hazard |= blue
    for contour in cv.findContours(hazard,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        left,top,w,h = cv.boundingRect(contour)
        if not (13<w<235 and 16<h<95 and w<4.5*h):
            continue
        crop = hazard[top:top+h,left:left+w]
        tip = crop[:max(2,h//4)].mean()
        base = crop[h*2//3:h*9//10].mean()
        if base>90 and tip<base*.78 and .22<cv.contourArea(contour)/(w*h)<.81:
            spikes.append((left+w//2,340+top+h-1,w))
    return balls,sorted(dots,key=lambda p:-p[1]),spikes

class Obstacles:
    def __init__(self):
        self.tracks = []
        self.missing = {}

    def update(self, spikes, camera, dt, speed):
        # Register against the centre of each stair and compensate for perspective.
        old = self.tracks.copy()
        self.tracks = []
        gaps = {}
        for x,y,w in spikes:
            scale = max(.55,(y+40)/710)
            lane = (x-301)/scale + camera
            def distance(track):
                a,b,v,width = track
                return abs(a+v*dt-lane)+1.6*abs(y-b-speed*dt)+abs(width-w)*.3
            match = min(old,key=distance,default=None)
            velocity = 0
            if match and .004<dt<.16 and distance(match)<45:
                old.remove(match)
                elapsed = dt+self.missing.get(match,0)
                measured = match[2]+(lane-match[0]-match[2]*dt)/elapsed
                alpha = min(.65,dt*14)
                velocity = (1-alpha)*match[2]+alpha*float(np.clip(measured,-530,530))
            self.tracks.append((lane,y,velocity,w))
        for track in old:
            age = self.missing.get(track,0)+dt
            a,b,v,width = track
            if age<.158 and b<752:
                predicted = (a+v*dt,b+speed*dt,v,width)
                gaps[predicted] = age
                self.tracks.append(predicted)
        self.missing = gaps

    def choose(self, x, y, camera, speed, bx, target_velocity=0):
        horizon = float(np.clip((734-y)/max(120,speed),.025,.38))
        zones = []
        for lane,sy,v,w in self.tracks:
            if abs(sy-y-9)>21:
                continue
            now = 301+(lane-camera)*max(.55,(sy+40)/710)
            scale = max(.55,(sy+40)/710)
            drift = v*scale if abs(v)>55 else 0
            future = now+drift*horizon
            # Compare in the moving disc's reference frame.
            approach = now+target_velocity*scale*horizon
            margin = w/2+22+min(8,abs(drift)*.025)
            zones.append((min(approach,future)-margin,max(approach,future)+margin))
        def free(p):
            return all(p<lo or p>hi for lo,hi in zones)
        if free(x):
            return x
        scale = (y+40)/710
        centre = 301-camera*scale
        options = [p for p in range(20,583,3) if abs(p-centre)<=279*scale and free(p)]
        return min(options,key=lambda p:abs(p-x)+.35*abs(p-bx),default=bx)

class Pilot:
    def bypass(self,bx,by,dots,spikes,camera,now,rising):
        # Follow the same opening in stair coordinates until the bounce.
        lock = getattr(self,"opening",None)
        if lock and (now-lock[2]>.42 or (rising and by<590 and lock[3]>=600)):
            self.opening = lock = None
            self.target = self.contact = None
            self.guarded = False
        if not lock:
            mark = next(((x,y) for x,y in dots if 614<=y<=685),None)
            if not mark or (by>565 and not (rising and by<=625 and mark[1]<=642)):
                return None
            x,y = mark
            world = (x-301)*710/(y+40)+camera
            if abs(world)<220:
                return None
            side = 1 if world>0 else -1
            row_y = y+12
        else:
            centre,row_y,start,peak = lock
            self.opening = (centre,row_y,start,max(peak,by))
        row = sorted((a,b,w) for a,b,w in spikes if abs(b-row_y)<=24 and 30<=w<=60)
        if not lock:
            if len(row)<2 or min(abs(a-x) for a,b,w in row)>106:
                return None
            speeds = [side*v for a,b,v,w in self.obstacles.tracks
                      if abs(b-row_y)<20 and 0<side*(world-a)<170]
            if not speeds or np.median(speeds)<(48 if abs(world)>265 else 75):
                return None
        options = []
        for (a,b,w),(c,d,h) in zip(row,row[1:]):
            if abs(b-d)>7 or c-a-(w+h)/2<100:
                continue
            mid = (a+w/2+c-h/2)/2
            lane = (mid-301)*710/(b+40)+camera
            if abs(lane)>240 or (lock and abs(lane-centre)>45):
                continue
            if not lock and abs(mid-bx)>135:
                continue
            options.append((abs(lane-centre) if lock else abs(mid-bx),lane,b,mid))
        if not options:
            # A cone hidden by the ball can create a false opening for one frame.
            if lock and any(abs((a-301)*710/(b+40)+camera-centre)<42 for a,b,w in row):
                self.opening = None
                self.target = self.contact = None
                self.guarded = False
                self.motion.clear()
                self.velocity = 0
                return None
            if lock:
                self.action = "gap_hold"
                return 0
            return None
        _,lane,b,mid = min(options)
        self.opening = (lane,b,start if lock else now,max(peak,by) if lock else (0 if rising else by))
        self.action = "safe_gap"
        self.selected = (mid,b-12)
        if by>=620 or now-self.last_sent<.05:
            return 0
        return round(float(np.clip(lane/(1.32*self.gain)-self.offset,-55,55)))

    def __init__(self):
        self.prev = []
        self.speed = 290
        self.last = time.perf_counter()
        self.offset = 0
        self.obstacles = Obstacles()
        self.last_y = 720
        self.target = None
        self.seen_at = 0
        self.target_y = 0
        self.moved_at = 0
        self.upcoming = None
        self.next_world = None
        self.avoid_side = 0
        self.avoid_count = 0
        self.last_camera = 0
        self.gain = .83
        self.samples = deque(maxlen=17)
        self.motion = deque(maxlen=9)
        self.velocity = 0
        self.edge = None
        self.anchor = None
        self.contact = None
        self.correction = 0
        self.last_cone = None
        self.guarded = False
        self.clearance_side = 0
        self.action = "hold"
        self.edge_candidate = None
        self.edge_time = 0
        self.last_dx = 0
        self.last_sent = 0
        self.selected = None

    def filter_marks(self,dots,now,spikes=()):
        # On pale stairs a complete row can reveal the landing lane before
        # the disc is visible. Ignore shadow marks far below the cone bases.
        line = sorted((a,b,w) for a,b,w in spikes if 640<=b<=696 and 36<=w<=51)
        # A clipped outer cone can leave five visible. Confirm the same
        # interior opening on two frames before abandoning the edge.
        old_gap = getattr(self,"partial_gap",None)
        self.partial_gap = None
        if len(line)==5 and max(b for a,b,w in line)-min(b for a,b,w in line)<=5:
            b = line[0][1]
            openings = [(a+c)//2 for (a,_,w),(c,_,h) in zip(line,line[1:])
                        if 105<c-a-(w+h)/2<145]
            if len(openings)==1 and not any(614<=y<=730 for x,y in dots):
                mid = openings[0]
                self.partial_gap = (mid,b,now)
                if old_gap and now-old_gap[2]<.09 and abs(mid-old_gap[0])<16 and 0<b-old_gap[1]<26:
                    dots = [(mid,b-13)]+dots
        if len(line)>=6 and max(b for a,b,w in line)-min(b for a,b,w in line)<=6:
            base = line[0][1]
            gaps = [(a+c)//2 for (a,_,w),(c,_,h) in zip(line,line[1:])
                    if 100<c-a-(w+h)/2<150]
            inferred = None
            if len(gaps)==1:
                inferred = gaps[0]
            elif len(line)==8 and all(q[0]-p[0]<75 for p,q in zip(line,line[1:])):
                if line[0][0]<95 and line[-1][0]<495:
                    inferred = line[-1][0]+round(1.9*line[-1][2])
                elif line[-1][0]>507 and line[0][0]>107:
                    inferred = line[0][0]-round(1.9*line[0][2])
            if inferred is not None and not any(abs(y-base+13)<14 for x,y in dots):
                dots = [(inferred,base-13)]+[(x,y) for x,y in dots if y<614]
        # Shadow boundaries can mimic a disc right beside a cone base.
        dots = [(x,y) for x,y in dots if not (614<=y<=738 and any(
            abs(b-y-14)<13 and abs(a-x)<w/2+28 for a,b,w in spikes))]
        self.last_marks = getattr(self,'current_marks',([],0))
        self.current_marks = (dots,now)
        # On rebound the departing stair can still produce a bright patch.
        # Prefer a disc verified on consecutive frames between two cone bases.
        if self.last_y>=605 and any(700<=y<=730 for x,y in dots):
            old_marks,stamp = self.last_marks
            for px,py in dots:
                if not (614<=py<=660 and now-stamp<.09 and
                        any(abs(a-px)<20 and 0<py-b<21 for a,b in old_marks)):
                    continue
                offsets = [a-px for a,b,w in spikes if abs(b-py-11)<11 and 29<=w<=56]
                if any(-105<a<-60 for a in offsets) and any(60<a<105 for a in offsets):
                    dots = [(px,py)]+[(x,y) for x,y in dots if y<614]
                    break
        # Follow the next tread behind the landing filter, including frames
        # where the ball is hidden. Only promote it after a visible rebound.
        old = getattr(self,"preview_disc",None)
        for x,y in dots:
            if not (45<=x<=557 and 562<=y<=660):
                continue
            if old and 0<now-old[2]<.09 and abs(x-old[0])<28 and 0<y-old[1]<23:
                self.preview_disc = (x,y,now,old[3]+1,old[4])
                break
            if 562<=y<=611:
                self.preview_disc = (x,y,now,1,y)
                break
        if self.target is not None and now-self.seen_at<.26 and self.target_y>=635:
            # Reject a different tread appearing above a committed landing.
            dots = [(x,y) for x,y in dots if not (614<=y<self.target_y-18)]
        interior = [(x,y) for x,y in dots if 45<=x<=557]
        if any(614<=y<=730 for x,y in interior):
            self.edge_candidate = None
            return interior
        for x,y in dots:
            if not (15<=x<=587 and (x<45 or x>557) and 580<=y<=730):
                continue
            old = self.edge_candidate
            self.edge_candidate = (x,y)
            age = now-self.edge_time
            self.edge_time = now
            row = [abs(a-x) for a,b,w in spikes if abs(b-y-13)<10 and 33<=w<=55]
            supported = len(row)>=4 and 65<=min(row)<=115 and y<680
            if supported or (old and age<.09 and abs(x-old[0])<27 and 0<y-old[1]<28):
                interior.append((x,y))
            break
        return sorted(interior,key=lambda p:-p[1])

    def smooth(self,dx,now,source):
        if not dx:
            return 0
        if self.action not in ("guard","escape","corridor"):
            if abs(dx)<=5:
                self.action = "deadband"
                return 0
            if dx*self.last_dx<0 and now-self.last_sent<(.15 if abs(dx)<=15 else .095) and abs(dx)<48:
                self.action = "reverse_hold"
                return 0
        limit = 52 if source=="projected" else 98
        dx = max(-limit,min(limit,dx))
        self.last_dx,self.last_sent = dx,now
        return dx

    def missing_mark(self,bx,by,spikes,now):
        # Keep the ball on its current side of a cone pair when the bonus disappears.
        if by>628 or now-self.moved_at<.045:
            return 0
        row = [(a,b,w) for a,b,w in spikes if 633<=b<=752 and 29<=w<=60]
        if not row:
            return 0
        a,b,w = min(row,key=lambda p:abs(p[0]-bx))
        if not any(30<abs(c-a)<70 and abs(d-b)<9 for c,d,_ in row):
            return 0
        side = self.clearance_side or (1 if bx>a else -1)
        if not 0<side*(bx-a)<w/2+68:
            return 0
        if any(0<side*(c-bx)<104 for c,_,_ in row):
            return 0
        self.clearance_side = side
        distance = w/2+68-abs(bx-a)
        change = side*min(42,round(distance/self.gain))
        self.moved_at = now
        return int(np.clip(self.offset+change,-MAX_OFFSET,MAX_OFFSET))-self.offset

    def guard_landing(self,bx,by,spikes,now,dots=()):
        # A descending ball can obscure the disc. Track the adjacent cone bases
        # in the landing row, excluding both the next stair and the one below.
        if not 495<=by<=667 or self.target is None or now-self.seen_at>.36:
            self.last_cone = None
            return None
        row = min(751,self.target_y+self.speed*(now-self.seen_at)+12)
        candidates = [(x,y,w) for x,y,w in spikes
                      if 652<=y<=756 and abs(y-row)<34 and 28<=w<=112]
        if not candidates:
            return None
        x,y,w = min(candidates,key=lambda p:abs(p[0]-bx)-p[2]/2)
        old = self.last_cone
        self.last_cone = x,y,now
        if old is None or abs(old[0]-x)>30 or not .005<now-old[2]<.12:
            return None
        if y<680 or now-self.moved_at<.050:
            return None
        side = 1 if bx>x else -1
        closing = np.clip(side*(x-old[0])/(now-old[2]),0,190)
        remaining = min(.14,max(0,753-y)/max(self.speed,145))
        gap = abs(bx-x)-w/2-closing*remaining
        # Allow for inward projection during the last part of the descent.
        outer = side*(bx-301)>115 and 515<=by<620 and y>=695
        if outer:
            if self.guarded and now-self.last_sent<.09 and gap>=40:
                return 0
            gap -= min(16,(667-by)*.13)
        if gap>=53:
            return None
        if any(0<(a-bx)*side<width/2+64 for a,_,width in candidates):
            return None
        change = side*min(24,max(4,round((56-gap)/self.gain)))
        if outer:
            for mx,my in dots:
                if abs(my+14-y)<9 and 0<side*(mx-bx)<36 and 72<side*(mx-x)<110:
                    correction = round((side*(mx-bx)+min(12,(667-by)*.1))/(1.32*self.gain))
                    change = side*min(24,max(abs(change),correction))
                    break
        change = int(np.clip(self.offset+change,-MAX_OFFSET,MAX_OFFSET))-self.offset
        self.moved_at = now
        self.guarded = True
        return change

    def landing_adjustment(self, bx, by, spikes, now):
        # Use the cone on the same tread as a reference when the ball hides the mark.
        if self.contact is None or now-self.moved_at<.041:
            return 0
        mark,cone,base,width,stamp = self.contact
        elapsed = now-stamp
        if not 0<elapsed<.265:
            return 0
        expected_y = base+self.speed*elapsed
        shift = self.last_camera-self.contact_camera
        matches = [(x,y,w) for x,y,w in spikes if abs(y-expected_y)<24
                   and abs(w-width)<15 and abs(x-cone+shift)<48]
        if not matches:
            return 0
        x,y,w = min(matches,key=lambda p:abs(p[0]-cone+shift)+abs(p[1]-expected_y))
        projected = x+(mark-cone)*(y+40)/(base+40)
        # Never steer into the cone to recover a partially occluded bonus.
        side = 1 if mark>cone else -1
        gap = side*(bx-x)-w/2
        delta = projected-bx
        if gap<39:
            delta = side*max(42-gap,side*delta)
        if side*delta<0 and side*self.offset>245 and side*self.velocity>70:
            return 0
        if abs(delta)<5 or abs(delta)>100:
            return 0
        limit = 20 if gap<39 else 10
        change = round(float(np.clip(.55*delta,-limit,limit)))
        correction = int(np.clip(self.correction+change,-42,42))
        change = correction-self.correction
        self.correction = correction
        self.moved_at = now
        return change

    def steer(self,ball,dots,spikes,now=None):
        # Filtering, steering and diagnostics must share one frame timestamp.
        if now is None:
            now = time.perf_counter()
        self.action = "hold"
        self.selected = None
        dt = now-self.last
        rates = [(y-b)/dt for x,y in dots for a,b in self.prev
                 if .003<dt<.15 and abs(x-a)<22 and 485<y<725 and 0<y-b<65]
        if rates:
            self.speed = .8*self.speed+.2*min(1050,float(np.median(rates)))
        self.prev,self.last = dots,now
        bx,by = ball
        if 480<=by<=540 and abs(self.offset)>55 and now-self.moved_at>.092:
            measured = (bx-301)/self.offset
            if .68<measured<1.02:
                self.samples.append(measured)
                self.gain = float(np.median(self.samples))
        camera = .32*(bx-301)
        shifted = abs(camera-self.last_camera)>9
        self.last_camera = camera
        self.obstacles.update(spikes,camera,dt,self.speed)
        if by>628:
            if (self.target is not None and now-self.seen_at<.14 and self.target_y>=690
                    and abs(self.velocity)<55 and abs(self.offset-self.target)<12):
                self.settled = (self.target,self.offset,now)
            for px,py in dots:
                if 582<=py<=627:
                    self.edge = ((px-301)*710/(py+40)+camera,py,now)
                    nearby = [(a,b) for a,b,w in spikes if abs(b-py-8)<17 and 48<abs(a-px)<160]
                    self.anchor = None
                    if nearby:
                        a,b = min(nearby,key=lambda pair:abs(pair[0]-px))
                        self.anchor = (a,b,(px-a)*710/(py+40),now)
                    break
        # Remember the next disc before it can be covered by the ball.
        for px,py in dots:
            if 503<=py<=613:
                # The tread narrows with distance. Store the mark in stair coordinates.
                projected = (px-301)*110/(.276*py-73)+camera
                self.upcoming = (projected,py,now)
                break
        # Keep aiming at the landing spot until the ball is over it.
        descending = by > self.last_y
        rising = by < self.last_y
        preview = getattr(self,"preview_disc",None)
        if (preview and preview[2]==now and preview[3]>=3 and preview[1]-preview[4]>=15
                and 614<=preview[1]<=660 and self.last_y>=605 and by<=585
                and self.last_y-by>=30 and self.target is not None and self.target_y>=690):
            px,py = preview[:2]
            row = [abs(a-px) for a,b,w in spikes if abs(b-py-11)<13 and 25<=w<=60]
            if row and 55<=min(row)<=110:
                self.target = self.contact = self.last_cone = None
                self.motion.clear()
                self.guarded = False
                self.velocity = self.correction = self.clearance_side = 0
                self.avoid_count = self.avoid_side = 0
                dots = [(px,py)]+[(a,b) for a,b in dots if b<614]
                self.promoted_at = now
        if rising and self.last_y>=610 and by<590 and now-self.seen_at>.15:
            self.target = self.contact = None
            self.motion.clear()
            self.velocity = self.correction = self.clearance_side = 0
            self.guarded = False
        self.last_y = by
        bypass = self.bypass(bx,by,dots,spikes,camera,now,rising)
        if bypass is not None:
            return bypass
        if rising or by>667:
            self.guarded = False
            self.last_cone = None
        if not rising:
            # A narrow opening needs one stable centre, not alternating evasions.
            if 495<=by<=665 and self.target is not None and now-self.seen_at<.32:
                row_y = self.target_y+(now-self.seen_at)*self.speed+11
                prior = getattr(self,"gap_sample",None)
                if prior and 0<now-prior[0]<.09:
                    row_y = prior[1]+min(22,(now-prior[0])*330)
                row = [(a,w) for a,b,w in spikes if b>=670 and abs(b-row_y)<22]
                left = max((a+w/2 for a,w in row if a<bx),default=None)
                right = min((a-w/2 for a,w in row if a>bx),default=None)
                if left is not None and right is not None and 75<right-left<155:
                    centre = (left+right)/2
                    # Measure both sides in stair coordinates so camera motion
                    # from a drag doesn't look like lateral stair motion.
                    base = float(np.median([b for a,b,w in spikes if b>=670 and abs(b-row_y)<22]))
                    scale = (base+40)/710
                    lane = (centre-301)/scale+camera
                    velocity = 0
                    if prior and .008<now-prior[0]<.09 and 0<base-prior[1]<32 and abs(lane-prior[2])<23:
                        velocity = .45*prior[3]+.55*(lane-prior[2])/(now-prior[0])
                    self.gap_sample = (now,base,lane,velocity)
                    self.action = "corridor"
                    self.selected = (centre,base-11)
                    if abs(velocity)>55 and by<620:
                        lead = float(np.clip(velocity*min(.105,max(0,752-base)/330),-20,20))
                        error = centre-bx+lead
                        if error*velocity>0 and abs(error)>9:
                            if now-self.moved_at<.049:
                                return 0
                            self.action = "moving_gap"
                            self.moved_at = now
                            return round(float(np.clip(error*.76,-30,30)))
                    if now-self.moved_at<.065 or abs(centre-bx)<8:
                        return 0
                    self.moved_at = now
                    return round(float(np.clip((centre-bx)*.55,-12,12)))
            guard = self.guard_landing(bx,by,spikes,now,dots)
            if guard is not None:
                self.action = "guard"
                return guard
            if self.guarded:
                return 0
            # Finish one short drag to a stable disc even when its contrast
            # disappears under the shadow. Never override corridor or guard.
            if (520<=by<=593 and self.target is not None and self.target_y>=642
                    and now-self.seen_at<.165 and abs(self.velocity)<45
                    and now-self.last_sent>.068 and len(self.motion)>=3
                    and now-getattr(self,"fine_at",-1)>.24):
                samples = [a for stamp,a in self.motion if now-stamp<.28]
                if len(samples)>=3 and max(samples)-min(samples)<13:
                    lane = float(np.median(samples))
                    side = 1 if lane>0 else -1
                    error = side*(lane*1.024-self.offset)
                    visible = [x for x,y in dots if 614<=y<=730]

                    blocked = any(675<=b<=755 and 0<side*(a-bx)<w/2+72 for a,b,w in spikes)
                    if (85<abs(lane)<232 and 18<error<37 and not blocked
                            and not visible):
                        self.action = "finish_disc"
                        self.fine_at = self.moved_at = now
                        return side*min(20,round(error))
        if not rising and 520<=by<=667 and self.contact is not None and not any(614<=y<=730 for _,y in dots):
            self.action = "landing"
            return self.landing_adjustment(bx,by,spikes,now)
        if by>628:
            self.clearance_side = 0
            self.contact = None
            self.correction = 0
            self.target = None
            self.motion.clear()
            self.velocity = 0
            self.avoid_count = self.avoid_side = 0
            if self.upcoming and now-self.upcoming[2]<.32:
                self.next_world = self.upcoming
            return 0
        targets = [(x,y) for x,y in dots if 614<=y<=730]
        if not targets and (self.target is None or now-self.seen_at>.22):
            # Give a clipped disc time to emerge before committing to either
            # end of a long row on the upward part of the bounce.
            if rising and sum(633<=b<=659 and 33<=w<=55 for a,b,w in spikes)>=4:
                self.action = "scan_edges"
                return 0
            escape = self.missing_mark(bx,by,spikes,now)
            if escape:
                self.action = "escape"
                return escape
        if targets:
            x,y = targets[0]
            world = (x-301)*710/(y+40)+camera
            old,stamp = getattr(self,'last_marks',([],0))
            confirmed = (now-stamp<.10 and any(abs(a-x)<18 and 0<y-b<26 for a,b in old)
                         and any(abs(b-y-14)<12 and 65<abs(a-x)<125 for a,b,w in spikes)
                         and not any(abs(b-y-14)<12 and abs(a-x)<50 for a,b,w in spikes))
            if confirmed and self.target is not None and abs(world-self.target)>=60:
                self.target = self.contact = None
                self.guarded = False
            if self.target is not None and not rising and abs(world-self.target)>80:
                self.action = "reject_jump"
                return 0
            if self.target is None or y<self.target_y-35 or now-self.seen_at>.18:
                self.motion.clear()
                self.velocity = 0
                self.target = world
            elif abs(world-self.target)<60:
                self.target += .7*(world-self.target)
            else:
                return 0
            self.motion.append((now,world))
            t0,x0 = self.motion[0]
            if now-t0>.085 and not shifted:
                rate = (world-x0)/(now-t0)
                self.velocity = float(np.clip(rate,-330,330)) if abs(rate)>44 else 0
            self.target_y,self.seen_at = y,now
            if y>=636:
                nearby = [(a,b,w) for a,b,w in spikes if abs(b-y-10)<16 and 40<abs(a-x)<155]
                if nearby:
                    a,b,w = min(nearby,key=lambda p:abs(p[0]-x)-p[2]/2)
                    self.contact = (x,a,b,w,now)
                    self.contact_camera = camera
        elif self.target is not None and now-self.seen_at<.32:
            y = self.target_y+self.speed*(now-self.seen_at)
        elif rising and self.edge and now-self.edge[2]<.23:
            self.target,self.target_y,self.seen_at = self.edge
            y = self.target_y+self.speed*(now-self.seen_at)
        elif rising and self.next_world:
            world,py,stamp = self.next_world
            y = min(671,py+self.speed*(now-stamp))
            if now-stamp>.38 or y<596:
                return 0
            self.target,self.target_y,self.seen_at = world,y,now
        else:
            return 0
        if y>731 or now-self.moved_at<.035:
            return 0
        scale = (y+40)/710
        if not targets and self.anchor and abs(self.target)>202:
            # The adjacent cone on a sliding stair is a landmark when the disc leaves the frame.
            ax,ay,gap,stamp = self.anchor
            nearby = [(a,b) for a,b,w in spikes if abs(b-y-9)<22 and abs(a-ax)<58]
            if nearby and now-stamp<.17:
                a,b = min(nearby,key=lambda pair:abs(pair[0]-ax))
                landmark = (a-301)/scale+camera+gap
                # A one-cone jump usually means the actual neighbour was hidden.
                if abs(landmark-self.target)<34:
                    self.anchor = (a,b,gap,now)
                    self.target = landmark
                    self.target_y,self.seen_at = b-9,now
        lead = min(.21,now-self.seen_at+max(0,734-y)/max(135,self.speed))
        predicted = self.target+self.velocity*lead
        # Avoid cutting across the inside cone as an outer disc slides back.
        if abs(self.target)>145 and self.target*self.velocity<0:
            predicted = self.target+float(np.clip(self.velocity*lead,-12,12))
        x = 301+(predicted-camera)*scale
        safe_x = self.obstacles.choose(x,y,camera,self.speed,bx,self.velocity)
        if (targets and abs(targets[0][0]-bx)<12 and abs(x-bx)<14
                and abs(safe_x-x)>60 and not any(abs(b-y-12)<22 for a,b,w in spikes)):
            safe_x = x
        # A fresh, centred opening takes precedence over stale obstacle tracks.
        if targets and abs(targets[0][0]-bx)<16 and abs(x-bx)<20:
            row = [a for a,b,w in spikes if abs(b-y-14)<10 and 35<=w<=54]
            if (any(68<bx-a<110 for a in row) and any(68<a-bx<110 for a in row)
                    and all(abs(a-bx)>67 for a in row)):
                safe_x = x
        self.selected = (x,y)
        if abs(predicted)>215 and safe_x!=x and abs(safe_x-x)>110:
            # Do not cross the entire obstacle row to chase a gap on the opposite side.
            safe_x = x
        # Estimate an absolute cursor position, even when the last input is still rendering.
        goal = predicted/(1.32*self.gain)
        self.action = "aim" if targets else "predict"
        side = int(np.sign(safe_x-x))
        if side and side==self.avoid_side and not shifted:
            self.avoid_count += 1
        else:
            self.avoid_count = int(bool(side))
        self.avoid_side = side
        if self.avoid_count>=2 and abs(safe_x-x)>6:
            self.action = "avoid"
            goal += (safe_x-x)/(scale*1.10)
        elif not shifted and now-self.moved_at>.075 and targets and abs(bx-301-self.gain*self.offset)<10:
            # Final image feedback compensates for projection near the outer lanes.
            residual = (x-301)/scale-(bx-301)
            if abs(residual)<22:
                goal = self.offset+.62*residual
        # In the intermediate lanes, the airborne gain overestimates the
        # displacement at contact. Keep the correction through brief occlusion.
        if (self.action in ("aim","predict") and 665<=y<=731
                and descending and by>=490 and 78<=abs(predicted)<=138 and abs(self.velocity)<65
                and now-self.seen_at<.105 and abs(goal-self.offset)<35
                and abs(safe_x-x)<5 and len(self.motion)>=3):
            goal = predicted/(1.32*self.gain)*1.145
            # Blend toward measured near-contact gain only for stable discs.
            last_disc = getattr(self,"settled",None)
            repeat = last_disc and now-last_disc[2]<.8 and abs(predicted-last_disc[0])<18
            if not repeat and targets and abs(self.velocity)<45 and abs(targets[0][0]-x)<9:
                goal += float(np.clip(1.05*predicted-goal,-5,5))
            self.action = "align_mid"
        # Near touchdown the ball projects inward as it drops. Use the
        # visible disc and recent screen drift once the drag has rendered.
        if (targets and not rising and by>=518 and y>=692 and abs(bx-301)>115
                and now-self.last_sent>.075 and self.action=="aim"
                and abs(self.velocity)<75 and abs(targets[0][0]-x)<18):
            side = 1 if bx>301 else -1
            gap = side*(targets[0][0]-bx)
            blocked = any(abs(b-y-14)<17 and 0<side*(a-bx)<w/2+85 for a,b,w in spikes)
            if not blocked and -3<=gap<=45:
                drift = min(10,max(0,(738-y)*.26))
                extra = min(22,max(0,round((gap+drift)/(1.32*self.gain))))
                goal = self.offset+side*extra
                self.action = "edge_align"
        # Estimate contact from a stable disc in stair coordinates. Use
        # an absolute drag goal so late corrections cannot accumulate.
        if (targets and descending and 505<=by<=588 and 689<=y<=721
                and self.action in ("aim","edge_align","align_mid")
                and abs(self.velocity)<45 and abs(safe_x-x)<5 and len(self.motion)>=3
                and 80<=abs(predicted)<=240 and abs(predicted-self.offset)<40
                and abs(x-targets[0][0])<9 and now-self.last_sent>.055):
            side = 1 if predicted>0 else -1
            if not any(abs(b-y-14)<18 and 0<side*(a-x)<w/2+60 for a,b,w in spikes):
                contact = predicted*(1.05 if abs(predicted)>138 else 1.04)
                correction = min(14,side*(contact-goal))
                if correction>0 and side*(contact-self.offset)>8:
                    goal += side*correction
                    self.action = "centre_disc"
        # An outward-moving wall can leave only the edge lane available.
        # Use the wall's motion while the disc estimate is still warming up.
        if abs(self.target)>250 and self.offset*self.target>0 and abs(self.offset)>215:
            direction = 1 if self.target>0 else -1
            outward = [v*direction for a,b,v,w in self.obstacles.tracks
                       if abs(b-y-12)<22 and 50<(self.target-a)*direction<165]
            if outward and np.median(outward)>85:
                goal = direction*max(abs(goal),min(MAX_OFFSET,abs(self.target)+min(24,np.median(outward)*.14)))
        goal = float(np.clip(goal,-MAX_OFFSET,MAX_OFFSET))
        # Keep a settled drag through the rebound when both discs share a lane.
        settled = getattr(self,"settled",None)
        if (settled and now-settled[2]<.68 and self.action in ("aim","predict","align_mid","centre_disc")
                and abs(predicted-settled[0])<11 and abs(self.offset-settled[1])<6
                and abs(self.velocity)<45 and abs(safe_x-x)<5 and y<710):
            self.action = "same_lane"
            return 0
        error = goal-self.offset
        if abs(error)<2.5:
            return 0
        limit = 166 if rising or by<530 else 30
        if targets and confirmed:
            if by<545 and y<704 and abs(error)>65:
                limit = 85
        if y>689 and not rising and by>=545:
            limit = 12
        self.moved_at = now
        return round(float(np.clip(error,-limit,limit)))

class BallTracker:
    def __init__(self, now):
        self.last_seen = now
        self.last_air = now
        self.previous_dot = None
        self.confirmations = 0
        self.source = "waiting"

    def locate(self, frame, balls, dots, expected, last_y, now):
        # A disc crosses the landing row from y=611 to y=753 during one jump.
        row = next(((x,y) for x,y in dots if 616<=y<=729), None)
        estimate = last_y
        if row:
            x,y = row
            phase = (y-670)/65
            estimate = min(662,round(492+160*phase**2))
            if self.previous_dot:
                px,py,stamp = self.previous_dot
                if 0<now-stamp<.10 and 0<y-py<33 and abs(x-px)<78:
                    self.confirmations += 1
                else:
                    self.confirmations = 0
            self.previous_dot = x,y,now
        else:
            self.confirmations = 0
        # Reject landing markers and the ball's shadow below the active jump.
        candidates = [(x,y) for x,y in balls if y<668 and abs(x-expected)<195]
        self.source = "colour"
        if not candidates and frame is not None and now-self.last_seen>.035:
            candidates = [p for p in circle_ball(frame,expected,estimate) if p[1]<668]
            self.source = "circle"
        if candidates:
            self.last_seen = self.last_air = now
            return min(candidates,key=lambda p:abs(p[0]-expected)+.6*abs(p[1]-estimate))
        if row and self.confirmations>=2 and now-self.last_air<.67:
            self.source = "projected"
            return round(expected),estimate
        self.source = "waiting"
        return None

def save_round(folder,reason,trace):
    current = folder/"last-round.log"
    previous = folder/"previous-round.log"
    pending = folder/"last-round.tmp"
    pending.write_text("\n".join([VERSION+" | "+reason,*trace]),encoding="utf-8")
    if current.exists():
        backup = folder/"previous-round.tmp"
        if previous.exists():
            previous.replace(folder/"third-round.log")
        backup.write_bytes(current.read_bytes())
        backup.replace(previous)
    pending.replace(current)

def rect(hwnd):
    r = wt.RECT()
    u.GetWindowRect(hwnd,ct.byref(r))
    return r.left,r.top,r.right-r.left,r.bottom-r.top

class Diagnostics:
    def __init__(self):
        self.rows = []
        self.images = deque(maxlen=45)
        self.scores = []
        self.last_image = -1
        self.last_move = 0
        self.last_time = -1
        self.reversals = 0

    def record(self,frame,elapsed,**data):
        dx = data["sent"]
        reversal = dx*self.last_move<0 and elapsed-self.last_time<.15
        self.reversals += int(reversal)
        if dx:
            self.last_move,self.last_time = dx,elapsed
        row = dict(t=round(elapsed,4),reverse=reversal,**data)
        if "frame_id" in data and len(self.rows)%3==0:
            tile = cv.cvtColor(frame[118:143,266:336,:3],cv.COLOR_BGR2GRAY)
            if not self.scores or cv.norm(tile,self.scores[-1],cv.NORM_L1)>1600:
                self.scores.append(tile)
                row["score_tile"] = len(self.scores)-1
        if elapsed-self.last_image>=.09:
            # Buffer only the playfield. Compress after releasing the mouse.
            row["image"] = f"frames/{len(self.rows):06d}.jpg"
            self.images.append((row["image"],frame[340:795,14:588,:3].copy()))
            self.last_image = elapsed
        self.rows.append(row)

    def save(self,folder,reason,size):
        pending = folder/"round-debug.tmp"
        current = folder/"last-round.zip"
        images = dict(self.images)
        with zipfile.ZipFile(pending,"w") as archive:
            if self.scores:
                sheet = np.zeros(((len(self.scores)+9)//10*25,700),np.uint8)
                for i,tile in enumerate(self.scores):
                    y,x = i//10*25,i%10*70
                    sheet[y:y+25,x:x+70] = tile
                ok,png = cv.imencode(".png",sheet)
                if ok:
                    archive.writestr("scores.png",png.tobytes())
            for name,crop in images.items():
                ok,jpg = cv.imencode(".jpg",crop,[cv.IMWRITE_JPEG_QUALITY,91])
                if ok:
                    archive.writestr(name,jpg.tobytes())
            for row in self.rows:
                if row.get("image") not in images:
                    row.pop("image",None)
            summary = dict(version=VERSION,reason=reason,frames=len(self.rows),
                           fast_reversals=self.reversals,window=size,normalized=[602,1068],
                           crop_origin=[14,340],cursor_origin_x=301)
            archive.writestr("summary.json",json.dumps(summary,indent=2))
            archive.writestr("trace.jsonl","\n".join(json.dumps(r,default=float) for r in self.rows),
                             compress_type=zipfile.ZIP_DEFLATED,compresslevel=1)
        if current.exists():
            previous = folder/"previous-round.zip"
            if previous.exists():
                previous.replace(folder/"third-round.zip")
            current.replace(folder/"previous-round.zip")
        pending.replace(current)

def run(capture,hwnd,mode):
    left,top,width,height = area = rect(hwnd)
    if width<300 or abs(width/height-.564)>.025:
        print("Restore the regular portrait window.",flush=True)
        return
    pilot = Pilot()
    debug = Diagnostics()
    pressed = False
    start = time.perf_counter()
    tracker = BallTracker(start)
    frames = moves = 0
    trace = deque(maxlen=900)
    reason = "window changed"
    pos = wt.POINT()
    u.GetCursorPos(ct.byref(pos))
    def point(x):
        return left+round(x*width/602),top+round(787*height/1068)
    def cursor():
        p = wt.POINT()
        if u.GetCursorPos(ct.byref(p)):
            return [round((p.x-left)*602/width-301,1),round((p.y-top)*1068/height,1)]
    try:
        while u.GetForegroundWindow()==hwnd and rect(hwnd)==area:
            if u.GetAsyncKeyState(27)&32768 or u.GetAsyncKeyState(119)&32768:
                reason = "stopped by key"
                break
            tick = time.perf_counter()
            frame = cv.resize(np.asarray(capture.grab((left,top,left+width,top+height))),(602,1068))
            if u.GetForegroundWindow()!=hwnd or rect(hwnd)!=area:
                break
            balls,dots,spikes = detect(frame)
            frames += 1
            if mode=="once" and frames%24==1:
                print(frames,balls,dots[:2],pilot.offset)
            if mode=="preview":
                print("ball",balls,"dots",dots,"spikes",spikes,flush=True)
                return
            if not pressed:
                if not (len(balls)==1 and abs(balls[0][0]-301)<30 and balls[0][1]>670 and len(dots)>=2
                        and np.mean(frame[782:789,90:235,:3])>145):
                    print("Start screen not recognized. Press PLAY first.",flush=True)
                    return
                if u.GetForegroundWindow()!=hwnd or u.GetAsyncKeyState(1)&32768:
                    return
                u.SetCursorPos(*point(301))
                u.mouse_event(2,0,0,0,0)
                pressed = True
                continue
            now = time.perf_counter()
            if now-start>600:
                reason = "time limit"
                break
            if now-start>.45 and np.mean(frame[890:925,90:510,0])>200 and np.mean(frame[890:925,90:510,2])<100 and np.mean(frame[180:250,50:190,:3])<65:
                reason = "menu"
                break
            expected = 301+pilot.gain*pilot.offset
            before = cursor()
            raw_marks = dots
            dots = pilot.filter_marks(dots,now,spikes)
            old_offset = pilot.offset
            raw = 0
            pilot.action = "waiting"
            pilot.selected = None
            tracked = tracker.locate(frame,balls,dots,expected,pilot.last_y,now)
            if tracked:
                raw = pilot.steer(tracked,dots,spikes,now)
                dx = pilot.smooth(raw,now,tracker.source)
                if dx and u.GetForegroundWindow()==hwnd:
                    requested = max(-MAX_OFFSET,min(MAX_OFFSET,pilot.offset+dx))
                    if u.SetCursorPos(*point(301+requested)):
                        pilot.offset = requested
                        moves += 1
                    else:
                        pilot.action = "cursor_failed"
            elif now-tracker.last_air>.82:
                reason = "lost ball"
                break
            elif now-tracker.last_air>.10 or any(y>=668 for _,y in balls):
                pilot.steer((expected,710),dots,spikes,now)
                pilot.action = "waiting"
            debug.record(frame,now-start,frame_id=frames,before=before,after=cursor(),
                         requested_dx=raw,sent=pilot.offset-old_offset,offset=pilot.offset,
                         action=pilot.action,source=tracker.source,tracked=tracked,balls=balls,
                         marks=raw_marks,accepted=dots,cones=spikes,target=pilot.selected,
                         next_disc=getattr(pilot,"preview_disc",())[:2] if getattr(pilot,"promoted_at",None)==now else None,
                         world_goal=pilot.target,gain=pilot.gain,velocity=pilot.velocity,
                         step_speed=pilot.speed,tracks=pilot.obstacles.tracks,
                         latency_ms=round((time.perf_counter()-tick)*1000,2))
            trace.append(f"{now-start:.3f} ball={balls} marks={dots[:3]} cones={spikes} cursor={pilot.offset} goal={pilot.target} gain={pilot.gain:.3f} velocity={pilot.velocity:.1f} source={tracker.source} tracked={tracked}")
            time.sleep(.009)
    finally:
        if pressed:
            u.mouse_event(4,0,0,0,0)
            if u.GetForegroundWindow()==hwnd:
                u.SetCursorPos(pos.x,pos.y)
        if pressed:
            save_round(Path(__file__).parent,reason,trace)
            try:
                debug.save(Path(__file__).parent,reason,[width,height])
                print("Fast reversals:",debug.reversals,"| saved last-round.zip",flush=True)
            except (OSError,cv.error) as exc:
                print("Diagnostics save failed:",exc,flush=True)
        print(reason,"frames",frames,"moves",moves,"seconds",round(time.perf_counter()-start,2),flush=True)

if __name__=="__main__":
    mode = sys.argv[1] if len(sys.argv)>1 else "manual"
    print(VERSION+" | Stair Master 3D | Click PLAY, focus game, press F8. F8 stops. Esc exits.",flush=True)
    with mss.MSS() as capture:
        while True:
            if u.GetAsyncKeyState(27)&32768:
                break
            if mode!="manual" or u.GetAsyncKeyState(119)&32768:
                while u.GetAsyncKeyState(119)&32768:
                    time.sleep(.01)
                hwnd = u.FindWindowW(None,TITLE)
                if mode in ("preview","once") and hwnd:
                    u.SetForegroundWindow(hwnd)
                    time.sleep(.35)
                if hwnd and hwnd==u.GetForegroundWindow():
                    run(capture,hwnd,mode)
                else:
                    print("Focus Mini App: Game first.",flush=True)
                if mode!="manual" or u.GetAsyncKeyState(27)&32768:
                    break
                while u.GetAsyncKeyState(119)&32768:
                    time.sleep(.01)
            time.sleep(.025)















