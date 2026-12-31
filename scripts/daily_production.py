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
    for script in ['cafe_render/long_quiz.py','category_shorts.py']:
        subprocess.run([sys.executable,str(ROOT/'scripts'/script)],cwd=ROOT,env=env,check=True,timeout=5400)

def poster(folder,batch,target):
    from full_cover import render_cover
    lines=[batch[k].strip() for k in ('headline','subhead')]
    records=[read(p/'creative.json') for p in previous() if (p/'creative.json').exists() and p.name!=target.name]
    if not all(lines) or any(m['lines']==lines for m in records):
        raise ValueError('Missing or repeated headline')
    icon=1 if records and records[-1]['icon']==0 else 0
    render_cover(lines,icon,target/'Full.jpg')
    save(target/'creative.json',dict(lines=lines,icon=icon,shorts=batch['shorts'],template='brass-cafe-v1'))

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
        for src in [f/'quiz.txt',f/'SOURCES.md',long/'chapters.json',long/'timers.json',long/'Full.mp4']+[f/'social'/f'Short-{n}.{ext}' for n in range(1,5) for ext in ['mp4','jpg','json']]:
            shutil.copyfile(src,stage/src.name)
        report.record(7,'pass',dict(exports=sorted(p.name for p in stage.glob('*.mp4'))))
        report.start(6)
        poster(f,b,stage)
        report.record(6,'pass',read(stage/'creative.json'))
        report.start(8)
        rel=package(stage,'day-'+day,b['shorts'],b['title'],description)
        report.record(8,'pass','Cover sizes, centered social crops, first frame, progressive clues, reveal and café sound, 21 timer lengths')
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
