# حكم القهاوي • منيو القهوة

For full-length YouTube covers apply the mandatory Full cover rule in agents/creative-director.md. The two reference JPGs in covers/youtube define the fixed template and colors. Gameplay and vertical Shorts have separate layouts.

## Hakam’s standing format from 1 January 2027

Every new Hakam post follows the first-frame format in [the production guide](FIRST-FRAME.md). It applies to manual work, automated batches, morning games, remakes, new series, covers and all destinations. Put the question or first clue on screen immediately. Show freely reusable, credited photos with named players and keep any hidden identity out of the opening. This takes precedence over older menu, cover-hold and no-photo directions for Shorts. Keep Hakam separate from Footy Guru, Toons and Football Edits.

## Daily café quiz and category Shorts

These are mandatory production instructions for the two-column quiz. Read this file, README.md and config.yaml before editing, rendering or scheduling. Follow the owner's latest directions. Preserve the existing design and show any proposed redesign before changing it.

- Use the hanging board, compact tea selections over live play, player photos with credits where suitable and café sounds from FIRST-FRAME.md.
- Daily target for the new format is one 8–12 minute Arabic YouTube episode with five rounds of four questions and one bonus. Give viewers 12 full seconds after the last choice or clue appears. Explain the answer.
- Use four different challenges from four different rounds of the same episode for the daily Shorts. Each vertical cut gets 15 seconds after the final choice. A question can appear in its parent episode and one corresponding Short. Never recycle it as a new question or another Short.
- Check the entire batch against prior episodes, queued questions and published history. Compare the actual fact, clues, answer and choices. Rephrasing or shuffling a repeated question does not make it new. Replace duplicates before rendering. Keep the existing README player and game cooldowns. Vary the challenges and explanations while keeping the approved look.
- Verify sources, answer accuracy, selection, reveal, timers, picture and sound. Keep previews separate from live posts. The separate animated-goal approval procedure applies to that series only.
- Check the deployed schedule before any switch. Do not run the old and new schedules together. The target above does not itself change live posting.

Render vertical games with src/hakam/render/first_frame.py. Use scripts/cafe_render/long_quiz.py for landscape.

 
## Visual details
Use a fixed enamel board with a brass edge and dark diagonal stripes. Keep the painted texture fixed. Use the original tea-glass movement, slower approach to each selected row, chalk loop, landing tap and glass chime. Use a whistle at timeout. Keep the layout clear of mobile controls. For 1080 × 1920 work keep essential content within x 90–950 and y 220–1540. Use the topic and question in the cover without revealing the answer.

## Opening and answer

Start every Short on the question or first clue with its full timer. For خمّن اللاعب and خمّن النادي keep prior clues visible, add clues at 5 and 10 seconds and reveal at 20. Finish with the answer, evidence and one question-specific follow-up for five seconds. Use the dedicated JPG and check the matching live frame at 1.6 seconds.

## سؤال المستحيل
Use an obscure, verifiable match detail that a knowledgeable fan is unlikely to recall. Skip famous records, guesses between options, giveaway clues and repeated facts. Give two precise contextual clues. Check whether a fan could guess it from a famous record alone. Verify the answer against a primary match record in SOURCES.md.

Keep the original single countdown and bar. Add only two small horizontal dashes on the bar for the upcoming hints at 5 and 10 seconds. Stack all three player hints centered without numbers in the same light text on the bare board, with no filled cards. Keep other games unchanged.

The GitHub render scripts are scripts/cafe_render/long_quiz.py and quizshorts.py, followed by scripts/category_shorts.py. Set HAKAM_WORK to the working folder with quiz.txt, episode-id.txt and the existing history database. Set PYTHONPATH to src. Keep the original history across releases. Run the history and cooldown checks before packaging.
