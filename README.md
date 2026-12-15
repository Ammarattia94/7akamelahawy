# حكم القهاوي
Read DESIGN.md for the daily episode and category Shorts. The rules below document existing jobs and their limits.

## Current scheduled jobs

The daily café release is selected from `cafe/YYYY-MM-DD/release.json` using Cairo time. The 13:00 full episode is YouTube only. The 15:00, 17:00, 19:00 and 22:00 challenges go to Instagram and YouTube. On 15 December 2026 only, allow one extra Short for the earlier player post. A missing date skips publication. Check the rendered media and quiz, then package the next date with a unique episode ID and SHA-256 hashes. Never retry an unconfirmed upload without checking the channel.

## Legacy player reference (inactive)
The original Instagram queue has five Cairo slots. YouTube takes up to four Shorts per day, or one on Fridays after weekly priority clears. The configured grace period is two hours and minimum separation is 90 minutes. These limits do not establish a schedule for the new format.

| slot | game | file |
|---|---|---|
| 10:00 | «من اللاعب؟» guess the player from his clubs | render/video.py |
| 13:00 | «أغلى ولا أرخص؟» whose market value is higher | render/duel.py |
| 16:00 | «مين الغريب؟» three played for one club, one didn't | render/odd.py |
| 19:00 | «خمّن النادي» a pixelated crest that sharpens + clue players | render/club.py |
| 22:00 | «صح ولا غلط؟» three quick «X played for Y?» | render/truefalse.py |

The line-up is `schedule.games` in `config.yaml`. The other games use players already revealed in «من اللاعب؟» (`library/`), plus queued players beyond the next five; a game that lacks material posts «من اللاعب؟» instead. `src/hakam/games.py` picks the material and never repeats a pair, club or statement within 45 days.

**Two halves**, because Transfermarkt answers home connections but blocks GitHub's servers:
- **This PC** (Windows scheduled task `hakam-bot queue`, every 6 hours and at logon) fetches players from Transfermarkt, writes the text, and pushes ready episodes to `queue/`. It keeps 20 ready.
- **GitHub Actions** renders the next queued episode and posts it at each slot. A watcher workflow (`watch.yml`) stays awake and starts the post run on time, because GitHub's own schedule often runs hours late. A slot missed by more than 2 hours is skipped. If the queue runs out, you get one Telegram message every 12 hours instead of failures.

The original games use Transfermarkt data and Egyptian Arabic captions. Their player filters and photo requirements apply only to that pipeline. The current category quiz follows DESIGN.md. The preparation scripts still have a Claude integration for names and captions. This is an implementation detail.
 
Rendering and posting run on GitHub Actions, with the video served from GitHub Pages, as in AKHBAR. Repo: Ammarattia94/7akamelahawy.

```
src/hakam/
  tm.py          Transfermarkt client (honest user agent, spaced and cached requests)
  career.py      transfer history -> club path (youth dropped, B/U23 -> parent, loans tagged)
  episode.py     one episode: data + quality gates + photo rule -> episode.json
  writer.py      Arabic names + caption via `claude -p` (cached in state/names_ar.json)
  games.py       the other games: line-up, material picking, captions
  render/        card.py (auto layout for 1-12 clubs), video.py (timeline, intro, encode), foley.py (sound),
                 duel.py, odd.py, club.py, truefalse.py, pieces.py (shared tiles, countdown, covers)
  publish/       Instagram Reels (Graph API)
config.yaml      schedule, difficulty rules, hashtags
players.yaml     the player pool (add more: python -m hakam pool-add "Name")
state/           what was posted, skipped players, Arabic name cache (committed by the bot)
library/         players already revealed, material for the other games (committed by the bot)
```

## Transfermarkt player game only
- **Everything on screen comes from Transfermarkt.** The writer handles Arabic spelling and the caption.
- **Existing player renderer:** the photo is the player's own Transfermarkt portrait. The reveal always shows it. A player with no photo is skipped and the next one is used straight away. `photo.allow_older_photo: false` in `config.yaml` also skips players whose photo is older than their current club.
- **Quality gates:** no retired or club-less players, 2 to 12 clubs, and the path must end at his current club. A player who fails is skipped for 30 days.
- **Difficulty for an Egyptian audience:** based on peak market value, but Egyptian players are always سهل and other Arab players one level easier.

## Useful commands
```
set PYTHONPATH=src
python -m hakam preview 503743 445939        render reels for these Transfermarkt ids into out/preview/
python -m hakam preview 503743 --cover-only  just the cover image
python -m hakam pool-add "Omar Marmoush"     add players to the pool
python -m hakam build                        what the daily run does (without posting)
python -m hakam prepare --count 7            prepare seven entries into queue/ (see SETUP: if Transfermarkt blocks the cloud)
python -m pytest
```
Set `HAKAM_NO_AI=1` to skip the external caption writer.

Setup: [docs/SETUP.md](docs/SETUP.md).

## Animated goal challenge — مين سجّل الجون؟

Run `python -m hakam goal 001` with `src` on PYTHONPATH. This local command writes
`out/goal/001/reel.mp4`, `cover.jpg` and `caption.txt`. It does not publish or change the five daily slots.

For another round, put the edited 4:3, 30 fps MP4 in `assets/goals/002.mp4` and run the command with
`002`. Use a numeric filename and check the animation for names, crests, scoreboards and identifying
text before rendering. The renderer uses the supplied visuals as-is, replaces all sound with
game effects, and keeps the comment prompt visible without a timer. End on an anonymous celebration. Do not repeat the shot.
The final shot holds on the last pose for 1.5 seconds. There is no answer field.

### Daily goal game

Windows runs "Hakam - daily animated goal" at logon and every 15 minutes. The PC needs a signed-in
Windows session. The first check after 09:00 Cairo prepares one review. The new game uses its own
files under `out/goal/daily` and leaves the five regular games alone. See `pc.log` for errors.

The PC picks from a rotation of well-known goals. Search checks public video titles for the player
and opponent. The renderer uses original animated shot types, fictional players and a stadium beat.
These scenes are stylized approximations of the plays. Search does not verify the footage, and
the bot does not copy the source video or music. Each local `private.json` records the intended
answer, year, shot type and any reference link. Only the video and public caption go for review.
A failed lookup triggers another candidate or one of three reserve drafts.

The PC uploads an unpublished draft release for Telegram delivery. The review workflow checks the
private sender, message, nonce, video hash and caption. Approving authorizes both Hakam channels.
A rejection prevents publication of that version. No approval means no post. The workflow checks
for callbacks periodically, so a response may take several minutes. If a platform upload cannot
be confirmed, check the channel before any retry to prevent duplicates. Keep the shared bot's
Telegram update queue available to this workflow.

For the custom first round, the current render is `out/goal/006/reel.mp4`. Earlier cuts are obsolete.
