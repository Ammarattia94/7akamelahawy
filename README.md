# حكم القهاوي bot

Posts one «من اللاعب؟» reel to Instagram every day, fully automatically and for free.

Every day it:
1. picks a player from `players.yaml`, rotating سهل / متوسط / صعب, never repeating one;
2. pulls his whole career from **Transfermarkt**: clubs, join years, loans, crests, photo, position, flag and market value;
3. has Claude (on your subscription) write his Arabic name and an Egyptian-dialect caption that never gives the answer away;
4. renders an ~18 s 1080×1920 reel in the حكم القهاوي look: clubs pop in, a 10 s counter with tiers, a hint halfway, then the reveal;
5. posts it as a Reel through the official Instagram API and sends it to your Telegram.

It runs on GitHub Actions, with the video served from GitHub Pages, the same setup as AKHBAR.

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
- **Photo rule (as in AKHBAR):** the photo is the player's own Transfermarkt portrait. It is shown sharp at the reveal only if it was uploaded after he joined his current club. Otherwise the reveal shows the club crest.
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
