"""Recover only a specific confirmed Instagram Short. Never retry ambiguous delivery."""
from buffer_tiktok import connection, graphql, deliver, read
from pathlib import Path
from hashlib import sha256
from datetime import date
import os,json,time


def main():
    day=date.fromisoformat(os.environ["DAY"]).isoformat()
    part=os.environ["PART"]
    if part not in {"Short-1","Short-2","Short-3","Short-4"}:
        raise ValueError("Unknown release")
    folder=Path("cafe")/day
    release=json.loads(read(folder/"release.json"))
    item=release["items"][part]
    key="cafe-"+release["episode"]+"-"+part
    rows=json.loads(read("state/posted.json"))["posts"]
    if not any(r["id"]==key and r.get("video_hash")==item["mp4"] and r.get("media_id") and not r.get("unconfirmed") for r in rows):
        raise ValueError("Unconfirmed source")
    video=(folder/(part+".mp4")).read_bytes()
    if sha256(video).hexdigest()!=item["mp4"]:
        raise ValueError("Changed asset")
    org,ch=connection()
    caption=item.get("tiktok_caption") or item["caption"]
    prompt=item["title"].split(" | ")[-1]
    def matches():
        query="""{posts(first:50,input:{organizationId:%s filter:{channelIds:[%s]}}){
        edges{node{id status text}}}}""" % (json.dumps(org),json.dumps(ch))
        posts=[e["node"] for e in graphql(query)["posts"]["edges"]]
        return [p for p in posts if p["text"]==caption or prompt in p["text"]]
    found=matches()
    if found:
        print("Existing delivery. No upload.",[(r["id"],r["status"]) for r in found])
        return
    print("No matching TikTok post found")
    if os.environ.get("SEND")!="true":
        return
    result=deliver(video,caption,item["video_cover_timestamp_ms"])
    for delay in [8,15,30,45]:
        time.sleep(delay)
        for row in matches():
            if row["id"]==result["id"]:
                print("Buffer status",row["status"],flush=True)
                if row["status"]=="sent":
                    return
                if row["status"] in ("error","failed"):
                    raise RuntimeError("Buffer reported a failed post")
    raise RuntimeError("Delivery unconfirmed. Check before retrying.")


if __name__=="__main__":
    main()
