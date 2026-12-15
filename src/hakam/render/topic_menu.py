"""Two simultaneous columns on the original Shorts café sign."""
import math
from functools import lru_cache
from PIL import Image, ImageDraw
from . import menu
from .pieces import lettering, chalk, icon, ease, letters
from .card import BRASS, CREAM, YELLOW
from .video import paste_c
from ..config import ROOT

GAMES=('who','duel','odd','club','tf','goal')
SETTLED_FRAME = 36 + 29 + 9
FRAMES = SETTLED_FRAME + 2 * 30
def row(i):return 589+i*138

@lru_cache(4)
def layout(topics,modes):
    logo=ROOT/'assets/Logo-Grass.png'
    if not logo.is_file():
        raise FileNotFoundError(logo)
    m=menu.sign(logo).copy()
    d=ImageDraw.Draw(m)
    chalk(d,[(534,521),(537,1351)],BRASS,3)
    for i,(topic,mode) in enumerate(zip(topics,modes,strict=True)):
        y=row(i)
        lettering(m,topic,729,y,48,CREAM,309,True)
        lettering(m,mode,317,y,48,CREAM,260,True)
        paste_c(m,icon(GAMES[i]),138,y,.48)
        chalk(d,[(114,y+63),(954,y+60)],(37,86,65),3,i)
    return m

def routes(topics,modes,topic,mode,seed):
    return (menu.route(topics,topic,seed,29),
            tuple((t+36,i) for t,i in menu.route(modes,mode,str(seed)+'-mode',29)))

def draw(topics,modes,cues,f):
    m=layout(topics,modes).copy()
    for col,seq in enumerate(cues):
        if f<seq[0][0]:continue
        n=max(i for i,(t,_) in enumerate(seq) if t<=f)
        at,i=seq[n]
        x=(946,493)[col]
        y=row(i)
        if n+1<len(seq):
            stop,j=seq[n+1]
            u=ease((f-at)/(stop-at))
            if j<i:
                paste_c(m,menu.cursor(),x,row(j),.56,u)
                paste_c(m,menu.cursor(),x,y,.56,1-u)
                continue
            y+=(row(j)-row(i))*u
        else:
            k=f-at
            cx=(729,317)[col]
            width=min((309,260)[col],letters((topics,modes)[col][i],48,CREAM,True).width)
            points=[]
            for a in range(round(104*ease(k/9))+1):
                theta=a*math.tau/96-.85
                points.append((round(cx+(width/2+15)*math.cos(theta)),round(y+49*math.sin(theta)-5*math.cos(theta))))
            if len(points)>1:chalk(ImageDraw.Draw(m),points,YELLOW,5)
            y+=[0,6,3,0][min(3,k)]
        paste_c(m,menu.cursor(),x,y,.56)
    return m



def landscape_board():
    """Adapt the Atal enamel frame without stretching the diagonal paint."""
    original = menu.board()
    wide = Image.new("RGBA",(1280,720))
    from .card import stripes
    wide.paste(stripes().crop((0, 0, 1080, 720)).resize(wide.size))
    # Keep original brass, straps and screws around a clean painted centre.
    for box, dest in [
        ((0, 85, 1080, 247), (0, 0, 1280, 68)),
        ((0, 247, 95, 1531), (0, 68, 113, 639)),
        ((985, 247, 1080, 1531), (1167, 68, 1280, 639)),
        ((0, 1531, 1080, 1710), (0, 639, 1280, 720)),
    ]:
        x,y,r,b = dest
        wide.paste(original.crop(box).resize((r-x,b-y),Image.Resampling.LANCZOS),(x,y))
    return wide.convert("RGB")


def player_hints(mode):
    return mode.replace("ّ","").strip()=="خمن اللاعب"


HINT_SECONDS = (5,5,10)


def social_cover(topic, prompt, hints=False):
    """Centre the question inside the common square crop, with no answer."""
    m = menu.board().copy()
    lettering(m,"حكم القهاوي",540,615,116,CREAM,790,True)
    lettering(m,topic,540,802,70,BRASS,790,True)
    chalk(ImageDraw.Draw(m),[(159,899),(921,899)],BRASS,5)
    words = prompt.split()
    lines = [prompt]
    if len(words)>1 and letters(prompt,76,CREAM,True).width>795:
        split = min(range(1,len(words)), key=lambda i: abs(
            letters(" ".join(words[:i]),76,CREAM,True).width -
            letters(" ".join(words[i:]),76,CREAM,True).width))
        lines = [" ".join(words[:split])," ".join(words[split:])]
    for i,line in enumerate(lines):
        lettering(m,line,540,1050+110*i-55*(len(lines)-1),76,CREAM,795,True)
    lettering(m,"معاك ٢٠ ثانية" if hints else "معاك ١٥ ثانية",540,1280,59,YELLOW,760,True)
    result = m.convert("RGB").resize((720,1280),Image.Resampling.LANCZOS)
    if hints:
        hint_pipeline(result,0,"#ffce68","#fff2ca")
    return result


def safe_text(im,x,y,s,n,c,limit=1100,font=None):
    """Fit the actual ink, including Arabic marks, inside the board."""
    from PIL import ImageFont
    left,top,right,bottom = (60,147,633,1026) if im.height>im.width else (85,60,1195,631)
    width = min(limit,2*(x-left),2*(right-x))
    height = 2*min(y-top,bottom-y)
    draw = ImageDraw.Draw(im)
    for size in range(n,19,-1):
        face = ImageFont.truetype(str(font or ROOT/'assets/fonts/Cairo.ttf'),size)
        a,b,r,d = draw.textbbox((0,0),s,font=face)
        if r-a<=width and d-b<=height:
            draw.text((round(x-(a+r)/2),round(y-(b+d)/2)),s,font=face,fill=c)
            return
    raise ValueError(f"Reflow text before rendering: {s}")


def hint_pipeline(im, elapsed, gold, cream):
    """Read right to left. Show seconds remaining to each upcoming event."""
    portrait = im.height > im.width
    x0, x1, y, size = (88,632,984,27) if portrait else (157,1123,580,33)
    draw = ImageDraw.Draw(im)
    width = x1-x0
    total = sum(HINT_SECONDS)
    digits = str.maketrans("0123456789","٠١٢٣٤٥٦٧٨٩")
    left = 0
    for span,label in zip(HINT_SECONDS,("تلميح ٢","تلميح ٣","الإجابة")):
        end = left+span
        r = round(x1-width*left/total)-4
        l = round(x1-width*end/total)+4
        draw.rounded_rectangle((l,y,r,y+12),5,fill="#03271d",outline=gold,width=2)
        progress = min(1,max(0,(elapsed-left)/span))
        if progress:
            draw.rounded_rectangle((round(r-(r-l)*progress),y,r,y+12),5,fill=gold)
        safe_text(im,(l+r)//2,y-56,label,size,cream,r-l)
        count = math.ceil(end-elapsed)
        text = (str(count).translate(digits)+" ث") if count>0 else "تم"
        safe_text(im,(l+r)//2,y-21,text,size,gold,r-l)
        left = end
