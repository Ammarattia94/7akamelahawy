from datetime import datetime,timezone
YOUTUBE,INSTAGRAM,TIKTOK={},{},{}

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def timestamp(value):
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError, OverflowError):
        return 0


def count(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    return None


def totals(rows, fields):
    """Never treat a hidden or missing statistic as a zero."""
    result = {}
    for field in fields:
        values = [count(row.get(field)) for row in rows]
        result[field] = sum(values) if values and None not in values else None
    return result


def youtube_metrics(profile):
    rows = profile.get('recent', [])
    profile['totals'] = totals(rows, ('views', 'likes', 'comments'))
    profile['complete'] = profile.get('complete', True) and len(rows) == profile.get('videos')
    if profile['complete'] and not rows:
        profile['totals'] = dict(views=0, likes=0, comments=0)
    return profile


def instagram_metrics(profile, items):
    rows = items[:25]
    profile['sample'] = len(rows)
    for field in ('likes', 'comments'):
        values = [count(r.get(field)) for r in rows]
        known = [v for v in values if v is not None]
        profile[field + 'N'] = len(known)
        profile[field] = sum(known) if known or profile.get('posts') == 0 else None
    return profile


def radar_summary(data):
    """Return the same counters and sample sizes as the full analytics view."""
    result = {'yt': {}, 'ig': {}, 'tt': {}}
    for platform, accounts in (('yt', YOUTUBE), ('ig', INSTAGRAM), ('tt', TIKTOK)):
        for key in accounts:
            profile = data.get(key, {}).get(platform, {})
            if platform == 'yt':
                values = dict(subscribers=profile.get('subscribers'), posts=profile.get('videos'),
                              **profile.get('totals', {}))
                sample = len(profile.get('recent', []))
            elif platform == 'ig':
                values = {k: profile.get(k) for k in ('followers', 'posts', 'likes', 'comments')}
                sample = profile.get('sample')
            else:
                values = dict(followers=profile.get('followers'), hearts=profile.get('hearts'),
                              **profile.get('totals', {}))
                sample = len(profile.get('recent', []))
            result[platform][key] = dict(**values, sample=sample,
                channelViews=profile.get('views') if platform == 'yt' else None,
                updated=profile.get('updated'), saved=key+'-'+platform in data.get('gaps', []),
                statsUpdated=profile.get('statsUpdated'), likesN=profile.get('likesN'),
                commentsN=profile.get('commentsN'))
    return result
