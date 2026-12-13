# منيو القهوة

The waiter moves a brass tea glass down a painted list. A chalk loop singles out the order. The lettering leaves the list and docks at the top of the next board. Keep the original logo, deep green stripes, cream lettering and brass rules. The sign reads «حكم القهاوي» and «خناقات الكورة بتتقفل هنا».

## References in words

Think of the long, narrow drinks boards above Cairo café counters. A painter left extra space before the prices and lettered the house name larger than anything else. An enamel lip has lost paint around its fasteners. A torn order slip overlaps the left edge. Borrow the off-register red ink, heavy black type and limited spot colours of Egyptian match programmes from the seventies. Leave clean green space around the action. The texture stays fixed to each surface.

## Layout and type

Use a 1080 × 1920 master at 30 fps. Live content fits y 220–1540 and x 90–950. Use a right-aligned title at 340, a rule at 445, a prompt near 510, objects between 580 and 1280, and a countdown or answer below. Covers use the same objects with the question inside the central square. Rakkas at 118 for game titles, 82 for the menu and 72 for answers. Cairo at 46 for questions, 38 for labels and 30 for small notes. Fit long names down without stretching. Brass is a rule or a physical object, yellow marks a choice, red marks a stamp.

## Timing

At 30 fps the cursor reaches the chosen line on frame 30. Distribute earlier arrivals over a fast run and a longer braking interval. Ease each move with smoothstep. Wrap at the bottom by handing the glass back to the top edge. Allow a two-frame settling slip. Draw the loop during frames 31–39, hold, then move the same title to the game heading with a cubic ease from frames 44–56. Hold through frame 59. The board stays still. Use pitched ticks, a wooden tap and glass resonance at the landing, then a short whistle at time up.

## Objects

Chalk links the career crests. A tray holds two tea glasses for market values. Four dominoes carry portraits, with one reversed independently of the answer. An opaque panel hides the mystery crest completely until the reveal; no colour or outline shows through. A referee card carries each claim. A chalk score rail frames the goal footage. Portraits and badges come from prepared episodes.

## Production and review

The two-second menu uses the five titles in hakam.games.GAMES plus the separately produced goal episode. The tea-glass cursor moves through every row at least once. A stable digest of the prepared player IDs chooses the first row. Goal episodes use the clip number or the daily scene seed. No metadata is added. The chalk loop hugs the measured title width. The old lettering clears during the first half of the move and the header rule waits until frame 56.

Use the repository environment with PYTHONPATH=src. From hakam-bot run these commands after preparing local queue or library episodes and a 4:3 goal clip at assets/goals/001.mp4.

- python scripts/design_preview.py writes the stills and out/design/contact.png. Read across each row for the opening, browse, chalk selection, gameplay, cover and answer. The goal game keeps the scorer anonymous and shows the title transition in the last column.
- python scripts/design_preview.py all renders all six episodes. A single game key works in place of all.
- python scripts/design_preview.py compare assembles out/design/menu-review.mp4 from those episodes. Each four-second cut includes the full menu and an excerpt from active gameplay.
- python -m hakam preview 251664 --no-text exercises the normal player CLI. It needs Transfermarkt access for uncached material.
- python -m hakam goal 001 renders the goal episode. The low-level render function also accepts a bare clip with no episode ID for a frame-preserving export without an opener.

Round one led to a taller portrait on the referee card, a dedicated space for the verdict, and more clearance above goal footage. Round two tightened the chalk loop and increased the size of short career paths. The motion review caught a brass rule crossing the moving title, so that rule now appears after the lettering arrives.
