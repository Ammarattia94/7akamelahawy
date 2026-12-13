"""Original, anonymous football scenes. Pose and ball timing are generated at 60 Hz."""
from math import sin, cos, pi, radians
from pathlib import Path
import sys
import subprocess
import cv2 as cv
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"Toons ammar"))
from pitch_motion import drawball, balls

cv.setNumThreads(2)
INK=(42,22,19)
WHITE=(230,248,251)
def V(x,y):return np.array([x,y],float)
def pt(x):return tuple(np.int32(np.round(x)))
def mul(c,n):return tuple(int(min(255,v*n)) for v in c)
def ln(a,b,color,w=1):cv.line(canvas,pt(a),pt(b),color,max(1,round(w)),cv.LINE_AA)
def poly(points,color,stroke=0):
    m=np.int32(points)
    cv.fillPoly(canvas,[m],color,cv.LINE_AA)
    if stroke:cv.polylines(canvas,[m],True,INK,round(max(1,stroke)),cv.LINE_AA)
def oval(a,rx,ry,color):cv.ellipse(canvas,pt(a),(max(1,round(rx)),max(1,round(ry))),0,0,360,color,-1,cv.LINE_AA)
def interp(t,x,y):return float(np.interp(t,x,y))
def smooth(q):
    u=min(1,max(0,q))
    return u*u*(3-2*u)
def link(a,angle,length):
    return a+V(sin(radians(angle)),cos(radians(angle)))*length
def body(x,y,z,phase,kit,mode='run',pose=0,flip=1,skin=(78,143,206),hair=0):
    # Local articulated figure. Hip height is 102 and shin plus thigh length is 96.
    turn=0
    run=sin(phase)
    lean=10+5*cos(phase)
    L=[31*run-2,31*run-22-43*max(0,cos(phase)),25-run*46,73-run*51]
    R=[-31*run-2,-31*run-22-43*max(0,-cos(phase)),25+run*46,73+run*51]
    if mode in ("kick","volley"):
        ang=[-51,-56,11,57,68,47,20]
        foot=[-124,-119,-56,38,83,42,-14]
        u=[0,.2,.39,.5,.65,.85,1]
        L=[interp(pose,u,ang),interp(pose,u,foot),-48,-37]
        if mode=="volley":L[0]+=37*sin(pose*pi);L[1]+=29*sin(pose*pi)
        R=[-6,-7,63,95]
        lean=interp(pose,[0,.4,.6,1],[11,8,-15,9])
    if mode=='bicycle':
        turn=-104*min(1,pose*2)-15*max(0,pose-.5)
        L=[interp(pose,[0,.5,1],[-40,67,0]),interp(pose,[0,.5,1],[-73,68,-25]),-62,-80]
        R=[52-100*pose,30-121*pose,72,90]
        lean=4
    if mode=='cheer':
        L[2:]=[-103-38*pose,-123-38*pose];R[2:]=[89+54*pose,103+50*pose]
    if mode=='dive':
        turn=82*pose
        L=[-14,-46,133,164];R=[32,2,166,177]
        lean=0
    if mode=='wall':
        L=[-9,-7,24,15];R=[8,6,-15,18];lean=0
    a=radians(turn)
    def xy(p):return V(x,y)+V((p[0]*cos(a)-p[1]*sin(a))*flip,p[1]*cos(a)+p[0]*sin(a))*z
    def P(points,col,w=1.4):poly([xy(V(*p)) for p in points],col,w*z)
    def limb(A,B,r,s,col):
        d=B-A;n=V(-d[1],d[0])/max(.1,np.linalg.norm(d))
        poly([xy(p) for p in [A+n*r,A-n*r,B-n*s,B+n*s]],col,1.3*z)
        poly([xy(p) for p in [A+n*r*.85,A+n*r*.43,B+n*s*.6,B+n*s*.8]],mul(col,.73))
        oval(xy(B),s*z*.87,s*z*.87,col)
    def leg(p,near):
        A=V(-5 if near else 6,0);B=link(A,p[0],46);C=link(B,p[1],47)
        low=kit if near else mul(kit,.69)
        limb(A,B,12,7,skin);limb(B,C,7,4.8,skin)
        limb(B*.84+C*.16,C,7.6,5,low)
        limb(B*.83+C*.17,B*.77+C*.23,8,7.5,WHITE)
        limb(A,.39*A+.61*B,15,13,low)
        toe=link(C,p[1]+82,15);sole=link(C,p[1],6)
        poly([xy(C+V(-5,-4)),xy(C+V(6,-2)),xy(toe),xy(toe+sole-C),xy(sole+V(-6,0))],INK)
        ln(xy(sole),xy(toe+sole-C),(60,175,250),2*z)
    S=link(V(0,0),180-lean,58)
    def arm(p,far):
        A=S+V(6 if far else -9,1)
        B=link(A,p[2],32);C=link(B,p[3],28)
        limb(A,B,9,6,skin);limb(B,C,6.4,4,skin)
        limb(A,.39*A+.61*B,10.8,9,kit)
        limb(.44*A+.56*B,.34*A+.66*B,10,9,WHITE)
        oval(xy(C),6.5*z,7*z,INK);oval(xy(C),5.3*z,6*z,WHITE if mode=='dive' else skin)
    arm(R,True);leg(R,False);leg(L,True)
    sx,sy=S
    P([(-18,2),(-13,-17),(sx-17,sy-3),(sx,sy-9),(sx+13,sy-4),(sx+17,sy+10),(14,-10),(17,0)],kit,2)
    P([(-16,0),(sx-12,sy+4),(sx-3,sy+31),(7,-20),(-6,-11),(12,-5)],mul(kit,.73),0)
    P([(sx-11,sy-3),(sx+3,sy-8),(sx+14,sy-1),(sx+4,sy-3)],mul(kit,1.4),0)
    limb(S+V(3,0),S+V(4,-15),8,7,skin)
    H=S+V(5,-23)
    def face(ps,col,w=1):P([(u+H[0],v+H[1]) for u,v in ps],col,w)
    face([(-12,-2),(-9,-12),(7,-14),(13,-6),(12,0),(16,4),(13,6),(11,14),(6,16),(-5,11),(-12,6)],skin,1.6)
    face([(-9,-7),(1,4),(9,15),(3,14),(-9,9)],mul(skin,.78),0)
    face([(-12,6),(-15,-6),(-10,-15),(-1,-18-hair),(8,-16),(14,-11),(15,-5),(4,-8),(-2,-5),(-5,3)],INK)
    face([(-11,-9),(-3,-15),(8,-12),(-1,-12)],(88,61,48),0)
    oval(xy(H+V(-6,3)),3.5*z,4*z,skin)
    face([(4,-2),(12,-1),(9,2),(5,1)],WHITE,.6)
    ln(xy(H+V(9,-1)),xy(H+V(9,1)),INK,2*z)
    ln(xy(H+V(2,-5)),xy(H+V(12,-3)),INK,1.6*z)
    ln(xy(H+V(7,9)),xy(H+V(12,9)),INK,1.2*z)
    arm(L,False)


