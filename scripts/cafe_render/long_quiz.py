from base import *
import ctypes
if os.name=='nt':ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
folder=WORK/'Long-12s'
folder.mkdir(exist_ok=True)
F=Film(folder)
SECONDS=12
timers=[]
snd=Foley(650)
cream='#fff1c8';ink='#052e23';gold='#ffc55a';mint='#95ffbb'
door=Image.open(AS/'weekly/hk_shutter.png').convert('RGB').resize((W,H),R)
from hakam.render import topic_menu as tm
from hakam.render.pieces import lettering,icon,chalk
from hakam.render.menu import cursor
def title(m,x,y,s,n,c,limit=540):txt(m,x,y,s,n,c,limit,str(AS/'fonts/Rakkas.ttf'))
bg=tm.landscape_board()
logo=Image.open(AS/'Logo-Grass.png').convert('RGBA')
def stamp(m,x,y,size):
 ob=logo.resize((size,size),R)
 mask=Image.new('L',ob.size)
 ImageDraw.Draw(mask).ellipse((1,1,size-2,size-2),255)
 ob.putalpha(mask)
 put(m,ob,x,y)

from hakam.render.topic_menu import safe_text
def txt(im,x,y,s,n,c,limit=1100,font=None):
 safe_text(im,x,y,s,n,c,limit,font or AS/'fonts/Cairo.ttf')
from quiz_history import checked
data,choices=checked(WORK)
batch_path=WORK/'batch.json'
items=[]
if batch_path.is_file():
 items=[item for r in json.loads(batch_path.read_bytes())['rounds'] for item in r['items']]
 if len(items)!=21:raise ValueError("Expected 21 context records")
cats=tuple(b[0].split('|')[0] for b in data)
modes=tuple(data[i][0].split('|')[1] for i in (1,4,0,3,2,5))
def fx(s,vol=.44,delay=0):snd.put(s,F.frames/30+delay,vol)
def ar(i):return str(i).translate(str.maketrans('0123456789','٠١٢٣٤٥٦٧٨٩'))
def header(m,cap):
 title(m,1010,108,'حكم القهاوي',48,cream,302)
 txt(m,322,108,cap,34,gold,464)
 rect(m,(93,151,1187,153),gold)
top=bg.copy()
stamp(top,640,161,161)
title(top,640,330,'حكم القهاوي',126,cream,835)
title(top,640,465,'اللعب على المشاريب',58,gold,852)
snd.intro(.8)
for i in range(23):
 m=top.copy();m.paste(door,(0,-int(720*ease(i/23))))
 F.shot(m,1/30)
F.shot(top,2)
def draw_round(ri,cat,mode):
 cues=tm.routes(cats,modes,cat,mode,ri)
 base=bg.convert('RGBA')
 stamp(base,150,108,80)
 title(base,956,99,'حكم القهاوي',49,cream)
 txt(base,956,144,'اللعب على المشاريب',22,gold)
 txt(base,373,102,'الجولة '+ar(ri+1) if ri<5 else 'التحدي الأخير',40,gold)
 d=ImageDraw.Draw(base)
 chalk(d,[(90,165),(1190,165)],tm.BRASS,3)
 chalk(d,[(640,182),(640,625)],tm.BRASS,3)
 for i,(topic,game) in enumerate(zip(cats,modes)):
  y=211+74*i
  lettering(base,topic,880,y,43,tm.CREAM,385,True)
  lettering(base,game,341,y,43,tm.CREAM,297,True)
  put(base,icon(tm.GAMES[i]).resize((44,44),R),136,y)
  if i<5:chalk(d,[(100,y+37),(1180,y+37)],(37,86,65),2,i)
 marker=cursor().resize((60,54),R)
 for f in range(tm.FRAMES):
  m=base.copy()
  for col,seq in enumerate(cues):
   if f<seq[0][0]:continue
   k=max(j for j,(t,_) in enumerate(seq) if f>=t)
   at,i=seq[k]
   if f==at:fx(snd.tick(),.38)
   y=211+74*i
   x=(1138,555)[col]
   if k<len(seq)-1:
    stop,nxt=seq[k+1]
    y+=74*(nxt-i)*tm.ease((f-at)/(stop-at))
   else:
    if at==f:fx(snd.domino(.85),.75);fx(snd.glass(),.52)
    cx=(880,341)[col]
    w=min((385,297)[col],tm.letters((cats,modes)[col][i],43,tm.CREAM,True).width)/2+16
    angles=np.linspace(-.83,-.83+6.65*tm.ease((f-at)/9),90)
    chalk(ImageDraw.Draw(m),[(round(cx+w*math.cos(a)),round(y+32*math.sin(a)-3*math.cos(a))) for a in angles],tm.YELLOW,4)
   put(m,marker,x,y)
  F.shot(m,1/30)
 m.convert('RGB').save(folder/f'round-{ri+1}.jpg',quality=94)
