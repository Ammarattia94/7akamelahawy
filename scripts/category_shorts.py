from pathlib import Path
import json,sys,subprocess,tempfile
from hakam.render.topic_menu import routes,draw,FRAMES,SETTLED_FRAME
from hakam.render.foley import Foley
from PIL import Image
root=Path(__file__).resolve().parents[1]
import os
local=root.parents[1]/'Toons ammar/output/StudioRevision/hakam'
src=Path(os.environ.get('HAKAM_WORK',local if local.exists() else root/'scripts/cafe_render/hakam')).resolve()
out=root/'out/category-shorts'
out.mkdir(exist_ok=True,parents=True)
sys.path.insert(0,str(root/"scripts/cafe_render"))
from quiz_history import checked
data,choices=checked(src)
topics=tuple(b[0].split('|')[0] for b in data)
modes=tuple(data[i][0].split('|')[1] for i in (1,4,0,3,2,5))
def selection(i):
    topic,mode=data[i][0].split('|')
    cues=routes(topics,modes,topic,mode,i)
    assert topics[cues[0][-1][1]]==topic and modes[cues[1][-1][1]]==mode
    return cues
def render(n,i):
    cues=selection(i)
    with tempfile.TemporaryDirectory(dir=out) as td:
        wav=Path(td)/'intro.wav'
        fx=Foley(FRAMES/30)
        for seq in cues:fx.intro(seq[-1][0]/30,seq)
        fx.write(wav)
        cmd=['ffmpeg','-y','-loglevel','error','-f','rawvideo','-s','720x1280','-pix_fmt','rgb24','-r','30','-i','-','-i',str(wav),'-i',str(src/f'Short-{n}.mp4'),'-filter_complex','[0:v]setsar=1,format=yuv420p[v];[2:v]fps=30,setsar=1[b];[v][1:a][b][2:a]concat=n=2:v=1:a=1[vo][ao]','-map','[vo]','-map','[ao]','-c:v','libx264','-preset','veryfast','-crf','17','-threads','4','-c:a','aac','-movflags','+faststart',str(out/f'Short-{n}.mp4')]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE)
        for f in range(FRAMES):
            m=draw(topics,modes,cues,min(f,SETTLED_FRAME)).convert('RGB').resize((720,1280),Image.Resampling.LANCZOS)
            p.stdin.write(m.tobytes())
        p.stdin.close()
        assert p.wait()==0
        import shutil
        shutil.copyfile(src/f'Short-{n}.jpg',out/f'Short-{n}.jpg')
        print(n,'ready')
if __name__=='__main__':
    if 'test' not in sys.argv:
        from hakam.cafe_check import check_release
        check_release(data, root)
    for i in range(6):
        im=draw(topics,modes,selection(i),80).convert('RGB')
        im.resize((360,640)).save(out/f'menu-{i}.jpg',quality=96)
    if 'test' not in sys.argv:
        for n,(i,q) in enumerate(choices,1):render(n,i)
