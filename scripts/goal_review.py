"""Private Telegram review. Publish only on a verified, per-video two-platform approval."""
import hmac
import tempfile
from pathlib import Path
import hashlib
import json
import os
import re
import secrets
import sys
import time

import httpx


def signature(rel,s,purpose="pending"):
    fields=[purpose,rel["id"],s["nonce"],s["message"],s["sha"],s["caption"],"instagram+youtube-v1"]
    if "cover_sha" in s:
        fields.append(s["cover_sha"])
    payload=json.dumps(fields)
    return hmac.new(os.environ["BOT"].encode(),payload.encode(),"sha256").hexdigest()


def decision(query, chat, pending):
    msg = query.get("message", {})
    dest = msg.get("chat", {})
    if dest.get("type") != "private" or str(dest.get("id")) != chat or str(query.get("from", {}).get("id")) != chat:
        return None
    if msg.get("message_id") != pending.get("message") or pending.get("status") != "pending":
        return None
    for action in ("approved", "rejected"):
        if query.get("data") == f"hq:{pending['nonce']}:{action}":
            return action


def main():
    chat = os.environ["CHAT"].strip()
    if not chat.isdecimal():
        raise ValueError("Private Telegram user required")
    bot = "https://api.telegram.org/bot" + os.environ["BOT"] + "/"
    api = "https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"]
    gh = httpx.Client(headers={"Authorization": "Bearer "+os.environ["GH_TOKEN"]}, timeout=90)
    def tg(method, **kwargs):
        result = httpx.post(bot+method, timeout=90, **kwargs).json()
        if not result.get("ok"):
            raise RuntimeError("Telegram method failed: "+method)
        return result["result"]

    def save(release, state):
        url = api+"/releases/"+str(release["id"])
        if not gh.get(url).raise_for_status().json()["draft"]:
            raise ValueError("Release must remain private")
        gh.patch(url, json={"body":json.dumps(state),"tag_name":"hq-private-"+state["sha"][:20],"draft":True}).raise_for_status()

    def recent():
        for page in range(1, 11):
            items = gh.get(api+f"/releases?per_page=100&page={page}").raise_for_status().json()
            for rel in items:
                if rel["draft"] and ((rel.get("name") or "").startswith("Private review ") or re.fullmatch(r"hq-private-[a-f0-9]{20}", rel["tag_name"])):
                    yield rel
            if len(items) < 100:
                break

    def fetch(rel,s,filename="reel.mp4",digest="sha"):
        asset=next(a for a in rel["assets"] if a["name"]==filename)
        r=gh.get(api+"/releases/assets/"+str(asset["id"]),headers={"Accept":"application/octet-stream"})
        url=r.headers.get("location","")
        if url and (httpx.URL(url).scheme!="https" or not httpx.URL(url).host.endswith(".githubusercontent.com")):
            raise RuntimeError("Unexpected asset host")
        raw=httpx.get(url,timeout=100).raise_for_status().content if url else r.raise_for_status().content
        if hashlib.sha256(raw).hexdigest()!=s[digest]:
            raise ValueError("Review asset mismatch")
        return raw,url

    def publish(rel,s):
        from hakam.publish.instagram import Instagram
        from hakam.publish.youtube import YouTube
        if s["status"]!="authorized" or not hmac.compare_digest(s.get("authorization",""),signature(rel,s,"approved")):
            raise ValueError("Missing approval")
        raw,url=fetch(rel,s)
        cover_url=""
        if "cover_sha" in s and not s.get("instagram"):
            _,cover_url=fetch(rel,s,"cover.jpg","cover_sha")
            if not cover_url:
                raise ValueError("No signed Instagram cover URL")
        for dest in ("instagram","youtube"):
            if s.get(dest):
                continue
            if dest == "youtube":
                from hakam.publish.priority import weekly_pending
                if weekly_pending():
                    # Keep authorization for the next review run. Instagram is already recorded.
                    return
            s[dest]="attempting"
            save(rel,s)
            try:
                if dest=="instagram":
                    ig=Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ["IG_API_VERSION"])
                    if not url:
                        raise ValueError("Missing temporary download link")
                    post=ig.post_reel(url,s["caption"],cover_url=cover_url)
                    s[dest]=ig.permalink(post) or str(post)
                else:
                    yt=YouTube(os.environ["YT_CLIENT_ID"],os.environ["YT_CLIENT_SECRET"],os.environ["YT_REFRESH_TOKEN"])
                    with tempfile.TemporaryDirectory() as d:
                        f=Path(d)/"reel.mp4"
                        f.write_bytes(raw)
                        vid=yt.upload_short(f,"مين سجّل الجون؟ ⚽ حكم القهاوي #shorts",s["caption"],["football","shorts","حكم القهاوي"])
                        s[dest]=yt.link(vid)
            except Exception:
                s[dest]="check required"
            save(rel,s)
        s["status"]="published" if all(s[key] not in ("attempting","check required") for key in ("instagram","youtube")) else "needs_check"
        save(rel,s)
        tg("sendMessage",json={"chat_id":chat,"text":"حكم القهاوي ⚽\nInstagram "+s["instagram"]+"\nYouTube "+s["youtube"]})

    active = []
    jobs = []
    sent_preview = False
    for rel in recent():
        s = json.loads(rel["body"])
        if (rel.get("name")=="Private review revision-003" and s.get("status")=="pending") or s.get("status") == "retire" or (s.get("status") in ("pending","approved","rejected") and not s.get("proof")):
            if s.get("message"):
                tg("editMessageCaption",json={"chat_id":chat,"message_id":s["message"],
                   "caption":"نسخة قديمة • استبدلناها بنسخة جديدة","reply_markup":{"inline_keyboard":[]}})
            s["status"]="retired"
            save(rel,s)
            continue
        if s.get("status")=="authorized":
            jobs.append((rel,s))
        if s.get("status") not in ("queued","pending"):
            continue
        if s["status"] == "queued":
            assets = {a["name"]:a for a in rel["assets"]}
            if "reel.mp4" not in assets or ("cover_sha" in s and "cover.jpg" not in assets):
                continue
            if "cover_sha" in s:
                fetch(rel,s,"cover.jpg","cover_sha")
            data,_=fetch(rel,s)
            s["nonce"] = secrets.token_hex(12)
            keys = [[{"text":"✅ وافق وانشر", "callback_data":"hq:"+s["nonce"]+":approved"},
                     {"text":"❌ ارفض", "callback_data":"hq:"+s["nonce"]+":rejected"}]]
            result = tg("sendVideo", data={"chat_id":chat, "caption":s["caption"]+
                "\n\n🔒 الموافقة تعني تأكيد حقوق الاستخدام والنشر على إنستجرام ويوتيوب شورتس.",
                "reply_markup":json.dumps({"inline_keyboard":keys}),"supports_streaming":"true"},
                files={"video":("reel.mp4",data,"video/mp4")})
            sent_preview = True
            s.update(status="pending", message=result["message_id"])
            s["proof"]=signature(rel,s)
            save(rel,s)
        active.append((rel,s))
    for rel,s in jobs:
        publish(rel,s)
    if not active:
        return
    # A new preview starts a bounded listener inside the existing serialized run.
    # Don't consume unrelated updates on the shared bot or modify its subscriptions.
    window = min(1200, int(os.getenv("REVIEW_WINDOW_SECONDS", "0"))) if sent_preview else 0
    deadline = time.monotonic() + window
    while True:
        updates = tg("getUpdates",json={"timeout":0,"limit":100})
        for update in updates:
            q = update.get("callback_query",{})
            for rel,s in active:
                action = decision(q,chat,s)
                if not action or not hmac.compare_digest(s.get("proof",""),signature(rel,s)):
                    continue
                if q.get("id"):
                    try:
                        tg("answerCallbackQuery",json={"callback_query_id":q["id"],
                           "text":"جاري النشر…" if action=="approved" else "تم الرفض"})
                    except (RuntimeError, httpx.HTTPError):
                        # Telegram expires old button notifications. The signed decision still applies.
                        pass
                s.update(status="authorized" if action=="approved" else "rejected", decided_at=int(time.time()))
                if action=="approved":
                    s["authorization"]=signature(rel,s,"approved")
                save(rel,s)
                note = "✅ وافقت على النشر على إنستجرام ويوتيوب." if action=="approved" else "❌ اترفض الفيديو."
                tg("editMessageCaption",json={"chat_id":chat,"message_id":s["message"],
                    "caption":s["caption"]+"\n\n"+note,"reply_markup":{"inline_keyboard":[]}})
                if action=="approved":
                    publish(rel,s)
                break
        if any(s["status"]!="pending" for _,s in active) or time.monotonic()>=deadline:
            return
        time.sleep(4)


if __name__ == "__main__":
    try:
        main()
        print("Private review sync finished.")
    except Exception as e:
        print("Review sync failed safely:",type(e).__name__,str(getattr(e,"response","")).split(">")[0][:32]
              if isinstance(e,httpx.HTTPStatusError) else "")
        sys.exit(1)
