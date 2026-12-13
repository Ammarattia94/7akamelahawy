"""Only the goal game. Windows runs this locally. All content lives under ignored out/."""
from datetime import datetime
from pathlib import Path
import hashlib
import json
import logging
import random
import re
import subprocess as sp
import sys
import tempfile
from zoneinfo import ZoneInfo
from goal_inbox import BOT, ROOT, save, submit, sync

sys.path.insert(0, str(BOT/"src"))
from hakam.render import goal
from hakam.render.card import ar_num

TOON = BOT.parents[1]/"Toons ammar"
BUFFER = ROOT/"reserve"
LOCAL = ROOT/"rounds"
# Factual play references. No footage, player likeness, soundtrack or graphics are copied.
PLAYS = [
    ("Lionel Messi","Liverpool",2019,"free"),
    ("Cristiano Ronaldo","Juventus",2018,"overhead"),
    ("Zinedine Zidane","Leverkusen",2002,"volley"),
    ("Wayne Rooney","Manchester City",2011,"overhead"),
    ("Mohamed Salah","Chelsea",2019,"run"),
    ("David Beckham","Greece",2001,"free"),
    ("Gareth Bale","Liverpool",2018,"overhead"),
    ("Dennis Bergkamp","Argentina",1998,"run"),
    ("Roberto Carlos","France",1997,"free"),
    ("Lionel Messi","Getafe",2007,"run"),
    ("Ronaldinho","England",2002,"free"),
    ("Cristiano Ronaldo","Portsmouth",2008,"free"),
    ("Marco van Basten","USSR",1988,"volley"),
    ("Diego Maradona","England",1986,"run"),
    ("James Rodriguez","Uruguay",2014,"volley"),
    ("Thierry Henry","Manchester United",2000,"volley"),
    ("Mohamed Salah","Manchester City",2021,"run"),
    ("David Beckham","Wimbledon",1996,"chip"),
    ("Zlatan Ibrahimovic","England",2012,"overhead"),
    ("Kylian Mbappe","Argentina",2022,"volley"),
    ("Lionel Messi","Betis",2019,"chip"),
    ("Neymar","Villarreal",2015,"volley"),
    ("Cristiano Ronaldo","Spain",2018,"free"),
    ("Andres Iniesta","Chelsea",2009,"run"),
    ("Robin van Persie","Aston Villa",2013,"volley"),
    ("Gareth Bale","Barcelona",2014,"run"),
    ("Eric Cantona","Sunderland",1996,"chip"),
    ("Ronaldinho","Villarreal",2006,"overhead"),
    ("Lionel Messi","Athletic Bilbao",2015,"run"),
    ("Son Heung Min","Burnley",2019,"run"),
    ("Diego Forlan","Germany",2010,"volley"),
    ("Dimitri Payet","Crystal Palace",2016,"free"),
    ("Rivaldo","Valencia",2001,"overhead"),
    ("Mario Gotze","Argentina",2014,"volley"),
    ("Cristiano Ronaldo","Arsenal",2009,"free"),
    ("Ronaldinho","Real Madrid",2005,"run"),
    ("Sergio Aguero","QPR",2012,"run"),
    ("Gareth Bale","West Ham",2013,"run"),
    ("Lionel Messi","United States",2016,"free"),
    ("Neymar","Flamengo",2011,"run"),
]
def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def reference(play):
    player, opponent, year, style = play
    query = f"ytsearch8:{player} vs {opponent} {year} goal {style if style!='run' else ''}"
    res = sp.run(["yt-dlp","--ignore-config","--flat-playlist","--socket-timeout","7","--retries","1",
                  "--extractor-retries","1","--encoding","utf-8","--print","%(id)s %(title)s",query],
                  timeout=55,capture_output=True,encoding="utf8",errors="replace",check=True)
    for row in res.stdout.splitlines():
        vid, _, title = row.partition(" ")
        title = title.casefold()
        if re.fullmatch(r"[\w-]{11}",vid,re.ASCII) and player.split()[-1].lower() in title and opponent.split()[0].lower() in title and not re.search(r"efootball|fc 2[0-9]|gameplay|pes 20|fan edit",title):
            return "https://www.youtube.com/watch?v="+vid
    return None


def run(cmd):
    sp.run(cmd,check=True,timeout=900)


