# حكم القهاوي • منيو القهوة

For full-length YouTube covers apply the mandatory Full cover rule in agents/creative-director.md. The two reference JPGs in covers/youtube define the fixed template and colors. Gameplay and vertical Shorts have separate layouts.

## Daily café quiz and category Shorts • 15 December 2026

These are mandatory production instructions for the two-column quiz. Read this file, README.md and config.yaml before editing, rendering or scheduling. Follow the owner's latest directions. Preserve the existing design and show any proposed redesign before changing it.

- Keep the dark striped Shorts board, brass details, Cairo and Rakkas lettering, grass YouTube logo, tea-glass cursor, chalk circles and café sounds. Keep both columns visible. Select the topic on the right, then the game on the left. Omit both column headings. No casino wheel, extra portraits, player photos or voice-over.
- Daily target for the new format is one 8–12 minute Arabic YouTube episode with five rounds of four questions and one bonus. Give viewers 12 full seconds after the last choice or clue appears. Explain the answer.
- Use four different challenges from four different rounds of the same episode for the daily Shorts. Each vertical cut gets 15 seconds after the final choice. A question can appear in its parent episode and one corresponding Short. Never recycle it as a new question or another Short.
- Check the entire batch against prior episodes, queued questions and published history. Compare the actual fact, clues, answer and choices. Rephrasing or shuffling a repeated question does not make it new. Replace duplicates before rendering. Keep the existing README player and game cooldowns. Vary the challenges and explanations while keeping the approved look.
- Verify sources, answer accuracy, selection, reveal, timers, picture and sound. Keep previews separate from live posts. The separate animated-goal approval procedure applies to that series only.
- Check the deployed schedule before any switch. Do not run the old and new schedules together. The target above does not itself change live posting.

Reference files in the shared workspace are ../hakam-bot/src/hakam/render/topic_menu.py, ../hakam-bot/scripts/category_shorts.py and ../../Toons ammar/output/StudioRevision/{long_quiz.py,quizshorts.py,quiz_history.py} relative to the appropriate project folder. The local duplicate checker alone cannot verify equivalent wording or all historical posts.

 
## Visual details
Use a fixed enamel board with a brass edge and dark diagonal stripes. Keep the painted texture fixed. Use the original tea-glass movement, slower approach to each selected row, chalk loop, landing tap and glass chime. Use a whistle at timeout. Keep the layout clear of mobile controls. For 1080 × 1920 work keep essential content within x 90–950 and y 220–1540. Scale these margins for the 720 × 1280 category previews. Use the topic and question in the cover without revealing the answer.

## Atal template
Use published Short dONkEVV8YUE as the reference for the hanging enamel board throughout the game. Keep the two-stage topic then game roulette. Use the same painted surface, brass frame and straps in landscape. Keep café questions and timing. Use the dedicated centered cover 0.5 s after the roulette for TikTok and its matching JPG for Instagram.

For خمّن اللاعب and خمّن النادي, override the standard timers in both formats. Show the first hint at 0 seconds, add the second at 5 and the third at 10. Reveal at 20 seconds. Hold the first hint cover after the Shorts roulette for 1.5 seconds, included in the first five seconds. Keep all earlier hints visible and preserve their original colours.

Hold the completed title and selected roulette board for two seconds each, excluding movement.

## سؤال المستحيل
Use an obscure, verifiable match detail that a knowledgeable fan is unlikely to recall. Skip famous records, guesses between options, giveaway clues and repeated facts. Give two precise contextual clues. Check whether a fan could guess it from a famous record alone. Verify the answer against a primary match record in SOURCES.md.

Keep the original single countdown and bar. Add only two small horizontal dashes on the bar for the upcoming hints at 5 and 10 seconds. Stack all three player hints centered without numbers in the same light text on the bare board, with no filled cards. Keep other games unchanged.

The GitHub render scripts are scripts/cafe_render/long_quiz.py and quizshorts.py, followed by scripts/category_shorts.py. Set HAKAM_WORK to the working folder with quiz.txt, episode-id.txt and the existing history database. Set PYTHONPATH to src. Keep the original history across releases. Run the history and cooldown checks before packaging.
