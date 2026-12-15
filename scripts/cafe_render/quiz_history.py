"""Reserve unique quiz prompts locally. Shorts reference the parent question once."""
import json, re, sqlite3, unicodedata, hashlib
from pathlib import Path


def norm(s):
    s=unicodedata.normalize('NFKD',s).casefold().translate(str.maketrans('ى٠١٢٣٤٥٦٧٨٩','ي0123456789'))
    return ''.join(c for c in s if c.isalnum() and c!='ـ')

def reserve(data,episode,db,choices=((0,1),(1,0),(5,0),(3,0))):
    if len(data)!=6 or [len(b)-1 for b in data]!=[4,4,4,4,4,1]:
        raise ValueError('Expected five rounds and a bonus')
    if len(set(r for r,q in choices))!=len(choices) or any(r<0 or r>=len(data) or not 0<=q<len(data[r])-1 for r,q in choices):
        raise ValueError('Select separate rounds and distinct questions')
    keys={}
    for r,block in enumerate(data):
        for q,line in enumerate(block[1:]):
            prompt,options,answer,why=line.split('|')
            if not all(map(norm,(prompt,options,answer,why))):raise ValueError('Missing content')
            items=['question:'+norm(prompt),'explanation:'+norm(why)]
            if r in (1,3,5):items.append('identity:'+norm(answer))
            if r in (0,4):items.append('options:'+','.join(sorted(map(norm,options.split('/')))))
            for key in items:
                if key in keys:raise ValueError(f'Duplicate {key} at {(r,q)} and {keys[key]}')
                keys[key]=(r,q)
    digest=hashlib.sha256(json.dumps([data,choices]).encode()).hexdigest()
    with sqlite3.connect(db) as c:
        c.execute('CREATE TABLE IF NOT EXISTS reserved (k TEXT PRIMARY KEY,episode TEXT,digest TEXT)')
        c.execute('BEGIN IMMEDIATE')
        for key in ['episode:'+episode,*keys]:
            old=c.execute('SELECT episode,digest FROM reserved WHERE k=?',(key,)).fetchone()
            if old and old!=(episode,digest):raise ValueError(f'Already reserved in {old[0]}: {key}')
            c.execute('INSERT OR IGNORE INTO reserved VALUES(?,?,?)',(key,episode,digest))
    return choices

def checked(folder):
    data=[b.splitlines() for b in (folder/'quiz.txt').read_text(encoding='utf-8-sig').strip().split('\n\n')]
    episode=(folder/'episode-id.txt').read_text().strip()
    picks=((0,1),(1,0),(5,0),(3,0))
    if (folder/'shorts.json').exists():
        picks=tuple(divmod(n-1,4) for n in json.loads((folder/'shorts.json').read_text()))
    elif episode!='hakam-pilot-01':
        import random
        rng=random.Random(episode)
        picks=tuple((r,rng.randrange(len(data[r])-1)) for r in rng.sample(range(len(data)),4))
    return data,reserve(data,episode,folder/'question-history.sqlite3',picks)
