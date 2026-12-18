"""Render and inspect a morning café quiz. Release requires a separate visual review."""
from pathlib import Path
import argparse
import json
import subprocess
import numpy as np
from PIL import Image, ImageStat, ImageChops
from hakam.config import ROOT
from hakam.career_slot import digest, identity, template_id, used
from hakam import state
from hakam.render import cafe_crests as art
from hakam.render.card import ar_num

BASE=ROOT/"morning"


def inspect(ep, folder):
    video=folder/"short.mp4"
    ff=["ffmpeg","-nostdin","-v","error","-xerror","-i",str(video)]
    meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(video)]))
    streams={s["codec_type"]:s for s in meta["streams"]}
    v=streams["video"]
    total=art.INTRO+30*(art.TIMER+art.HOLD)
    if (v["width"],v["height"],v["r_frame_rate"],int(v["nb_frames"]))!=(720,1280,"30/1",total):
        raise ValueError("Unexpected crest format")
    audio=np.frombuffer(subprocess.check_output(ff+["-vn","-ac","1","-ar","24000","-f","s16le","-"]),dtype="<i2")
    if abs(len(audio)/24000-total/30)>.06:
        raise ValueError("Truncated sound")
    for at in [0,29,65]+[art.INTRO+30*s for s in range(21)]+[art.INTRO+608]:
        if np.abs(audio[at*800:at*800+2700].astype(float)).max()<400:
            raise ValueError(f"Missing sound at frame {at}")
    cover=art.cover(ep)
    def match(a,b):
        for y in range(150,1020,48):
            diff=ImageChops.difference(a.crop((40,y,680,y+48)),b.crop((40,y,680,y+48)))
            if max(ImageStat.Stat(diff).mean)>7:
                raise ValueError(f"Incorrect artwork at y={y}")
    jpg=Image.open(folder/"cover.jpg").convert("RGB")
    match(cover,jpg)
    moments=[0,74,133,149,178,179,283,284,433,434,733,734,total-1]
    select="+".join(f"eq(n\\,{k})" for k in moments)
    raw=subprocess.check_output(ff+["-an","-vf","select="+select,"-fps_mode","passthrough",
                                 "-f","rawvideo","-pix_fmt","rgb24","-"])
    n=720*1280*3
    if len(raw)!=n*len(moments):
        raise ValueError("Frame count mismatch")
    frames={f:Image.frombytes("RGB",art.SIZE,raw[i*n:i*n+n]) for i,f in enumerate(moments)}
    for f,im in frames.items():
        t=f-art.INTRO
        if t<0:
            ref=art.menu.draw(art.TOPICS,art.MODES,art.routes(ep),min(f,74)).convert("RGB").resize(art.SIZE,Image.Resampling.LANCZOS)
        elif t<45:
            ref=cover
        elif t<600:
            ref=art.panel(ep,1+int(t>=150)+int(t>=300))
            art.timer(ref,t//3*3)
        else:
            ref=art.panel(ep,3,True)
        match(ref,im)
    sheet=Image.new("RGB",(1620,480))
    for i,k in enumerate([74,149,179,284,434,734]):
        sheet.paste(frames[k].resize((270,480),Image.Resampling.LANCZOS),(i*270,0))
    sheet.save(folder/"frames.jpg",quality=96)
    crops=Image.new("RGB",(1080,960))
    for i,img in enumerate([jpg,frames[149]]):
        for j,h in enumerate([1280,960,900,720]):
            box=img.crop((0,640-h//2,720,640+h//2))
            crops.paste(box.resize((270,round(h*3/8)),Image.Resampling.LANCZOS),(270*j,i*480))
    crops.save(folder/"crops.jpg",quality=96)
    print(ep["name_en"],"decoded",total,"frames and audio, checked menu, timed crests, reveal and cover",flush=True)


def package(ep, folder):
    _,club,year=ep["clubs"][0]
    title=f"خمّن اللاعب من الشعارات | لعبت مع {club} سنة {ar_num(year)}"
    item=dict(identity=identity(ep),template_id=template_id(),mp4=digest(folder/"short.mp4"),
              jpg=digest(folder/"cover.jpg"),video_cover_timestamp_ms=art.COVER_MS,title=title,
              caption=title+" ⚽\n٣ شعارات و٢٠ ثانية.. عرفته من أنهي شعار؟\n#حكم_القهاوي #خمن_اللاعب #كورة")
    (folder/"review.json").write_text(json.dumps(item,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["render","inspect","approve"])
    parser.add_argument("ids",type=int,nargs="+")
    args=parser.parse_args()
    rows=json.loads((BASE/"players.json").read_text(encoding="utf8"))
    ids,names=used(state.load())
    from hakam.cafe_check import normalized
    if len({r["tm_id"] for r in rows})!=len(rows) or len({r["name_ar"] for r in rows})!=len(rows):
        raise ValueError("Duplicate player")
    for pid in args.ids:
        ep=next(r for r in rows if r["tm_id"]==pid)
        if pid in ids or any(normalized(x.casefold()) in names for x in [ep["name_ar"],ep["name_en"],*ep.get("aliases",[])]):
            raise ValueError(f"Previously featured {pid}")
        years=[c[2] for c in ep["clubs"]]
        if len(set(years))!=3 or years!=sorted(years) or len({c[0] for c in ep["clubs"]})!=3 or not ep["sources"]:
            raise ValueError("Check crest order and sources")
        folder=BASE/f"tm{pid}"
        if args.action=="render":
            art.render(ep,folder)
        inspect(ep,folder)
        if args.action=="approve":
            package(ep,folder)

if __name__=="__main__":
    main()