chap=[]
for ri,block in enumerate(data):
 cat,mode=block[0].split('|')
 chap.append([round(F.frames/30,3),cat,mode])
 draw_round(ri,cat,mode)
 for j,q in enumerate(block[1:]):
  question,opts,ans,why=q.split('|');opts=opts.split('/')
  num=ri*4+j+1
  m=bg.copy();header(m,cat)
  hints=tm.player_hints(mode)
  label=mode+'   •   '+('سؤال '+ar(num) if num<=20 else 'التحدي الأخير')
  if items and not hints and num<=20:
   item=items[num-1]
   if ''.join(item['line'].split())!=''.join(q.split()):raise ValueError('Mismatched context')
   context=item.get('context','').strip()
   if context:label+='   •   '+context
  txt(m,640,206,label,36,mint)
  if hints:tm.player_hint_line(m,0,question,cream)
  else:txt(m,640,302,question,54,cream,1090)
  fx(snd.card_slap())
  seconds=sum(tm.HINT_SECONDS) if hints else SECONDS
  if hints and len(opts)!=2:raise ValueError("Expected three player hints")
  def add_card(k,v):
   if hints:
    tm.player_hint_line(m,k+1,v,cream)
    fx(snd.domino(.88+.1*k),.3)
    return
   multi=len(opts)==4
   x=640 if not multi else 892-504*(k%2)
   y=404+(k//2 if multi else k)*89
   h=238 if multi else 503
   rect(m,(x-h,y-34,x+h,y+34),cream,18,gold)
   txt(m,x,y,v,37,ink,h*2-42)
   fx(snd.domino(.88+.1*k),.3)
  if not hints:
   F.shot(m,2)
   for k,v in enumerate(opts):
    add_card(k,v)
    F.shot(m,(3 if ri in (1,3,5) else 2)/len(opts))
  first=round(F.frames)
  for sec in range(seconds,0,-1):
   if hints:
    for k,v in enumerate(opts):
     if seconds-sec==sum(tm.HINT_SECONDS[:k+1]):add_card(k,v)
   fx(snd.tick(sec<4),.28)
   for half in range(2):
    a=m.copy()
    rect(a,(160,568,1058,586),'#03271d',9)
    rect(a,(160,568,160+int(898*(sec-half/2)/seconds),586),gold if sec>3 else '#fc7549',9)
    txt(a,1110,577,ar(sec),47,cream)
    if hints:tm.hint_marks(a,160,577,898,sec-half/2)
    F.shot(a,.5)
    if num==1 and sec==seconds and half==0:a.save(folder/'question.jpg')
  assert round(F.frames)-first==seconds*30
  timers.append([num,first,round(F.frames)])
  fx(snd.whistle(.18),.24);fx(snd.glass(.75),.5,.22)
  a=bg.copy();header(a,cat)
  txt(a,640,218,'الإجابة',36,mint)
  rect(a,(164,274,1116,399),gold,29)
  txt(a,640,336,ans,60,ink,882)
  txt(a,640,482,why,39,cream,1080)
  txt(a,640,590,'صح؟ زوّد نقطة عندك',31,mint)
  F.shot(a,7)
  if num==1:a.save(folder/'answer.jpg')
  print('Question',num,F.frames/30,flush=True)
  if ri<5 and j==3:
   fx(snd.riffle())
   a=bg.copy();header(a,'خلصت الجولة '+ar(ri+1))
   txt(a,640,312,'جمعت كام نقطة من '+ar(num)+'؟',68,cream)
   txt(a,640,466,'لسه في فرصة تعوّض!' if ri<4 else 'فاضل سؤال المستحيل',43,gold)
   F.shot(a,3)
m=bg.copy();header(m,'النتيجة النهائية')
for j,line in enumerate(['من ٠ لـ ٧   •   الشاي عليك','من ٨ لـ ١٤   •   متابع كويس','من ١٥ لـ ٢٠   •   موسوعة كورة','٢١ من ٢١   •   إنت حكم القهاوي!']):
 txt(m,640,238+j*92,line,48,cream if j<3 else gold);fx(snd.domino(.8+.15*j));F.shot(m,.65)
txt(m,640,606,'مين في شِلّتك يقدر يكسرك؟',33,mint)
F.shot(m,5.5)
snd.dur=(F.frames/30);snd.n=int(snd.dur*48000);snd.fx=snd.fx[:snd.n];snd.write(folder/'mix.wav')
(folder/'chapters.json').write_text(json.dumps(chap,ensure_ascii=False),encoding='utf8')
assert len(timers)==21
(folder/'timers.json').write_text(json.dumps(timers))
F.finish()
print(safe_audio(folder))
