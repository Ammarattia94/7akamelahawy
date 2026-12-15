"""Read two independent channels and seal the dashboard payload for the owner's PC."""
import os,json,base64
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
import httpx
from nacl.public import SealedBox,PublicKey
from hakam.publish.youtube import YouTube

KEY='9dd49eba01a0154212aa104944c2e2de365e1033e184d8a3ce25d3ad64962200'
def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def yt(k):
    token=os.environ['TOONS_YT_REFRESH_TOKEN' if k=='ta' else 'YT_REFRESH_TOKEN']
    with httpx.Client(timeout=15) as c:
        auth=YouTube(os.environ['YT_CLIENT_ID'],os.environ['YT_CLIENT_SECRET'],token,c)._auth()
        def query(endpoint,**params):
            return c.get('https://www.googleapis.com/youtube/v3/'+endpoint,params=params,headers=auth).raise_for_status().json()['items']
        ch=query('channels',part='statistics,snippet,contentDetails',mine='true')[0]
        s=ch['statistics']
        result=dict(updated=now(),id=ch['id'],name=ch['snippet']['title'],views=int(s['viewCount']),
                    videos=int(s['videoCount']),subscribers=int(s['subscriberCount']) if 'subscriberCount' in s else None)
        try:
            uploads=query('playlistItems',part='contentDetails',maxResults=25,playlistId=ch['contentDetails']['relatedPlaylists']['uploads'])
            ids=','.join(v['contentDetails']['videoId'] for v in uploads)
            videos=query('videos',part='statistics,snippet,status',id=ids) if ids else []
            result['recent']=[dict(title=v['snippet']['title'],id=v['id'],published=v['snippet']['publishedAt'],
                  views=int(v['statistics']['viewCount']),likes=v['statistics'].get('likeCount'),comments=v['statistics'].get('commentCount'))
                  for v in videos if v['status']['privacyStatus']=='public' and 'viewCount' in v['statistics']]
        except Exception:pass
        try:
            today=datetime.now(timezone.utc).date()
            q=dict(ids='channel==MINE',startDate=str(today-timedelta(days=28)),endDate=str(today-timedelta(days=1)),
                   metrics='views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost')
            r=c.get('https://youtubeanalytics.googleapis.com/v2/reports',params=q,headers=auth)
            if r.is_success and r.json().get('rows'):
                result['report']=dict(zip([h['name'] for h in r.json()['columnHeaders']],r.json()['rows'][0]))
            else:result['reportStatus']=r.status_code
        except Exception:pass
        return result

def ig(k):
    tok=os.environ['TOON_IG_TOKEN' if k=='ta' else 'IG_ACCESS_TOKEN']
    uid=os.environ['TOON_IG_USER_ID' if k=='ta' else 'IG_USER_ID']
    host='graph.instagram.com' if tok.startswith('IG') else 'graph.facebook.com'
    ver='v21.0' if k=='ta' else os.getenv('IG_API_VERSION','').strip('/')
    url='https://'+host+'/'+(ver+'/' if ver else '')+uid
    with httpx.Client(timeout=15) as c:
        def get(path,fields,**params):
            return c.get(url+path,params=dict(access_token=tok,fields=fields,**params)).raise_for_status().json()
        info=get('','username,followers_count,media_count')
        items=get('/media','id,media_type,caption,permalink,like_count,comments_count,timestamp',limit=25)['data']
        result=dict(name=info['username'],followers=info.get('followers_count'),posts=info.get('media_count'),sample=len(items),updated=now())
        for name,field in [('likes','like_count'),('comments','comments_count')]:
            vals=[int(x[field]) for x in items if x.get(field)!=None]
            result[name]=sum(vals) if vals else None
            result[name+'N']=len(vals)
        result['recent']=[]
        insights=True
        for item in items:
            if item.get('media_type')!='VIDEO':continue
            row=dict(at=item.get('timestamp'),title=(item.get('caption') or 'Reel').splitlines()[0][:135],url=item.get('permalink'),likes=item.get('like_count'))
            result['recent'].append(row)
            if len(result['recent'])>5:
                result['recent'].pop()
                break
            if not insights:continue
            try:
                info=c.get(url.rsplit('/',1)[0]+'/'+item['id']+'/insights',params=dict(access_token=tok,metric='views')).raise_for_status().json()
                row['views']=info['data'][0]['values'][0]['value']
            except Exception:insights=False
        return result

def tiktok():
    from buffer_tiktok import connection,graphql
    org,ch=connection()
    query="""{posts(first:25,input:{organizationId:%s filter:{channelIds:[%s] status:[sent]}}){
      edges{node{text dueAt externalLink metrics{type value} metricsUpdatedAt}}}}"""%(json.dumps(org),json.dumps(ch))
    try:
        rows=graphql(query)['posts']['edges']
    except RuntimeError:
        rows=graphql(query.replace('metrics{type value} metricsUpdatedAt',''))['posts']['edges']
    items=[]
    for row in rows:
        node=row['node']
        values={x['type']:x['value'] for x in node.get('metrics') or []}
        items.append(dict(url=node.get('externalLink'),title=(node.get('text') or '').split('\n')[0][:100],at=node.get('dueAt'),
                          updated=node.get('metricsUpdatedAt'),views=values.get('views'),likes=values.get('reactions',values.get('likes')),
                          comments=values.get('comments'),shares=values.get('shares')))
    return dict(updated=now(),recent=items)

def fetch(pair):
    k,platform=pair
    try:return (yt if platform=='yt' else ig)(k)
    except Exception as ex:
        print(k,platform,type(ex).__name__,getattr(getattr(ex,'response',None),'status_code',''))
        return None

if __name__=='__main__':
    result={'hk':{},'ta':{}}
    pairs=[(k,p) for k in result for p in ('yt','ig')]
    with ThreadPoolExecutor(4) as pool:
        for (k,p),row in zip(pairs,pool.map(fetch,pairs)):
            if row:result[k][p]=row
    for platform in ('yt','ig'):
        left,right=[result[k].get(platform,{}) for k in result]
        if left and right and left['name']==right['name'] and left.get('id')==right.get('id'):
            raise RuntimeError('Duplicate linked account')
    if os.getenv('BUFFER_API_KEY'):
        try:result['tt']=tiktok()
        except Exception as exc:print('TikTok unavailable',type(exc).__name__)
    raw=SealedBox(PublicKey(bytes.fromhex(KEY))).encrypt(json.dumps(result,ensure_ascii=False).encode())
    for i in range(0,len(raw),1400):print('STUDIOSEALED',i,base64.b64encode(raw[i:i+1400]).decode())