def make(dest, index, seed, link):
    play=PLAYS[index]
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        tmp=Path(tmp)
        raw=tmp/"scene.mp4"
        finished=tmp/"pack"
        finished.mkdir()
        run([TOON/".venv/Scripts/python.exe",BOT/"scripts/goal_scene.py",raw,play[3],str(seed)])
        plate=goal.frame_design()
        reel=goal.GoalReel(seed)
        plate.convert("RGB").save(tmp/"plate.png")
        with (tmp/"menu.rgb").open("wb") as stream:
            stream.writelines(reel.opening())
        goal.soundtrack(tmp/"sfx.wav",9*goal.FPS,reel)
        video=finished/"reel.mp4"
        ff=["ffmpeg","-v","error","-nostdin","-y"]
        run([*ff,"-loop","1","-framerate","30","-i",tmp/"plate.png","-i",raw,"-i",tmp/"sfx.wav",
             "-f","rawvideo","-pix_fmt","rgb24","-s","1080x1920","-framerate","30","-i",tmp/"menu.rgb",
             "-filter_complex","[1:v]fps=30[action];[0:v][action]overlay=36:582:eof_action=repeat[body];[3:v]fps=30,setsar=1[start];[start][body]concat=n=2:v=1:a=0[v]","-map","[v]","-map","2:a",
             "-t",str(10.5+goal.INTRO_SECONDS),"-c:v","libx264","-threads","4","-preset","veryfast","-crf","16","-pix_fmt","yuv420p",
             "-c:a","aac","-b:a","112k","-movflags","+faststart",video])
        goal.export_grid_cover(video,finished/"cover.jpg",at=goal.INTRO_SECONDS+3.6)
        run([*ff,"-xerror","-i",video,"-f","null","-"])
        if not 50000 < video.stat().st_size < 49000000:
            raise ValueError("Unexpected delivery size")
        hint = "تخيّل كرتوني لجون من سنة "+ar_num(play[2])+" ⚽"
        (finished/"caption.txt").write_text(goal.CAPTION.replace("⚽", "⚽\n"+hint,1)+"\n",encoding="utf8")
        save(finished/"private.json",dict(index=index,play=play,seed=seed,reference=link))
        finished.rename(dest)


def candidates(day):
    hist=sorted([*LOCAL.glob("*/private.json"),*BUFFER.glob("*/private.json")],key=lambda p:p.stat().st_mtime)
    old=[load(p)["index"] for p in hist]
    ids=[i for i in range(len(PLAYS)) if i not in old[-(len(PLAYS)-1):]]
    random.Random(day+str(len(hist))).shuffle(ids)
    prev=PLAYS[old[-1]] if old else ("","","","")
    return sorted(ids,key=lambda i: (PLAYS[i][0]==prev[0],PLAYS[i][3]==prev[3]))


def prepare(day, dest, reserve=False):
    for attempt,index in enumerate(candidates(day)[:6]):
        try:
            link=None
            if not reserve:
                try:
                    link=reference(PLAYS[index])
                except (OSError,sp.SubprocessError):
                    logging.warning("Link search failed, trying replacement")
                if not link and attempt<2:
                    continue
                if not link and next(BUFFER.glob("*/private.json"),None):
                    break
            seed=int(hashlib.sha256(f"{day}-{index}-{dest.name}".encode()).hexdigest()[:7],16)
            make(dest,index,seed,link)
            return
        except Exception:
            logging.exception("Candidate failed")
    if not reserve:
        for item in sorted(BUFFER.glob("*/private.json")):
            if (item.parent/"reel.mp4").exists():
                item.parent.rename(dest)
                return
    raise RuntimeError("No ready animation. Retry on next timer.")


def replenish(day):
    BUFFER.mkdir(exist_ok=True,parents=True)
    for n in range(3):
        dest=BUFFER/str(n)
        if not dest.exists():
            prepare(day,dest,True)


def tick(now):
    day=now.date().isoformat()
    try:
        sync()
    except Exception:
        logging.exception("Pending review check will retry")
    if now.hour<9:
        return
    # The launch day's revised custom animation is the first round.
    if day=="2026-12-13":
        record=ROOT/"reviews"/"continuous-006.json"
        if not record.exists() or load(record)["status"]=="queued":
            submit(BOT/"out/goal/006","continuous-006")
        replenish(day)
        return
    # A failed upload is retried with exactly the same bytes. A rejection gets a fresh candidate.
    labels=[day]+[day+"-"+str(n) for n in range(2,100)]
    for label in labels:
        record=ROOT/"reviews"/(label+".json")
        if record.exists() and load(record)["status"]=="rejected":
            continue
        pack=LOCAL/label
        if not pack.exists():
            prepare(day,pack)
        if not record.exists() or load(record)["status"]=="queued":
            submit(pack,label)
        break
    replenish(day)


if __name__=="__main__":
    ROOT.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=ROOT/"pc.log",level=logging.INFO,format="%(asctime)s %(message)s")
    now=datetime.now(ZoneInfo("Africa/Cairo"))
    try:
        if sys.argv[1:]==["--buffer"]:
            replenish(now.date().isoformat())
        else:
            tick(now)
        logging.info("Daily check completed")
    except Exception:
        logging.exception("Daily check failed")
        raise


