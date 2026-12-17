# حكم القهاوي
Read DESIGN.md for the daily episode and category Shorts. The rules below document existing jobs and their limits.

## Current scheduled jobs

At 10:00 and 12:00 Cairo the player career quiz uses the João Félix layout (430w1HNv6BU). Only these two slots draw from the prepared player queue. Each closes after 30 minutes. A missed morning game never replaces a café item. The noon game does not delay the full episode. Morning posts require a complete crest path and an unused player. The PC queue task replenishes material.

The daily café release is selected from `cafe/YYYY-MM-DD/release.json` using Cairo time. The 13:00 full episode is YouTube only. The 15:00, 17:00, 19:00 and 22:00 challenges go to Instagram and YouTube. On 15 December 2026 only, allow one extra Short for the earlier player post. A missing date skips publication. Check the rendered media and quiz, then package the next date with a unique episode ID and SHA-256 hashes. Never retry an unconfirmed upload without checking the channel.

## Daily production
Use only the approved café renderer in scripts/cafe_render and scripts/category_shorts.py. Batch-review questions once. Keep valid easy questions moving. Never fall back to old reels or weekly compilations. Use scripts/package_cafe.py for release checks. Hakam and Toons upload directly to their YouTube channels. Never create, recreate or populate playlists during upload, retry, weekly publishing or sign-in.
