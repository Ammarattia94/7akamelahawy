"""Reconcile the approved Egypt Short independently of the quiz queue."""
import hashlib,json,os,time
from pathlib import Path
from buffer_tiktok import connection,graphql,deliver

def main():
    org,ch=connection()
    caption="سباق هدافي مصر\nأبرز هدافي المنتخب من ١٩٢٠ لنوفمبر ٢٠٢٦ حسب الأهداف الموثقة المتاحة. بعض سجلات البدايات غير مكتملة. #حكم_القهاوي #منتخب_مصر"
    query="""{posts(first:50,input:{organizationId:%s filter:{channelIds:[%s]}}){
        edges{node{id status text externalLink}}}}"""%(json.dumps(org),json.dumps(ch))
    def matches():
        posts=[e["node"] for e in graphql(query)["posts"]["edges"]]
        return [p for p in posts if "سباق هدافي مصر" in p["text"].replace("ّ","") or "سباق هدافين مصر" in p["text"]]
    def report(p):
        print("TikTok receipt",p["id"],p["status"],p.get("externalLink"),flush=True)
        if p["status"]!="sent" or not p.get("externalLink"):
            raise RuntimeError("Release incomplete. No duplicate submission.")
    found=matches()
    if found:
        return report(found[0])
    print("No matching race in Buffer",flush=True)
    if os.getenv("SEND")!="true":
        return
    video=Path("races/2026-12-18/tiktok.mp4").read_bytes()
    if hashlib.sha256(video).hexdigest()!="e1a6edf5452071dc1567dd8d2c965e24bf430fa8cd5fc5978bd5b0f92f6a597a":
        raise ValueError("Unexpected file")
    result=deliver(video,caption,34800)
    for delay in [10,20,30,45]:
        time.sleep(delay)
        for p in matches():
            if p["id"]==result["id"] and p["status"]=="sent" and p.get("externalLink"):
                return report(p)
    raise RuntimeError("TikTok unconfirmed, do not resubmit.")

if __name__=="__main__":
    main()
