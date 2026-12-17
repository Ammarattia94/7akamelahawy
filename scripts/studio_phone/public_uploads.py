from channel_metrics import YOUTUBE as ids, now
owner={}

def snapshot(get, key, channel, authenticated):
    cid = ids[key]
    if channel['id'] != cid:
        raise ValueError('Unverified channel')
    st = channel['statistics']
    pl = channel['contentDetails']['relatedPlaylists']['uploads']
    rows, seen, scheduled, others = [], set(), [], {'private':0,'unlisted':0}
    cursor = None
    for _ in range(10):
        page = get('playlistItems', part='contentDetails', playlistId=pl, maxResults=50,
                   **({'pageToken':cursor} if cursor else {}))
        batch = list(dict.fromkeys(it['contentDetails']['videoId'] for it in page['items']))
        batch = [v for v in batch if v not in seen]
        seen.update(batch)
        if batch:
            items = get('videos', id=','.join(batch), part='snippet,status,statistics', maxResults=50)['items']
            if {v['id'] for v in items} != set(batch):
                raise ValueError('Incomplete video response')
            for v in items:
                sn, status = v['snippet'], v['status']
                if sn['channelId'] != cid:
                    raise ValueError('Channel mismatch')
                visibility = status['privacyStatus']
                if visibility != 'public':
                    if authenticated and visibility == 'private' and status.get('publishAt'):
                        scheduled.append(status['publishAt'])
                    elif authenticated and visibility in others:
                        others[visibility] += 1
                    continue
                stats = v.get('statistics',{})
                rows.append(dict(id=v['id'], title=sn['title'], published=sn['publishedAt'],
                    **{k:int(stats[f]) if f in stats else None for k,f in
                       [('views','viewCount'),('likes','likeCount'),('comments','commentCount')]}))
        cursor = page.get('nextPageToken')
        if not cursor:
            break
    rows.sort(key=lambda r:r['published'], reverse=True)
    updated = now()
    snapshot = dict(id=cid, name=channel.get('snippet',{}).get('title'), updated=updated,
        views=int(st['viewCount']) if 'viewCount' in st else None, videos=int(st['videoCount']),
        subscribers=int(st['subscriberCount']) if 'subscriberCount' in st and not st.get('hiddenSubscriberCount') else None,
        recent=rows, complete=not cursor, schema=2, source='YouTube Data API')
    if authenticated and not cursor:
        owner[key] = dict(**others, scheduled=len(scheduled), next=min(scheduled,default=None), updated=updated)
    return snapshot
