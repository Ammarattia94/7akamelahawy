from pathlib import Path
import time,math,json,sys,subprocess,os,random,functools
from PIL import Image,ImageDraw,ImageFont,ImageOps
import numpy as np
D=Path(__file__).resolve().parent
ROOT=D.parents[1]
local=ROOT.parents[1]/'Toons ammar/output/StudioRevision/hakam'
WORK=Path(os.environ.get('HAKAM_WORK',local if local.exists() else D/'hakam')).resolve()
AS=ROOT/'assets'
sys.path.insert(0,str(ROOT/'src'))
from hakam.render.foley import Foley
R=Image.Resampling.LANCZOS
W,H=1280,720
def font(name,n):
 return ImageFont.truetype(str(Path('C:/Windows/Fonts')/name),n)
@functools.lru_cache(maxsize=640)
def label(s,n,c,m=1100,f=str(AS/'fonts/Cairo.ttf')):
 while True:
  face=font(f,n)
  if face.getlength(s)<m or n<12:break
  n-=2
 a,b,x,y=face.getbbox(s)
 im=Image.new('RGBA',(x-a+10,y-b+10))
 ImageDraw.Draw(im).text((5-a,5-b),s,font=face,fill=c)
 return im
def put(im,ob,x,y):
 im.paste(ob,(round(x-ob.width/2),round(y-ob.height/2)),ob if ob.mode=='RGBA' else None)
def txt(im,x,y,*args):put(im,label(*args),x,y)
def rect(im,xy,fill,r=0,edge=None,b=2):ImageDraw.Draw(im).rounded_rectangle(xy,r,fill,edge,width=b)
class Film:
 def __init__(self,folder):
  self.folder=Path(folder);self.tmp=self.folder/'cuts';self.tmp.mkdir(exist_ok=True)
  self.f=[];self.frames=0
 def shot(self,im,dur):
  self.frames+=dur*30
  count=round(self.frames)-sum(n for _,n in self.f)
  if count<1:return
  p=self.tmp/f'{len(self.f):05}.jpg'
  im.convert('RGB').save(p,quality=95,subsampling=0)
  self.f.append((p.name,count))
 def finish(self):
  (self.tmp/'edit.txt').write_text(''.join(f"file '{p}'\noption framerate 30\nduration {n/30:.7f}\n" for p,n in self.f)+f"file '{self.f[-1][0]}'\noption framerate 30\n")
  print('Encoding',self.frames/30,flush=True)
  subprocess.run(['ffmpeg','-loglevel','error','-y','-f','concat','-safe','0','-i',str(self.tmp/'edit.txt'),'-i',str(self.folder/'mix.wav'),'-vf','fps=30,format=yuv420p','-c:v','libx264','-preset','veryfast','-threads','5','-crf','18','-c:a','aac','-b:a','128k','-movflags','+faststart','-shortest',str(self.folder/'Full.mp4')],check=True)
  print('Master ready',flush=True)
def ease(x):return 1-(1-min(1,max(0,x)))**3
def safe_audio(folder):
 p=Path(folder)/'Full.mp4'
 dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(p)]))
 assert 480<=dur<=720,dur
 return dur
