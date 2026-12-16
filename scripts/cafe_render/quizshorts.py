from base import *
from hakam.render.foley import SR
from PIL import ImageFilter
folder=WORK
from hakam.render.pieces import board
from hakam.render.grid_cover import grid_cover
from hakam.render.topic_menu import player_hints, HINT_SECONDS, hint_marks, player_hint_line
bg=board().convert('RGB').resize((720,1280),R)
green='#042e22';gold='#ffce68';white='#fff2ca'
from hakam.render.topic_menu import safe_text
def txt(im,x,y,s,n,c,limit=1100,font=None):
 safe_text(im,x,y,s,n,c,limit,font or AS/'fonts/Cairo.ttf')
from quiz_history import checked
data,choices=checked(WORK)
for n,(ri,qi) in enumerate(choices,1):
 cat,mode=data[ri][0].split('|')
 q,opts,ans,why=data[ri][qi+1].split('|')
 opts=opts.split('/')
 m=bg.copy()
 txt(m,360,216,'حكم القهاوي',83,white,552,str(AS/'fonts/Rakkas.ttf'))
 txt(m,360,320,cat,47,gold,590)
 txt(m,360,385,mode,38,white,600)
 rect(m,(83,434,637,437),gold)
 hints=player_hints(mode)
 if hints:player_hint_line(m,0,q,white)
 else:txt(m,360,498,q,47,white,548)
 fx=Foley(28)
 fx.put(fx.domino(),0)
 proc=subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-s','720x1280','-pix_fmt','rgb24','-framerate','10','-i','-','-c:v','libx264','-preset','veryfast','-crf','19','-threads','2','-pix_fmt','yuv420p','-an',str(folder/'temp.mp4')],stdin=subprocess.PIPE)
 def hold(pic,frames):
  frame=pic.tobytes()
  for x in range(frames):proc.stdin.write(frame)
 if hints and len(opts)!=2:raise ValueError("Expected three player hints")
 cover=grid_cover(cat,q,hints)
 cover.save(folder/f'Short-{n}.jpg',quality=96)
 cover_frames=15 if hints else 10
 hold(cover,cover_frames)
 def add_card(i,op,at):
  if hints:
   player_hint_line(m,i+1,op,white)
   fx.put(fx.card_slap(),at,.36)
   return
  y=599+i*(92 if len(opts)==4 else 130)
  rect(m,(88,y-35,632,y+35),white,14,gold)
  txt(m,360,y,op,36,green,512)
  fx.put(fx.card_slap(),at,.36)
 if not hints:
  hold(m,8)
  for i,op in enumerate(opts):
   add_card(i,op,1.8+i*4/len(opts))
   hold(m,int(40/len(opts)))
 # The cover already shows hint one, so its full duration counts.
 seconds=sum(HINT_SECONDS) if hints else 15
 start=0 if hints else 5.8
 for j in range(cover_frames if hints else 0,seconds*10):
  if hints:
   for i,op in enumerate(opts):
    if j==10*sum(HINT_SECONDS[:i+1]):add_card(i,op,j/10)
  a=m.copy()
  if j%10==0:fx.put(fx.tick(),start+j/10,.23)
  txt(a,360,983,str(seconds-j//10).translate(str.maketrans("0123456789","٠١٢٣٤٥٦٧٨٩")),62,gold)
  rect(a,(97,1014,97+int(526*(1-j/(seconds*10))),1025),gold,6)
  if hints:hint_marks(a,97,1019,526,seconds-j/10)
  hold(a,1)
 fx.put(fx.whistle(.17),start+seconds,.28);fx.put(fx.glass(),start+seconds+.3,.42)
 rect(m,(74,552,646,1016),green,21,gold)
 txt(m,360,664,ans,62,gold,538)
 ww=why.split();mid=len(ww)//2
 for i,l in enumerate([' '.join(ww[:mid]),' '.join(ww[mid:])]):txt(m,360,793+i*62,l,36,white,528)
 txt(m,360,959,'جبتها قبل الصفّارة؟',37,gold)
 hold(m,66);proc.stdin.close();assert proc.wait()==0
 fx.write(folder/'temp.wav')
 subprocess.run(['ffmpeg','-y','-loglevel','error','-i',str(folder/'temp.mp4'),'-i',str(folder/'temp.wav'),'-c:v','copy','-c:a','aac','-shortest','-movflags','+faststart',str(folder/f'Short-{n}.mp4')],check=True)
 print('ready',n,flush=True)
(folder/'temp.mp4').unlink()
(folder/'temp.wav').unlink()
