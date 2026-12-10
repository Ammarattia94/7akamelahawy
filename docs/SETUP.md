# Setup guide

You do these steps once. After that the bot posts one reel a day, at the first check after 19:00 Cairo time.
Total cost: **$0** (free GitHub hosting, the free Instagram API, and your Claude subscription for the text).

The steps are the same as AKHBAR's, except this uses the **حكم القهاوي** Instagram account, not Pitch Pulse.

## 1. Instagram: professional account + token
1. In the حكم القهاوي account: **Settings → Account type and tools → Switch to professional account** (Creator or Business).
2. Go to <https://developers.facebook.com/apps>. You can add the account to the AKHBAR app or create a new app.
   Open **Instagram → API setup with Instagram login → Add account**, log in as حكم القهاوي, then **Generate token** (it starts with `IGAA…`).
   Permissions: `instagram_business_basic` and `instagram_business_content_publish`. Reels use the same permission as photos.
3. Get the user ID: `https://graph.instagram.com/me?fields=user_id,username&access_token=YOUR_TOKEN`, then copy **`user_id`**.

## 2. Claude token
Run `claude setup-token` in a terminal and copy the token. You can reuse the one from AKHBAR.

## 3. Telegram (optional, recommended)
Use the same bot and chat as AKHBAR. Each reel arrives in Telegram right after it's posted, so you can check it.

## 4. GitHub
1. Create a **public** repo (for example `hakam-bot`) and push this folder:
   ```
   git init -b main
   git add .
   git commit -m "hakam bot"
   git remote add origin https://github.com/YOUR_NAME/hakam-bot.git
   git push -u origin main
   ```
2. **Settings → Secrets and variables → Actions**, then add `IG_USER_ID`, `IG_ACCESS_TOKEN`, `CLAUDE_CODE_OAUTH_TOKEN`,
   `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, and optionally `GH_PAT` (renews the Instagram token every week, as in AKHBAR).
3. **Settings → Pages → Source: GitHub Actions.**

## 5. Test, then go live
1. **Actions → Post reel → Run workflow** with **dry run** ticked. Download the `reel` artifact and watch the video.
2. **Actions → Instagram token check → Run workflow**.
3. Run **Post reel** with **dry run** unticked, and check the reel on Instagram.

## If Transfermarkt refuses GitHub's servers
Transfermarkt answers normal requests, but sometimes blocks cloud servers. The bot never tries to get around a block. If the build log says `Transfermarkt refused the request`, prepare episodes on your own PC instead:
```
set PYTHONPATH=src
python -m hakam prepare --count 14
git add queue state assets && git commit -m "queue: 2 weeks" && git push
```
The daily run always uses `queue/` first. It renders and posts from there without calling Transfermarkt, and deletes each episode once it's posted.

## Changing things
- Posting time, how many per day, difficulty order: `config.yaml → schedule`. Also keep the cron window in `.github/workflows/post.yml` (15:00–20:59 UTC) around that time.
- Difficulty thresholds and which nations count as home or Arab: `config.yaml → difficulty`.
- Hashtags: `config.yaml → hashtags`.
- Players: `players.yaml`, or `python -m hakam pool-add "Name" "Name"`. You can add `difficulty: hard` to any player to override the rule.
- Wrong Arabic spelling: fix it in `state/names_ar.json` (keyed by Transfermarkt id), and it will be used from then on.
