# حكم القهاوي bot

Posts a «من اللاعب؟» reel to Instagram five times a day (10:00, 13:00, 16:00, 19:00 and 22:00 Cairo time), to Instagram and YouTube Shorts, fully automatically and for free.

**Two halves**, because Transfermarkt answers home connections but blocks GitHub's servers:
- **This PC** (Windows scheduled task `hakam-bot queue`, every 6 hours and at logon) fetches players from Transfermarkt, writes the text, and pushes ready episodes to `queue/`. It keeps 15 ready, about 5 days of reels.
- **GitHub Actions** renders the next queued episode and posts it at each slot. A watcher workflow (`watch.yml`) stays awake and starts the post run on time, because GitHub's own schedule often runs hours late. A slot missed by more than 3 hours is skipped. If the queue runs out, you get one Telegram message every 12 hours instead of failures.

For each reel:
1. a player is picked from `players.yaml`, rotating سهل / متوسط / صعب and never repeating one. When fewer than 30 are left, the pool refills itself from Transfermarkt squads (Egyptian, Saudi and the big European leagues);
2. pulls his whole career from **Transfermarkt**: clubs, join years, loans, crests, photo, position, flag and market value;
3. has Claude (on your subscription) write his Arabic name and an Egyptian-dialect caption that never gives the answer away;
4. renders a 22–28 s 1080×1920 reel in the حكم القهاوي look: logo, «جاهز؟», clubs drop in one every 0.5 s, a 15 s counter with tiers, a hint halfway, then the reveal. Sound is café sounds made in code (dominoes, cards, tea glasses, a referee whistle), no music;
5. posts it as a Reel through the official Instagram API and sends it to your Telegram.

Rendering and posting run on GitHub Actions, with the video served from GitHub Pages, as in AKHBAR. Repo: Ammarattia94/7akamelahawy.

```
src/hakam/
  tm.py          Transfermarkt client (honest user agent, spaced and cached requests)
  career.py      transfer history -> club path (youth dropped, B/U23 -> parent, loans tagged)
  episode.py     one episode: data + quality gates + photo rule -> episode.json
  writer.py      Arabic names + caption via `claude -p` (cached in state/names_ar.json)
  render/        card.py (auto layout for 1-12 clubs), video.py (timeline, sound, ffmpeg)
  publish/       Instagram Reels (Graph API)
config.yaml      schedule, difficulty rules, hashtags
players.yaml     the player pool (add more: python -m hakam pool-add "Name")
state/           what was posted, skipped players, Arabic name cache (committed by the bot)
```

## Rules the bot keeps
- **Everything on screen comes from Transfermarkt.** Claude only writes the Arabic spelling and the caption.
- **Photo rule (as in AKHBAR):** the photo is the player's own Transfermarkt portrait. The reveal always shows it. A player with no photo is skipped and the next one is used straight away. `photo.allow_older_photo: false` in `config.yaml` also skips players whose photo is older than their current club.
- **Quality gates:** no retired or club-less players, 2 to 12 clubs, and the path must end at his current club. A player who fails is skipped for 30 days.
- **Difficulty for an Egyptian audience:** based on peak market value, but Egyptian players are always سهل and other Arab players one level easier.

## Useful commands
```
set PYTHONPATH=src
python -m hakam preview 503743 445939        render reels for these Transfermarkt ids into out/preview/
python -m hakam preview 503743 --cover-only  just the cover image
python -m hakam pool-add "Omar Marmoush"     add players to the pool
python -m hakam build                        what the daily run does (without posting)
python -m hakam prepare --count 7            prepare a week ahead into queue/ (see SETUP: if Transfermarkt blocks the cloud)
python -m pytest
```
Set `HAKAM_NO_AI=1` to skip Claude.

Setup: [docs/SETUP.md](docs/SETUP.md).
