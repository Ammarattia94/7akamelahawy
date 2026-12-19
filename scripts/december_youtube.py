"""Schedule the owner's dated December batch only. Hold ambiguous uploads for reconciliation."""
from pathlib import Path
import json,os,hashlib,time
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from collections import Counter
from agency_gate import normalize
from book_recoveries import ledger,record,CHANNEL,verify
from hakam import state,cafe,career_slot
from hakam.advance_gate import POSTPONED
from hakam.config import ROOT,load_config
from hakam.publishing_manager import verify_release
from hakam.publish.youtube import YouTube
TZ=ZoneInfo('Africa/Cairo')
STAGED=ROOT/'out/december-youtube'
EARLY={
 20:((44162,3455),'36bae835508e2751e86d4ff16a7431ebc3c48c456d37c414b0325efd1d1ed13b'),
 21:((19085,35664),'14027ff78b457a5a6af7c665d96415ad41a0effb07e665fdd75343e8f0a2e25b'),
 22:((37666,125781),'aa0b84d29f8851e4623aac3e91c6b98e8ba7d4e571ece4fd5517dd09b41c9f93')}
PLAYERS=[58864,119296,5486,44352,362842,15951,221025,48280,15760,60444,27394,5757,34572,325443,40423,3515,160438,81789]
def read(p):return json.loads(p.read_text(encoding='utf8'))
def booking_rows(n,history):
    if n not in range(20,32):raise ValueError("Outside approved range")
    day=f'2026-12-{n}'
    d=ROOT/'cafe'/day
    info=read(d/'release.json')
    creative=read(d/'creative.json')
    if n not in EARLY and creative['icon']!='dec'+str(n):raise ValueError('Undated art')
    roles=read(d/'agents.json')
    if len(roles)!=11 or any(x['status'] not in ('pass','warning') for x in roles.values()):raise ValueError('Incomplete checks')
    sig=hashlib.sha256(json.dumps(info,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    if n in EARLY and sig!=EARLY[n][1]:raise ValueError('Changed original queue')
    if roles['22-publishing-manager']['checked']['release']!=sig:raise ValueError('Stale checks')
    people={r['tm_id']:r for r in read(ROOT/'morning/players.json')}
    blocked,names=career_slot.used(history)
    cfg=load_config()
    times=cfg['schedule']['slots']
    if times!=['10:00','12:00','13:00','15:00','17:00','19:00','22:00']:raise ValueError('Timetable changed')
    cap=cfg['youtube']['max_per_day']+cfg['youtube']['career_extra_shorts']
    if len(times)-1>cap:raise ValueError('Too many Shorts on release day')
    for i,t in enumerate(times):
        at=datetime.fromisoformat(day+'T'+t).replace(tzinfo=TZ)
        if i<2:
            from hakam.cafe_check import normalized
            pid=EARLY[n][0][i] if n in EARLY else PLAYERS[(n-23)*2+i]
            ep=people[pid]
            if pid in blocked or any(normalized(x.casefold()) in names for x in [ep['name_ar'],ep['name_en'],*ep.get('aliases',[])]):raise ValueError('Used career player '+str(pid))
            m=career_slot.build(ROOT/'morning'/f'tm{pid}',ep,at,STAGED)
        else:
            m=cafe.select(at,history)
            if not m:raise ValueError('Previously released or unavailable slot')
            verify_release(m);cafe.stage(m,STAGED)
        long=m.get('part')=='Full'
        head=m['assets']['title'] if i<2 else m['name_ar']
        if i<2:head+=' | محطة '+str(ep['clubs'][1][2]).translate(str.maketrans('0123456789','٠١٢٣٤٥٦٧٨٩'))
        title=normalize(head+('' if long else ' #shorts'))[:100]
        desc=normalize(m['caption']+('' if long else '\n\n#shorts #كورة #حكم_القهاوي'))[:4900]
        yield at,m,title,desc,long
RESET=datetime(2026,12,20,8,0,tzinfo=timezone.utc)
def catchup_rows(history):
    for key,(old_hour,new_hour,sig) in POSTPONED.items():
        at=datetime(2026,12,20,new_hour,tzinfo=TZ)
        m=cafe.select(datetime(2026,12,19,old_hour,tzinfo=TZ),{'posts':[]})
        if not m or m['id']!=key or m['video_hash']!=sig:raise ValueError('Deferred release changed')
        if any(x.get('youtube') and (x.get('id')==key or x.get('video_hash')==sig) for x in history['posts']):
            raise ValueError('Already published to YouTube')
        verify_release(m);cafe.stage(m,STAGED)
        yield at,m,normalize(m['name_ar']+' #shorts')[:100],normalize(m['caption']+'\n\n#shorts #كورة #حكم_القهاوي')[:4900],False
def quota_refusal(key,item,at,sig):
    # Action 50511798204 got 429 on the session-opening POST. No session or PUT.
    return (key=='tm35664' and at.isoformat()=='2026-12-21T12:00:00+02:00'
            and sig=='03ecc56b85a58b3ae8139b744923adedbe927dff85c3021e66ecca9c9c7bc65b'
            and item==dict(batch='dec-2026',at=at.isoformat(),sha256=sig,
                          uploaded='2026-12-19T16:36:50.686300+00:00'))
def main():
    wake=os.environ.get('GITHUB_EVENT_NAME')=='schedule' or os.environ.get('MODE')=='resume'
    now=datetime.now(timezone.utc)
    if wake and (now<RESET or now.astimezone(TZ).date()!=RESET.astimezone(TZ).date()):return
    low,high=(21,31) if wake else (int(os.environ['FIRST_DAY']),int(os.environ['LAST_DAY']))
    if not 20<=low<=high<=31:raise ValueError('Scope')
    mode='all' if wake else os.environ.get('MODE','verify')
    if mode not in ('verify','full','all'):raise ValueError('Mode')
    if mode!='verify' and now<RESET:raise ValueError('Daily upload quota is exhausted')
    history=state.load()
    days=[21,22,28,29,30,31] if wake else list(range(low,high+1))
    rows=[row for n in days for row in booking_rows(n,history)]
    if wake or (mode=='verify' and low==20):rows+=list(catchup_rows(history))
    for values in ([r[1]['id'] for r in rows],[r[1]['video_hash'] for r in rows],[r[2] for r in rows],[career_slot.digest(STAGED/r[1]['cover']) for r in rows]):
        if len(values)!=len(set(values)):raise ValueError('Repeated ID, video, title or cover')
    yt=YouTube(os.environ['YT_CLIENT_ID'],os.environ['YT_CLIENT_SECRET'],os.environ['YT_REFRESH_TOKEN'])
    def query(resource,**params):
        r=yt.http.get('https://www.googleapis.com/youtube/v3/'+resource,params=params,headers=yt._auth())
        r.raise_for_status();return r.json()
    def account():
        channels=query('channels',part='contentDetails',mine='true')['items']
        if [c['id'] for c in channels]!=[CHANNEL]:raise ValueError("Wrong authenticated channel")
        return channels[0]['contentDetails']['relatedPlaylists']['uploads']
    plist=account()
    prior={};more={}
    for page in range(5):
        lst=query('playlistItems',part='contentDetails',playlistId=plist,maxResults=50,**more)
        ids=','.join(r['contentDetails']['videoId'] for r in lst['items'])
        if ids:
            for v in query('videos',part='snippet,status',id=ids,maxResults=50)['items']:
                if v['snippet']['channelId']!=CHANNEL:raise ValueError('Invalid channel')
                prior[v['id']]=v
        if not lst.get('nextPageToken'):break
        more={'pageToken':lst['nextPageToken']}
    cache,_=ledger()
    if mode=='verify' and now<RESET:
        for h in (19,22):
            slot=datetime(2026,12,19,h,tzinfo=TZ)
            count=sum(bool(v['status'].get('publishAt')) and datetime.fromisoformat(v['status']['publishAt'])==slot for v in prior.values())
            print('Dec 19',h,'scheduled count',count,flush=True)
    print('Authenticated channel',CHANNEL,'matching candidates',len(rows),flush=True)
    def check(vid,at,title):
        v,=query('videos',part='snippet,status',id=vid)['items']
        verify(v,at,title)
        return v
    for at,m,title,desc,long in sorted(rows,key=lambda r:r[0]):
        key=m['id'];sig=m['video_hash'];item=cache.get(key)
        if at<=datetime.now(timezone.utc):
            if key in POSTPONED and item and item.get('verified') and item.get('video') and item.get('sha256')==sig:
                continue
            if key in POSTPONED:
                print('Hold elapsed deferred slot',key,flush=True)
                continue
            raise ValueError('Elapsed slot')
        if mode=='full' and not long:continue
        refused=quota_refusal(key,item,at,sig)
        if item and not refused:
            if item.get('sha256')!=sig or item.get('at')!=at.isoformat() or not item.get('video'):
                raise ValueError('Hold existing reservation '+key)
            check(item['video'],at,title)
            print('Verified',key,item['video'],at.isoformat(),flush=True)
            if item.get('verified') and (item.get('cover') or not long):continue
            vid=item['video'];current=item
        else:
            if any(x.get('sha256')==sig or x.get('at')==at.isoformat() for k,x in cache.items() if k!=key):raise ValueError('Already reserved '+key)
            if any(v['snippet']['title']==title or (v['status'].get('publishAt') and datetime.fromisoformat(v['status']['publishAt'])==at) for v in prior.values()):raise ValueError('Occupied YouTube slot or duplicate title '+key)
            print('Available',key,at.isoformat(),flush=True)
            if mode=='verify':continue
            account()
            reserved=dict(batch='dec-2026',at=at.isoformat(),uploaded=datetime.now(timezone.utc).isoformat(),sha256=sig)
            if refused:reserved.update(previous_http_429=item['uploaded'])
            record(key,reserved,item if refused else None)
            vid=yt.upload_short(STAGED/m['video'],title,desc,['كورة','كرة القدم','football quiz']+([] if long else ['shorts']),publish_at=at)
            print('YouTube returned',key,vid,flush=True)
            current=dict(reserved,video=vid)
            record(key,current,reserved)
        for delay in (1,3,6,12,24):
            time.sleep(delay)
            try:
                check(vid,at,title);break
            except (ValueError,KeyError):
                if delay==24:raise
        if mode=='verify':continue
        ok=False
        try:
            yt.set_thumbnail(vid,(STAGED/m['cover']).read_bytes())
            ok=True
        except Exception as ex:
            print('Cover unconfirmed',key,type(ex).__name__,flush=True)
        check(vid,at,title)
        final=dict(current,verified=True,cover=ok)
        record(key,final,current);cache[key]=final
        print('Confirmed',key,vid,at.isoformat(),'cover',ok,flush=True)
        if long and not ok:raise ValueError('Full cover needs attention')
if __name__=='__main__':main()
