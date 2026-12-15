"""Hakam only. Preview before production, release only after validation."""
from pathlib import Path
import argparse, os, sys, subprocess, shutil, re, tempfile
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from daily_editor import ROOT, prepare, read, save, previous
from package_cafe import package, quiz
from hakam_review import Report,review,digest,ROLES

def render(folder):
    out=folder/'social'
    env=dict(os.environ,HAKAM_WORK=str(folder),HAKAM_SHORTS=str(out),
             PYTHONUTF8='1',PYTHONPATH=str(ROOT/'src'))
    for script in ['cafe_render/long_quiz.py','cafe_render/quizshorts.py','category_shorts.py']:
        subprocess.run([sys.executable,str(ROOT/'scripts'/script)],cwd=ROOT,env=env,check=True,timeout=5400)

def poster(folder,batch,target):
    from PIL import Image,ImageStat,ImageChops
    from hakam.render.topic_menu import landscape_board
    from hakam.render.pieces import lettering
    art=Image.open(ROOT/'assets/hakam-illustrations.png').convert('RGBA')
    w,h=art.width//2,art.height//2
    lines=[batch[k].strip() for k in ('headline','subhead')]
    past=previous()
    records=[read(p/'creative.json') for p in past if (p/'creative.json').exists()]
    if not all(lines) or any(m['lines']==lines for m in records):
        raise ValueError('Missing or repeated headline')
    topic=' '.join(lines)
    preferred=next((i for i,keys in enumerate(['كأس نهائي لقب','نادي فريق','هدف جول ثانية','قميص لاعب']) if any(k in topic for k in keys.split())),2)
    for i in dict.fromkeys([preferred,2,0,3,1]):
        if records and records[-1]['icon']==i:continue
        x,y=i%2*w,i//2*h
        icon=art.crop((x,y,x+w,y+h))
        icon.thumbnail((414,414))
        m=landscape_board().convert('RGBA')
        right=len(records)%2
        m.alpha_composite(icon,((975 if right else 305)-icon.width//2,360-icon.height//2))
        cx=430 if right else 850
        for txt,cy,size,col in [('حكم القهاوي',143,58,(255,231,175)),(lines[0],301,112,(255,252,231)),(lines[1],455,119,(255,200,61)),('تحدي ٢١ سؤال',591,54,(255,248,217))]:
            lettering(m,txt,cx,cy,size,col,700,True)
        m=m.convert('RGB')
        small=m.resize((64,36))
        if all(sum(ImageStat.Stat(ImageChops.difference(small,Image.open(p/'Full.jpg').convert('RGB').resize(small.size))).mean)>13 for p in past if (p/'Full.jpg').exists()):
            m.save(target/'Full.jpg',quality=95)
            save(target/'creative.json',dict(lines=lines,icon=i,shorts=batch['shorts']))
            return
    raise ValueError('Artwork too similar')

def audit(path):
    report=subprocess.run(['ffmpeg','-nostats','-xerror','-i',str(path),'-vf','blackdetect=d=1',
        '-af','volumedetect','-f','null','-'],stderr=subprocess.PIPE,check=True,timeout=900).stderr.decode(errors='replace')
    peak=re.search(r'max_volume: ([-.0-9]+)',report)
    if not peak or float(peak[1]) < -40 or 'black_start:' in report:
        raise ValueError('Check black frames or audio: '+path.name)
    return dict(peak_db=float(peak[1]),decode='pass')

def finish(f,b,report):
    from hakam import cafe,state
    from hakam.publishing_manager import verify_release
    day=f.name
    dest=ROOT/'cafe'/day
    long=f/'Long-12s'
    chapters=read(long/'chapters.json')
    description=b['title']+'\nاكتب نتيجتك من ٢١ في التعليقات!\n\n'
    for t,topic,mode in chapters:
        m,s=divmod(0 if t<10 else int(t),60)
        description+=f'{m:02}:{s:02} {topic} | {mode}\n'
    description+='\n#حكم_القهاوي #كورة'
    with tempfile.TemporaryDirectory(dir=f) as tmp:
        stage=Path(tmp)/'cafe'/day
        stage.mkdir(parents=True)
        for src in [f/'quiz.txt',f/'SOURCES.md',long/'chapters.json',long/'timers.json',long/'Full.mp4']+[f/'social'/f'Short-{n}.{ext}' for n in range(1,5) for ext in ['mp4','jpg']]:
            shutil.copyfile(src,stage/src.name)
        report.record(7,'pass',dict(exports=sorted(p.name for p in stage.glob('*.mp4'))))
        report.start(6)
        poster(f,b,stage)
        report.record(6,'pass',read(stage/'creative.json'))
        report.start(8)
        rel=package(stage,'day-'+day,b['shorts'],b['title'],description)
        report.record(8,'pass','Cover sizes, centered social crops, intro frame comparison, 21 timer lengths')
        report.start(9)
        save(stage/'qa.json',{p.name:audit(p) for p in stage.glob('*.mp4')})
        save(stage/'release.json',rel)
        report.start(10)
        for slot in rel['slots']:
            entry=cafe.select(datetime.fromisoformat(day+'T'+slot),state.load(),Path(tmp))
            if not entry:raise ValueError('Already posted')
            verify_release(entry)
            cafe.stage(entry,Path(tmp)/'test',Path(tmp))
        report.complete(stage,rel)
        stage.rename(dest)

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True,timeout=300).strip()

def sync(day):
    if git('branch','--show-current')!='main':raise ValueError('Expected main')
    git('fetch','origin','main')
    if git('rev-list','origin/main..HEAD'):
        if git('log','-1','--format=%s')!='Hakam daily '+day or git('rev-list','--count','origin/main..HEAD')!='1':
            raise ValueError('Unrelated local commits')
        if git('diff','--name-only','HEAD^','HEAD','--','.',':(exclude)cafe/'+day):raise ValueError('Wrong commit scope')
    else:git('merge','--ff-only','origin/main')

def deploy(day):
    path='cafe/'+day
    sync(day)
    if not git('status','--porcelain','--',path) and not git('rev-list','origin/main..HEAD'):return
    from hakam.publishing_manager import verify_release
    from hakam import cafe
    for slot in read(ROOT/path/'release.json')['slots']:
        item=cafe.select(datetime.fromisoformat(day+'T'+slot),{'posts':[]})
        verify_release(item)
        with tempfile.TemporaryDirectory() as td:cafe.stage(item,Path(td))
    rows=read(ROOT/path/'agents.json')
    if set(rows)!=set(ROLES) or any(row['status'] not in ('pass','warning') for row in rows.values()) or rows[ROLES[-1]]['checked']['release']!=digest(read(ROOT/path/'release.json')):
        raise ValueError('Missing or stale agent review')
    git('add','--',path)
    if git('diff','--cached','--name-only','--',path):
        git('commit','-m','Hakam daily '+day,'--',path)
    git('push','origin','HEAD:main')

def run():
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['plan','render','daily'])
    ap.add_argument('--day',type=date.fromisoformat,default=datetime.now(ZoneInfo('Africa/Cairo')).date()+timedelta(days=1))
    ap.add_argument('--deploy',action='store_true')
    args=ap.parse_args()
    day=args.day.isoformat()
    f=ROOT/'out/daily'/day
    f.mkdir(parents=True,exist_ok=True)
    if args.deploy:sync(day)
    if not (ROOT/'cafe'/day/'release.json').exists():
        report=Report(f)
        try:
            old=(f/'questions.md').read_bytes() if (f/'questions.md').exists() else None
            b=prepare(f,day,report)
            print((f/'questions.md').read_text('utf8'),flush=True)
            if args.action=='plan':return
            if args.action!='daily' and old!=(f/'questions.md').read_bytes():
                raise ValueError('Read updated preview before rendering')
            report.start(7)
            render(f)
            finish(f,b,report)
        except Exception as exc:
            report.fail(exc)
            raise
    if args.deploy and args.action!='plan':deploy(day)

if __name__=='__main__':run()
