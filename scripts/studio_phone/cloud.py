"""Read-only snapshot generator for the existing Studio metrics repository."""
import html
import os
from pathlib import Path
import re
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from snapshot import mobile_snapshot, seal, unseal, NAMES, ROSTER
from channel_metrics import (INSTAGRAM, TIKTOK, YOUTUBE, instagram_metrics, now,
                             timestamp, youtube_metrics)


def configure(previous):
    # Keep the roster with the counters inside the encrypted document.
    for platform, profiles in ROSTER.items():
        for item in previous[platform]:
            name=item['key']
            value=item['id' if platform=='yt' else 'handle']
            if not re.fullmatch(r'UC[\w-]{22}' if platform=='yt' else r'[a-z0-9._]+',value):
                raise ValueError('Bad profile identity')
            NAMES[name]=item['name']
            profiles[name]=value


def youtube():
    from public_uploads import snapshot
    result={}
    with httpx.Client(timeout=18,follow_redirects=False) as client:
        auth = client.post('https://oauth2.googleapis.com/token', data={
            'client_id':os.environ['YT_CLIENT_ID'], 'client_secret':os.environ['YT_CLIENT_SECRET'],
            'refresh_token':os.environ['YT_REFRESH_TOKEN'],'grant_type':'refresh_token'
        }).raise_for_status().json()
        def get(resource,**query):
            return client.get('https://www.googleapis.com/youtube/v3/'+resource,params=query,
                headers={'Authorization':'Bearer '+auth['access_token']}).raise_for_status().json()
        channels=get('channels',part='snippet,statistics,contentDetails',id=','.join(YOUTUBE.values()))
        selected={c['id']:c for c in channels['items']}
        for key,identity in YOUTUBE.items():
            try:
                profile=snapshot(get,key,selected[identity],False)
                if not profile['recent'] and profile['videos']:
                    continue
                result[key]=youtube_metrics(profile)
            except (KeyError,TypeError,ValueError,httpx.HTTPError):
                continue
    return result


def instagram(key):
    if key!='mmi':
        from studio_metrics import ig
        profile=ig(key)
        if profile['name'].lower()!=INSTAGRAM[key]:
            raise ValueError('Wrong profile')
        return profile
    # Masri Made It's protected sign-in stays on the Windows PC.
    name=INSTAGRAM[key]
    page=html.unescape(httpx.get('https://www.instagram.com/'+name+'/',timeout=12).raise_for_status().text)
    meta=re.search(r'<meta property="og:description" content="([^"]+)',page)
    if not meta or '(@'+name+')' not in meta[1].lower():
        raise ValueError('No verified public profile')
    fields=re.match(r'([\d,]+) Followers, [\d,]+ Following, ([\d,]+) Posts\b',meta[1])
    if not fields:
        raise ValueError('No exact counters')
    followers,posts=[int(x.replace(',','')) for x in fields.groups()]
    return instagram_metrics(dict(name=name,followers=followers,posts=posts,updated=now()),[])


def tiktok(key,previous):
    import tt_counts
    handle=TIKTOK[key]
    profile=tt_counts.read_profile(handle)
    history={}
    if key=='both':
        # Buffer history can include posts outside the public embed. Check the shared
        # account only. A prior video reading keeps its original time.
        prior=next((r for r in previous.get('tt',[]) if r['key']==key),{})
        history={'recent': [dict(row, url=f'https://www.tiktok.com/@{handle}/video/'+row['id'])
                            for row in prior.get('recent',[])]}
        last=prior.get('historyAt')
        history['updated']=last
        if os.getenv('BUFFER_API_KEY') and time.time()-timestamp(last)>=3600:
            try:
                from studio_metrics import tiktok as read_history
                history=read_history()
            except Exception:
                pass
    rows=tt_counts.combine(handle,profile,history)['recent']
    details={}
    for item in rows[:3]:
        try:
            details[item['id']]=tt_counts.read_video(handle,item['id'])
        except Exception:
            break
    profile['details']=details
    return tt_counts.combine(handle,profile,history)


def collect(previous):
    current={}
    with ThreadPoolExecutor(5) as pool:
        jobs={('yt','all'):pool.submit(youtube)}
        jobs.update({('ig',k):pool.submit(instagram,k) for k in INSTAGRAM})
        jobs.update({('tt',k):pool.submit(tiktok,k,previous) for k in TIKTOK})
        for (platform,k),job in jobs.items():
            try:
                readings=job.result()
                if platform=='yt':
                    for name,profile in readings.items():
                        current.setdefault(name,{})['yt']=profile
                else:
                    current.setdefault(k,{})[platform]=readings
            except Exception:
                # Never print remote exceptions, response bodies or URLs containing credentials.
                continue
    if not current:
        raise RuntimeError('No readings received. Previous encrypted snapshot retained.')
    return mobile_snapshot(current,previous)


if __name__=='__main__':
    product=Path(os.environ['RUNNER_TEMP'])/'phone-data.json'
    key=bytes.fromhex(os.environ['STUDIO_PHONE_KEY'])
    if len(key)!=16:
        raise ValueError('Invalid dashboard encryption key')
    previous=unseal(product.read_text(),key)
    configure(previous)
    output=collect(previous)
    encrypted=seal(output,key)
    if unseal(encrypted,key)!=output:
        raise RuntimeError('Snapshot verification failed')
    product.write_text(encrypted)
    print('Updated profiles:',sum(not p.get('saved') for platform in ('yt','ig','tt') for p in output[platform]))
