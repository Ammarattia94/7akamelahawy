"""Maintain seven upcoming Cairo releases. A failed date does not discard the rest."""
import sys, subprocess, json
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from daily_production import ROOT, git

def window(today):
    return [(today+timedelta(days=i)).isoformat() for i in range(1,8)]

def main():
    import msvcrt
    base=ROOT/'out/daily'
    base.mkdir(exist_ok=True,parents=True)
    with (base/'inventory.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        dates=window(datetime.now(ZoneInfo("Africa/Cairo")).date())
        status={}
        for day in dates:
            folder=base/day
            folder.mkdir(exist_ok=True)
            status[day]='working'
            (base/'inventory.json').write_text(json.dumps(status,indent=2))
            try:
                with (folder/'production.log').open('ab') as log:
                    subprocess.run([sys.executable,'-u','scripts/daily_production.py','daily','--day',day,'--deploy'],
                        cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
                git('cat-file','-e','origin/main:cafe/'+day+'/release.json')
                status[day]='queued'
            except subprocess.CalledProcessError:
                status[day]='retry'
            (base/'inventory.json').write_text(json.dumps(status,indent=2))
            print(day,status[day],flush=True)
        return int('retry' in status.values())

if __name__=='__main__':sys.exit(main())
