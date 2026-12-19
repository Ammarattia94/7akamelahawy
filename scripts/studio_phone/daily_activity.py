"""YouTube reporting days and a bounded history of verified public counters."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from channel_metrics import count, timestamp

PACIFIC = ZoneInfo('America/Los_Angeles')
FIELDS = ('subs', 'likes', 'comments')


def reporting_day(value):
    return datetime.fromtimestamp(timestamp(value), PACIFIC).date()


def history(channel_id, profile, *sources, today=None):
    """Keep eight dates and the preceding baseline. Never re-date a saved reading."""
    today = today or datetime.now(PACIFIC).date()
    dates = {str(today - timedelta(days=i)) for i in range(9)}
    result = {'id': channel_id, 'closes': {}, 'reports': {}}
    closes, reports = result['closes'], result['reports']

    def observe(row):
        at = row.get('at')
        if not timestamp(at):
            return
        day = str(reporting_day(at))
        if day not in dates or timestamp(at) <= timestamp(closes.get(day, {}).get('at')):
            return
        closes[day] = dict(at=at, **{field: count(row.get(field)) for field in FIELDS})

    for source in sources:
        if not source or source.get('id') != channel_id:
            continue
        for row in source.get('closes', {}).values():
            observe(row)
        for day, row in source.get('reports', {}).items():
            if day in dates and day < str(today):
                values = {field: count(row.get(field)) for field in FIELDS}
                if None not in values.values():
                    reports[day] = values

    if profile.get('id') == channel_id:
        totals = profile.get('totals', {}) if profile.get('complete') is True else {}
        observe(dict(at=profile.get('updated'), subs=profile.get('subscribers'),
                     likes=totals.get('likes'), comments=totals.get('comments')))
    return result


def daily_rows(activity, today=None):
    """Studio additions take priority over differences between adjacent daily totals."""
    today = today or datetime.now(PACIFIC).date()
    closes = activity['closes']
    rows = []
    for i in range(8):
        date = today - timedelta(days=i)
        day = str(date)
        report = activity['reports'].get(day)
        if report:
            rows.append(dict(day=day, source='studio', **report))
            continue
        end = closes.get(day, {})
        start = closes.get(str(date - timedelta(days=1)), {})
        change = {field: end[field] - start[field]
                  if end.get(field) is not None and start.get(field) is not None else None
                  for field in FIELDS}
        rows.append(dict(day=day, source='net', **change))
    return rows
