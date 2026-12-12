"""Private goal review relay. Runs in Actions. Never publishes a release or a social post."""
import hashlib
import json
import os
import re
import secrets
import sys
import time

import httpx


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
        gh.patch(url, json={"body":json.dumps(state)}).raise_for_status()

    def recent():
        for page in range(1, 11):
            items = gh.get(api+f"/releases?per_page=100&page={page}").raise_for_status().json()
            for rel in items:
                if rel["draft"] and re.fullmatch(r"hq-private-[a-f0-9]{20}", rel["tag_name"]):
                    yield rel
            if len(items) < 100:
                break

    active = []
    for rel in recent():
        s = json.loads(rel["body"])
        if s.get("status") not in ("queued","pending"):
            continue
        if s["status"] == "queued":
            assets = {a["name"]:a for a in rel["assets"]}
            if "reel.mp4" not in assets:
                continue
            data = gh.get(assets["reel.mp4"]["url"], headers={"Accept":"application/octet-stream"},
                          follow_redirects=True).raise_for_status().content
            if hashlib.sha256(data).hexdigest() != s["sha"]:
                raise ValueError("Video hash mismatch")
            s["nonce"] = secrets.token_hex(12)
            keys = [[{"text":"✅ موافق", "callback_data":"hq:"+s["nonce"]+":approved"},
                     {"text":"❌ ارفض", "callback_data":"hq:"+s["nonce"]+":rejected"}]]
            result = tg("sendVideo", data={"chat_id":chat, "caption":s["caption"]+
                "\n\n🔒 للمراجعة فقط • الموافقة بتحفظ الفيديو عندك من غير نشر.",
                "reply_markup":json.dumps({"inline_keyboard":keys}),"supports_streaming":"true"},
                files={"video":("reel.mp4",data,"video/mp4")})
            s.update(status="pending", message=result["message_id"])
            save(rel,s)
        active.append((rel,s))
    if not active:
        return
    # Do not acknowledge unrelated bot updates or change the bot's webhook/subscriptions.
    updates = tg("getUpdates",json={"timeout":0,"limit":100})
    for update in updates:
        q = update.get("callback_query",{})
        for rel,s in active:
            action = decision(q,chat,s)
            if not action:
                continue
            s.update(status=action, decided_at=int(time.time()))
            save(rel,s)
            note = "✅ وافقت على الفيديو. جاهز للنشر اليدوي." if action=="approved" else "❌ اترفض الفيديو."
            tg("editMessageCaption",json={"chat_id":chat,"message_id":s["message"],
                "caption":s["caption"]+"\n\n"+note,"reply_markup":{"inline_keyboard":[]}})
            break


if __name__ == "__main__":
    try:
        main()
        print("Private review sync finished.")
    except Exception as e:
        print("Review sync failed safely:",type(e).__name__,str(getattr(e,"response","")).split(">")[0][:32]
              if isinstance(e,httpx.HTTPStatusError) else "")
        sys.exit(1)
