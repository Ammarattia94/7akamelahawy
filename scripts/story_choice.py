"""One authenticated private chat. Never print Telegram data."""
import os,json,time,base64,secrets
from pathlib import Path
import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def decide(q,chat,ticket,mid):
    msg=q.get('message',{})
    if (str(q.get('from',{}).get('id'))!=chat or str(msg.get('chat',{}).get('id'))!=chat
        or msg.get('chat',{}).get('type')!='private' or msg.get('message_id')!=mid):
        return None
    data=q.get('data','')
    if data not in [ticket+':'+v for v in ('pick0','pick1','pick2','yes0','yes1','yes2','back','hold','continue','pause')]:
        return None
    if not any(b.get('callback_data')==data for row in msg.get('reply_markup',{}).get('inline_keyboard',[]) for b in row):
        return None
    return data.split(':')[-1]

def main():
    env=os.environ
    chat=env['CHAT'].strip()
    ticket=env['TICKET']
    aes=AESGCM(bytes.fromhex(env['KEY'].strip()))
    buf=base64.urlsafe_b64decode(env['PACKET'])
    job=json.loads(aes.decrypt(buf[:12],buf[12:],ticket.encode()))
    def call(method,**params):
        try:
            r=requests.post('https://api.telegram.org/bot'+env['TOKEN']+'/'+method,json=params,timeout=40)
            if r.ok:return r.json()['result']
        except (requests.RequestException,ValueError,KeyError):pass
        raise RuntimeError('Telegram failed '+method)
    if call('getChat',chat_id=chat)['type']!='private':raise RuntimeError('Private chat required')
    if job.get('close_vote'):
        call('editMessageText',chat_id=chat,message_id=job['mid'],text=job['close_vote'],reply_markup={'inline_keyboard':[]})
        return
    if job.get('notice'):return
    if job.get('event')=='verified_schedule':
        call('sendMessage',chat_id=chat,text=job['confirmation'])
        return
    if call('getWebhookInfo')['url']:raise RuntimeError('Existing webhook, polling disabled')
    if job.get('probe'):return
    usage=job.get('event')=='usage_limit'
    titles=[] if usage else job['titles']
    def button(label,value):return [dict(text=label,callback_data=ticket+':'+value)]
    if not usage and len(titles) not in (2,3):raise ValueError('Invalid story menu')
    menu=([button('Continue until reset','continue'),button('Pause until reset','pause')] if usage else
          [button(str(i+1)+' · '+t,'pick'+str(i)) for i,t in enumerate(titles)]+[button('Hold all','hold')])
    def show(text,rows,mid=None):
        p=dict(chat_id=chat,text=text,reply_markup={'inline_keyboard':rows})
        if mid is not None:p['message_id']=mid
        return call('editMessageText' if mid else 'sendMessage',**p)['message_id']
    mid=job.get('mid') or show(job['text'],menu)
    if job.get('refresh') and job.get('mid') and job.get('selected') is None:
        show(job['text'],menu,mid)
    last=job.get('last',-1)
    selected=job.get('selected')
    def save(v):
        nonce=secrets.token_bytes(12)
        Path('choice.bin').write_bytes(nonce+aes.encrypt(nonce,json.dumps(dict(action=v,mid=mid,last=last,selected=selected)).encode(),('reply:'+ticket).encode()))
    save('waiting')
    seen=set()
    end=time.monotonic()+720
    while time.monotonic()<end:
        updates=call('getUpdates',timeout=19,limit=100)
        for update in updates:
            q=update.get('callback_query',{})
            action=decide(q,chat,ticket,mid)
            if not action or q['id'] in seen:continue
            if usage != (action in ('continue','pause')):continue
            if action.startswith(('pick','yes')) and int(action[-1])>=len(titles):continue
            if update['update_id']<=last:continue
            last=update['update_id']
            if action.startswith('yes') and selected!=int(action[-1]):continue
            seen.add(q['id'])
            try:call('answerCallbackQuery',callback_query_id=q['id'])
            except RuntimeError:pass
            if usage:
                if time.time()>=job['reset']:return
                save(action)
                try:show(job['text']+'\n\nDecision recorded • '+action+' until reset.',[],mid)
                except RuntimeError:pass
                return
            if action.startswith('pick'):
                i=int(action[-1])
                selected=i
                show(job['text']+'\n\nSelected • '+titles[i]+'\nApprove this story for production only?', [button('Approve '+str(i+1),'yes'+str(i)),button('Back','back')],mid)
            elif action=='back':
                selected=None
                show(job['text'],menu,mid)
            else:
                save(action)
                text='All options held.' if action=='hold' else 'Selected • '+titles[int(action[-1])]
                try: show(text,[],mid)
                except RuntimeError: pass
                return
            save('waiting')
        if updates:time.sleep(3)
if __name__=='__main__':main()
