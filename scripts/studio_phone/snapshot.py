from base64 import b64encode, b64decode
import json, re, secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from channel_metrics import YOUTUBE, INSTAGRAM, TIKTOK, now, radar_summary
from daily_activity import history, daily_rows

NAMES = {}
ROSTER = {'yt':YOUTUBE, 'ig':INSTAGRAM, 'tt':TIKTOK}
AAD = b'ammar-studio/v1'

def seal(data, key):
    iv = secrets.token_bytes(12)
    raw = json.dumps(data, ensure_ascii=False, separators=(',',':')).encode()
    cipher = AESGCM(key).encrypt(iv, raw, AAD)
    return json.dumps(dict(version=1, iv=b64encode(iv).decode(), data=b64encode(cipher).decode()))


def unseal(blob, key):
    data = json.loads(blob)
    if data['version'] != 1:
        raise ValueError('Unexpected data format')
    return json.loads(AESGCM(key).decrypt(b64decode(data['iv']), b64decode(data['data']), AAD))


def mobile_snapshot(data, previous=None):
    summary = radar_summary(data)
    result = {'updated':now()}
    for platform, accounts in ROSTER.items():
        result[platform] = []
        for name, expected in accounts.items():
            account = data.get(name, {}).get(platform, {})
            identity = account.get('id') if platform=='yt' else (account.get('name') or '').lower()
            if identity and identity!=expected:
                raise ValueError('Unexpected account')
            profile = dict(key=name, name=NAMES[name], **summary[platform][name])
            backup = next((p for p in (previous or {}).get(platform,[]) if p['key']==name),None)
            if platform=='yt' and backup and backup.get('id') != expected:
                backup = None
            if platform!='yt':
                profile['handle'] = expected
            if not identity or not profile.get('updated'):
                if backup:
                    profile = dict(backup,saved=True)
                elif identity is None or identity=='':
                    profile = dict(key=name,name=NAMES[name],saved=True,updated=None)
            if platform=='yt':
                profile.setdefault('id',expected)
                # A project key can identify different brands on YouTube and Instagram.
                if name=='mmi' and identity==expected and account.get('name'):
                    profile['name']=account['name']
                elif name=='mmi' and not backup:
                    profile['name']='Little Mics, Big History'
                activity = history(expected, account, (backup or {}).get('activity'), account.get('activity'))
                profile.update(activity=activity, daily=daily_rows(activity))
            else:
                profile.setdefault('handle',expected)
            if identity and account.get('updated') and platform in ('yt','tt'):
                profile['recent'] = []
                if platform=='yt':
                    profile.update(id=expected, complete=account.get('complete',False))
                if platform=='tt':
                    profile['historyAt']=account.get('historyAt')
                for row in account.get('recent', []):
                    ident = row.get('id') or ''
                    if not re.fullmatch(r'[\w-]{11}' if platform=='yt' else r'\d+',ident):
                        continue
                    post = dict(id=ident,title=str(row.get('title') or '')[:155],
                                at=row.get('published') or row.get('at'), views=row.get('views'))
                    if platform=='tt':
                        post.update({k:row.get(k) for k in ('likes','comments','shares')})
                        post['publicAt']=row.get('publicAt')
                        post['updated']=row.get('publicAt') or row.get('updated')
                    profile['recent'].append(post)
            result[platform].append(profile)
    return result