def background(seed):
    rng=np.random.default_rng(seed)
    img=np.zeros((432,576,3),np.uint8)
    img[:145]=np.linspace([78,38,19],[116,73,62],145)[:,None]
    for i in range(1800):
        x,y=int(rng.integers(576)),int(rng.integers(31,145))
        cv.circle(img,(x,y),int(rng.integers(1,4)),[(106,78,66),(123,91,88),(144,119,99),(81,55,41),(165,177,216)][i%5],-1)
    for y in [28,85,139]:
        cv.rectangle(img,(0,y),(575,y+6),(56,32,21),-1)
        cv.line(img,(0,y),(575,y),(141,162,157),1)
    for x in [40,158,390,514]:
        for i in range(10):cv.circle(img,(x+i*4,17),2,WHITE,-1)
    glow=cv.GaussianBlur(img[:146],(25,25),6)
    img[:146]=cv.addWeighted(img[:146],1,glow,.37,0)
    img[146:]=np.linspace([64,136,83],[77,185,131],286)[:,None]
    return img


def scene(dst,kind,seed):
    global canvas
    kit=[(118,53,26),(62,44,176),(95,50,86),(119,87,18),(45,107,191)][seed%5]
    rivals=(198,155,50) if seed%5!=3 else (70,60,193)
    bg=background(seed)
    out=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s','576x432','-r','60','-i','-','-vf','scale=1008:756:flags=lanczos','-an','-c:v','libx264','-preset','veryfast','-crf','15','-pix_fmt','yuv420p',str(dst)],stdin=subprocess.PIPE)
    for n in range(540):
        t=n/60
        canvas=bg.copy()
        scroll=min(t,3.7)*112+smooth((t-3.75)/1.7)*530
        if t>=6:scroll=1150+(t-6)*91
        for x in np.arange(-500,980,288)-scroll%288:
            poly([(x+114,146),(x+208,146),(x+144,432),(x-68,432)],(72,158,97))
        ln((0,173),(576,173),(144,192,175),2)
        if t<6:
            u=smooth((t-3.65)/1.7)
            gx=905-520*u
            gy=313
            if gx<590:
                stretch=38*max(0,1-abs(t-5.41)*4)
                for j in range(17):
                    v=j/16
                    ln((gx+80*v,104-24*v),(gx+80*v,gy-25*v),(153,179,181),1)
                    ln((gx+80+62*v,80),(gx+80+62*v+stretch*v,gy-24),(188,201,194),1)
                    ln((gx,104+209*v),(gx+80,80+209*v),(200,214,210),1)
                    ln((gx+80,80+209*v),(gx+142+stretch*v,80+209*v),(173,207,201),1)
                for a,b in [((gx,gy),(gx,104)),((gx,104),(gx+80,80)),((gx+80,80),(gx+80,gy-24)),((gx,gy),(gx-252,420))]:
                    ln(a,b,INK,6);ln(a,b,WHITE,4)
                dive=smooth((t-4.62)/.67)
                oval((gx-45,310),48,7,(44,112,60))
                body(gx-54-13*dive,208-44*sin(dive*pi)+79*dive,1.03,0,(39,175,243),'dive',dive,-1)
            x=155+28*sin(t*1.4)-535*u
            if t>3.2:x+=12*smooth((t-3.2)/.55)
            if kind=='free':x-=155*(1-smooth(t/3.38))
            y=263-6*abs(sin(t*9))
            jump=kind=='overhead'
            if t>=3.2:
                y=263-(79 if jump else 0)*sin(pi*smooth((t-3.2)/1.17))
            if kind=='free':
                for j in range(3):
                    body(415+j*40-520*u,211-18*sin(smooth((t-3.73)/.64)*pi),.97,0,rivals,'wall',flip=-1)
            else:
                for j in range(2):
                    dx=367+j*347-142*t-515*u
                    if -100<dx<675:
                        oval((dx,311),53,6,(52,115,69))
                        body(dx,211,1,8*t+j,rivals,flip=-1,hair=4)
            oval((x-20,373),82,8,(46,112,65))
            if t<3.2:body(x,y,1.17,t*9,kit,hair=seed%4)
            else:body(x,y,1.17,0,kit,'bicycle' if jump else ('volley' if kind=='volley' else 'kick'),smooth((t-3.2)/1.1),hair=seed%4)
            tt=max(0,min(1,(t-3.75)/1.64))
            bx=191+303*tt
            by=349 if kind not in ('volley','overhead') else (267 if not jump else 99)
            if t<3.75:
                if kind=='run':
                    bx=x+63+27*abs(sin(t*4.8))
                    by-=9*abs(sin(t*9.6))
                elif kind in ('volley','overhead'):
                    bx=191+470*(1-smooth((t-1.23)/2.52))
                    by=by-(1-(t/3.75)**3)*265
                elif kind=='free':bx=199
            else:
                arc={'free':107,'chip':154,'run':46,'volley':43,'overhead':18}[kind]
                by=by*(1-tt)+(119+seed%4*16)*tt-4*arc*tt*(1-tt)
                if t>5.39:
                    r=t-5.39;bx-=45*r;by+=390*r*r
                for a in [-6,3]:ln((bx-32,by+a),(bx-8,by+a),WHITE,1)
            balls[n]=np.array([bx,by,16-7*tt])
            drawball(canvas,n)
        else:
            a=t-6
            for i in range(45):
                x=(i*103+42*sin(a*2+i))%576;y=(i*79+93*a)%420
                ln((x,y),(x+3,y+6),WHITE if i%3 else (70,198,245),2)
            body(272+36*sin(a*2),342+6*sin(8*a),2.55,8*a,kit,'cheer',smooth(a/1.3),hair=seed%4)
        out.stdin.write(canvas.tobytes())
    out.stdin.close()
    if out.wait():raise RuntimeError("Animation failed")


if __name__=='__main__':
    scene(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]))
