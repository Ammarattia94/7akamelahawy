"""Reconcile a previously booked quiz by its original immutable ID before any new upload."""
from datetime import datetime
from pathlib import Path
import json
from .config import ROOT
BATCHES = ('dec-2026', 'jan-2027')
POSTPONED={
 'cafe-day-2026-12-19-Short-3':(19,11,'46bb5f24e9013ed7f22cfbd76d848c792dd70a50e22878efc162093e6a7a3dfa'),
 'cafe-day-2026-12-19-Short-4':(22,21,'b5d297c6d52f513a5529febd5b717ca03043c9d4639b4be256197b0e4f548c68')}
def lookup(m,root=ROOT):
    path=root/'state/advance.json'
    if not path.is_file():return None
    entries=json.loads(path.read_text(encoding='utf8'))
    item=entries.get(m.get('id'))
    if not item:
        for key,v in entries.items():
            if v.get('batch') not in BATCHES:continue
            if (m.get('career_slot') and m['career_slot']==v.get('at')) or (m.get('video_hash') and v.get('sha256')==m.get('video_hash')):
                raise ValueError("Advance booking conflict. No duplicate upload.")
        return None
    if item.get('batch') not in BATCHES:return None
    if item.get('batch')=='jan-2027' and not item.get('at','').startswith('2027-01-'):
        raise ValueError('Unexpected January release date.')
    if item['sha256']!=m.get('video_hash') or not item.get('video') or not item.get('verified'):
        raise ValueError('Pending or changed advance booking. No duplicate upload.')
    if m.get('career_slot') and m['career_slot']!=item['at']:
        raise ValueError('Career slot differs from scheduled upload.')
    if m['id'] in POSTPONED:
        _,hour,signature=POSTPONED[m['id']]
        if signature!=item['sha256'] or item['at']!=f'2026-12-20T{hour}:00:00+02:00':
            raise ValueError('Unexpected deferred release')
    elif m.get('day') and datetime.fromisoformat(item['at']).date().isoformat()!=m['day']:
        raise ValueError('Changed cafe date.')
    return item
def receipt(item):
    return dict(youtube=item['video'],youtube_uploaded=item['uploaded'],yt_cover=item.get('cover',False))
