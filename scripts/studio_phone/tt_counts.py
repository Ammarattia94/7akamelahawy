import json, re, httpx
from datetime import datetime, timezone
from channel_metrics import count, now, timestamp, totals

def video_id(url, handle):
    match = re.fullmatch(r'https://(?:www\.)?tiktok\.com/@'+re.escape(handle)+r'/video/(\d+)/?(?:\?.*)?', url or '')
    return match[1] if match else None


def profile_reading(page, handle):
    tag = re.search(r'<script[^>]+id="__FRONTITY_CONNECT_STATE__"[^>]*>(.*?)</script>', page, re.S)
    if not tag:
        raise ValueError('TikTok profile unavailable')
    data = json.loads(tag[1])['source']['data']['/embed/@'+handle]
    user = data['userInfo']
    if (data.get('isError') or user['uniqueId'].lower() != handle or user['privateAccount']
            or user['code'] != 200 or count(user.get('followerCount')) is None):
        raise ValueError('Unverified TikTok account')
    videos = {}
    for row in data['videoList']:
        ident = str(row['id'])
        if row['authorUniqueId'].lower() != handle or row['privateItem'] or not ident.isdigit():
            continue
        videos[ident] = dict(title=(row.get('desc') or 'TikTok').split('\n')[0][:130],
                             views=count(row.get('playCount')))
    return dict(name=handle, updated=now(), followers=count(user.get('followerCount')),
                hearts=count(user.get('heartCount')), videos=videos)


def read_profile(handle):
    page = httpx.get('https://www.tiktok.com/embed/@'+handle, timeout=10).raise_for_status().text
    return profile_reading(page, handle)


def read_video(handle, ident):
    url = f'https://www.tiktok.com/@{handle}/video/{ident}'
    page = httpx.get(url, timeout=9, headers={'Cache-Control':'no-cache'}).raise_for_status().text
    tag = re.search(r'<script[^>]+id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',page,re.S)
    if not tag:
        raise ValueError('Video unavailable')
    item = json.loads(tag[1])['__DEFAULT_SCOPE__']['webapp.video-detail']['itemInfo']['itemStruct']
    if str(item['id']) != ident or item['author']['uniqueId'].lower() != handle:
        raise ValueError('Wrong TikTok post')
    fields = dict(views='playCount', likes='diggCount', comments='commentCount', shares='shareCount')
    values = {key: count(item['stats'].get(src)) for key, src in fields.items()}
    if values['views'] is None:
        raise ValueError('No view count')
    return dict(values, at=datetime.fromtimestamp(int(item['createTime']), timezone.utc).isoformat(), publicAt=now())


def combine(handle, profile, history):
    if profile.get('name') != handle:
        profile = {}
    videos = profile.get('videos', {})
    checked = profile.get('updated')
    items = {}
    for row in history.get('recent', []):
        ident = video_id(row.get('url'), handle)
        if not ident or (ident in items and timestamp(items[ident].get('updated')) >= timestamp(row.get('updated'))):
            continue
        item = dict(row)
        if not item.get('views') and timestamp(item.get('updated')) <= timestamp(item.get('at')) + 60:
            item.update(views=None, likes=None, comments=None, shares=None)
        items[ident] = item
    for ident, video in videos.items():
        row = items.setdefault(ident, dict(url=f'https://www.tiktok.com/@{handle}/video/{ident}', title=video['title']))
        if timestamp(checked) >= timestamp(row.get('updated')) and video.get('views') is not None:
            row.update(views=video['views'], viewsAt=checked)
    for ident, row in items.items():
        detail = profile.get('details', {}).get(ident, {})
        if detail.get('publicAt') and timestamp(detail['publicAt']) >= timestamp(row.get('updated')):
            if timestamp(detail['publicAt']) >= timestamp(row.get('viewsAt')):
                row.update(views=detail['views'], viewsAt=detail['publicAt'])
            row.update({field:detail.get(field) for field in ('at','publicAt','likes','comments','shares')})
        row['id'] = ident
        row['pending'] = row.get('views') is None
        row.setdefault('viewsAt', row.get('updated'))
    # New profile posts may not have a publication date until the detail request completes.
    rows = sorted(items.values(), key=lambda r: timestamp(r.get('at')) or float('inf'), reverse=True)[:25]
    def oldest(fields):
        return min((r.get(fields[0]) or r.get(fields[1]) for r in rows), key=timestamp, default=None)
    return dict(name=handle, updated=checked, followers=profile.get('followers'), hearts=profile.get('hearts'),
                recent=rows, historyAt=history.get('updated'), statsUpdated=oldest(('publicAt','updated')),
                viewsAt=oldest(('viewsAt','updated')), totals=totals(rows, ('views','likes','comments','shares')))
