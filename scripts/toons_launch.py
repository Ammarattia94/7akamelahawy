import hashlib, json, time
from pathlib import Path
import httpx
from upload_toon import login,TOONS_CHANNEL,RAW,REPO
assets={
'pele-promise':('pele-promise_post.mp4','349fd400c9f4b964636d6618547b3fe940aae18eea85a9118805c60a272ae021'),
'maradona-1986':('maradona-1986_post.mp4','7efba552d66de74b72b2d264d34e23873e3c7de2651227e85f7defc7cd60506f'),
'garrincha':('garrincha_ig.mp4','8d0f7078fbfd1f9658a6564f437e72181975d745f94cd7f86d9b699c0e1f54ee')}
yt=login()
http=httpx.Client(timeout=180,follow_redirects=True)
def api(resource,**kw):
 return http.get('https://www.googleapis.com/youtube/v3/'+resource,params=kw,headers=yt._auth()).raise_for_status().json()['items']
channel,=api('channels',part='contentDetails',mine='true')
assert channel['id']==TOONS_CHANNEL
existing={i['snippet']['title']:i['snippet']['resourceId']['videoId'] for i in api('playlistItems',part='snippet',playlistId=channel['contentDetails']['relatedPlaylists']['uploads'],maxResults=50)}
for slug,(name,digest) in assets.items():
 meta=http.get(f'{RAW}/posts/{slug}/youtube.json').raise_for_status().json()
 title=meta['title'].replace('Toon Ammar','Toons Ammar')
 vid=existing.get(title) or existing.get(meta['title'])
 if not vid:
  file=Path(name)
  file.write_bytes(http.get(f'https://github.com/{REPO}/releases/download/{slug}/{name}').raise_for_status().content)
  if hashlib.sha256(file.read_bytes()).hexdigest()!=digest:raise ValueError('Wrong export')
  vid=yt.upload_short(file,title,meta['description'].replace('Toon Ammar','Toons Ammar'),meta.get('tags',[]),lang='en')
 print('VIDEO',slug,vid,flush=True)
 for _ in range(30):
  videos=api('videos',part='snippet,status',id=vid)
  if videos:
   item=videos[0]
   assert item['snippet']['channelId']==TOONS_CHANNEL
   status=item['status']
   if status['uploadStatus'] in ('rejected','failed','deleted'):raise ValueError(status['uploadStatus'])
   if status['privacyStatus']=='public':break
  time.sleep(3)
 else:raise RuntimeError('Public status unverified')
 print('PUBLIC',slug,vid,flush=True)
 try:yt.set_thumbnail(vid,http.get(f'{RAW}/covers/{slug}.jpg').raise_for_status().content)
 except Exception:print('Thumbnail unavailable',slug)
