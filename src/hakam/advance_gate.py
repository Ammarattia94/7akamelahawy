"""Reconcile a previously booked quiz by its original immutable ID before any new upload."""
from datetime import datetime
from pathlib import Path
import json
from .config import ROOT
def lookup(m,root=ROOT):
    path=root/'state/advance.json'
    if not path.is_file():return None
    entries=json.loads(path.read_text(encoding='utf8'))
    item=entries.get(m['id'])
    if not item:
        for key,v in entries.items():
            if v.get('batch')!='dec-2026':continue
            if (m.get('career_slot') and m['career_slot']==v.get('at')) or (m.get('video_hash') and v.get('sha256')==m.get('video_hash')):
                raise ValueError("Advance booking conflict. No duplicate upload.")
        return None
    if item.get('batch')!='dec-2026':return None
    if item['sha256']!=m.get('video_hash') or not item.get('video') or not item.get('verified'):
        raise ValueError('Pending or changed advance booking. No duplicate upload.')
    if m.get('career_slot') and m['career_slot']!=item['at']:
        raise ValueError('Career slot differs from scheduled upload.')
    if m.get('day') and datetime.fromisoformat(item['at']).date().isoformat()!=m['day']:
        raise ValueError('Changed cafe date.')
    return item
def receipt(item):
    return dict(youtube=item['video'],youtube_uploaded=item['uploaded'],yt_cover=item.get('cover',False))
