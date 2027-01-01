# حكم القهاوي
Read DESIGN.md for the daily episode and category Shorts. The rules below document existing jobs and their limits.

## Hakam’s standing format from 1 January 2027

Every new Hakam post follows the first-frame format in [the production guide](FIRST-FRAME.md). It applies to manual work, automated batches, morning games, remakes, new series, covers and YouTube releases. Put the question or first clue on screen immediately. Show freely reusable, credited photos with named players and keep any hidden identity out of the opening. This takes precedence over older menu, cover-hold and no-photo directions for Shorts. Keep Hakam separate from Footy Guru, Toons and Football Edits.

## YouTube only

As of 1 January 2027, publish Hakam Ahawy exclusively on YouTube (UCXu26K2glngpy6YsAj8m18g). This covers all new and pending Shorts, episodes, races, morning games, manual releases and retries. Never send or schedule Hakam posts on Instagram, TikTok, Buffer or another platform. Keep previous posts intact. Do not backfill other platforms. Preserve YouTube bookings, private reserves and duplicate checks. Other channels keep their own rules.

## Current scheduled jobs

For January 2027 follow the January YouTube calendar. January 1 already has four public Shorts including the two early releases. On January 2–31 the advance scheduler handles the 10:00 crest Short. The full episode is at 13:00, Short-1 at 15:00 and Short-3 at 19:00 Cairo. The other edits stay private. Verify each existing booking before any upload.

## Default production slots outside January 2027

At 10:00 and 12:00 Cairo only reviewed morning/ packages run. Open on the first crest. Add crests at 5 and 10 seconds, reveal at 20 and finish at 25. Slots close after 30 minutes. Never use the old player queue, previous solo answers, group appearances or reserved café identities. A missing or changed package cannot fall back to the old renderer. The full episode is independent.

Add sourced player records in morning/players.json in release order. With PYTHONPATH=src run scripts/package_crests.py render with numeric player IDs. Inspect the MP4 with sound, short-frames.jpg and short-crops.jpg, then run the approve action with reviewed IDs. Commit the player file with the MP4, cover.jpg, short.json and review.json. The publisher rechecks identity, template and both files.

The daily café release is selected from `cafe/YYYY-MM-DD/release.json` using Cairo time. The 13:00 full episode is YouTube only. The 15:00, 17:00, 19:00 and 22:00 challenges go to YouTube only. On 15 December 2026 only, allow one extra Short for the earlier player post. A missing date skips publication. Check the rendered media and quiz, then package the next date with a unique episode ID and SHA-256 hashes. Never retry an unconfirmed upload without checking the channel.

## Daily production
Use only the approved café renderer in scripts/cafe_render and scripts/category_shorts.py. Batch-review questions once. Keep valid easy questions moving. Never fall back to old reels or weekly compilations. Use scripts/package_cafe.py for release checks. Hakam and Toons upload directly to their YouTube channels. Never create, recreate or populate playlists during upload, retry, weekly publishing or sign-in.
