# Shorts text overlay implementation plan

This plan covers three changes identified in the visual audit of 64 frames across 32 shots in five completed Shorts. Point 1 records the agreed duplicate-text rules. Points 2 and 3 define pilots for captions and overlay layout before any production rollout.

## 1. Remove duplicate editorial text

Before laying out a Shorts frame, resolve the effective series label, eyebrow, headline, annotation, and planned reveal labels from the approved shot and asset plan. Compare the visible copy using deterministic normalization. Ignore capitalization, extra whitespace, and non-meaningful punctuation. Treat `+` and `and` as equivalent where they join words, while preserving signs and operators that affect the meaning of numbers or comparisons.

| Where | Rule | Audit example |
| --- | --- | --- |
| Opening series label and eyebrow | Keep one when both say the same thing. | Wood frogs at 0:01 displays “Winter survival” twice. |
| Image headline and annotation | Keep the headline when the annotation is an equivalent restatement. | Honey at 0:08 displays both “Sugar conversion + water loss” and “Sugar conversion and water loss.” |
| Eyebrow or annotation and planned reveal | Keep the reveal in its timed slot. Omit equivalent supporting copy for the whole shot, including before the reveal. | Plants at night at 0:25 shows “One measured cycle” as both an eyebrow and a study item. |
| Metric eyebrow and heading | Keep the heading when the eyebrow repeats it. Keep the value, unit, denominator, and qualifications that affect interpretation. | Honey at 0:31 repeats “Original water lost.” The study-specific caveat still matters. |

Apply these rules to editorial display copy in the Shorts renderer. The rules compare text across known slots, so they work across topics, image-backed scenes, and code-rendered visuals with those slots. Preserve the approved narration, full subtitles, exact opening-hook treatment, and reveal timing. Preserve meaningful qualifications such as “Laboratory result” and “not a winter survival guarantee.” Avoid fuzzy matching or substring removal. Broader paraphrases can be reviewed later as a prompt change if the first pass leaves enough repetition to justify it.

Use one stable decision per shot so supporting copy does not flicker as captions or reveals change. Use the same resolved copy for rendering and layout checks. This work can run on saved shot plans and requires no model calls.

### Verification

- Compare the same timestamps before and after on the five audited Shorts. Include at least one opening, image annotation, study reveal, and metric shot.
- Test punctuation and conjunction variants, and make sure numeric signs, comparison symbols, and distinct qualifiers survive.
- Verify that the timed study label still appears at its original cue and that subtitles remain complete.
- Confirm existing text-fit and contrast checks pass with the cleaned copy. Check whether the remaining hierarchy is clearer at phone size.

Point 1 is implemented in the Shorts editorial renderer. Six paired frames from the five audited projects are in `output/diagnostics/shorts-text-audit/point-1/`. The five duplicate cases lost only the redundant text and its backing. The polar bear control was pixel-identical. The study reveal, metric qualification, and caption text were checked in the paired frames. The targeted tests also cover a study reveal before and after its spoken cue and the preservation of signs and qualifiers.

## 2. Subtitle readability and highlighting

### Caption design to pilot

- Display **one line with one to four words**. Group words into short, natural phrases and measure each group at the target font size. If a group is too wide, use fewer words. Reduce the font only when a single unusually long word cannot fit. Carry all approved narration through the sequence in its original order.
- Compare **28, 30, and 32 px** on the renderer’s 540×960 layout against the current 23 px target. Use a consistent size within each variant, with a stable baseline and plate height.
- Position captions consistently in the lower third. Center the line within the usable width, allow extra clearance on the right for Shorts controls, and leave room above the caption plate for editorial annotations. Check the position on a phone with the YouTube interface visible.
- Use a compact translucent dark plate with consistent padding. Highlight the active word by changing its color. Keep the line, word positions, font size, and weight fixed during the highlight. Check the contrast of both active and inactive words.

### Timing and comparison

Shorts has measured clip durations and proportional caption timing. Reuse the long-form word-timestamp transcription and cache for the highlighted variant. Transcribe the saved narration clips before rendering, align the returned timestamps to the approved script, and use the script as display copy. Show a caption group without highlighting if its word alignment is unreliable. Use the same timed groups for the highlighted and unhighlighted comparisons so the difference is the highlight itself.

1. Select short excerpts from the audited videos covering a busy image, a code-rendered comparison, and a long technical word. Include fast speech and a pause to assess timing.
2. Compare the current captions against single-line variants at 28, 30, and 32 px using the same footage and audio. Choose the size and position that work across excerpts at phone size.
3. At the chosen size and position, compare the same caption groups with and without the timed color highlight. Check word coverage and order, line fit, contrast, clearance from graphics and app controls, and whether the highlight follows the voice without distracting from the image.
4. Use the pilot review to decide whether to adopt single-line captions with highlighting, adopt the layout alone, or refine the design first. The pilot uses existing video and narration. The highlighted comparison requires word timestamps for the selected excerpts.

### Pilot results

The isolated pilot compares the current captions with 28, 30, and 32 px on saved footage from Honey, Polar Bear, and Plants at Night. A second comparison holds the 30 px layout and grouping fixed while adding word highlighting. The pilot uses each original video's audio mix and reuses the approved shot, artwork, and spoken text. The clips are in `output/diagnostics/shorts-text-audit/point-2/`.

All 53 approved words fit across the three excerpts at each size. At 30 px, 13 of 16 groups had usable timestamps for every word. The other three display the approved text without highlighting. Whisper returned zero-duration timestamps in two places and misspelled part of the plant's name. The measured contrast on a solid white background behind the plate was 14.1:1 for ordinary text and 11.5:1 for highlighted text.

The approved production style uses Segoe UI Bold at 30 px, with the highlight changing only the active word's color. The bundled Barlow Condensed Bold font is used when Segoe UI Bold is unavailable. Planning checks the same caption layout with estimated timings, and the video renderer uses measured word times from the cached transcription when available. Caption-disabled Shorts skip transcription. Clearance from the live YouTube controls is still unverified on a phone.

## 3. Layout symmetry and visual hierarchy

### Comparison cards

Measure every approved label at the same font size and fit equal-width cards to the tallest wrapped text block. Use consistent padding, gaps, and left text edges, and vertically center the full text block in each card. Test a single restrained translucent backing covering the card so the label and its container read as one element on a busy image. Preserve reveal order and timing by calculating the layout before any of the cards appear. If the measured stack exceeds the available height, try a better wrap and then a shared font reduction within the existing legibility limits. Run the existing fit and contrast checks.

The layout uses text dimensions, space available, and the existing caption clearance. The same rule applies regardless of the subject or which of the labels wraps.

### Headline placement over artwork

For the pilot, manually mark a region where headline text can sit clear of the focal subject. Within it, test a small set of line breaks and positions at the current font size. Preserve the approved words. Try a modest change in image framing if required, and check the opening and loop-matched outro together. Flag a shot for review if there is no reliable region or the headline still conflicts with the subject. Keep the layout stable throughout the shot and check subject clearance across its camera movement.

The same positioning rule can protect a face, specimen, landmark, or diagram detail. The manually marked region is a pilot input. Decide how a future planner or reviewer should supply it after seeing how the pilot performs.

### Cross-topic test matrix

| Area | Saved footage | What it tests |
| --- | --- | --- |
| Comparison cards | Plants at night at 0:37–0:43 and polar bear fur around 0:41 | Busy foliage and bright, textured imagery. Check even padding, shared card height, readable one- and two-line labels, and aligned reveals. |
| Comparison cards | An additional completed Short from a different domain, such as history or physical science, if a comparable scene is available | Apply the same card rule to short and long labels. Include a three-card scene if the saved footage has one. |
| Image headline | Polar bear opening around 0:03 and its matching outro | Check whether alternate line breaks and position clear the bear’s head and preserve the loop composition. |
| Image headline | Honey opening around 0:01 and at least one additional saved opening with the focal subject in a different area | Test a long, wrapped question and different text-safe regions. Include a frame with limited open space to exercise the review fallback. |

Render paired excerpts with identical audio, overlays, and timing, changing only the treatment under test. Compare them first at phone size and with the same caption design on both sides. Check that viewers can read the headline while recognizing the subject, that cards remain easy to scan as they enter, and that captions and graphics have clearance. Retain existing assets and use the before-and-after review to decide whether each treatment is ready for production. The layout pilot can use saved footage and plans without new model calls.

### Pilot results

The comparison-card pilot uses Plants at Night, Polar Bear Fur, Cuttlefish Memory, and the Diomede Islands. It measures the tallest wrapped label before animating, then applies one card height and font size across the shot. Each card has a single translucent backing. The two-card plant scene can use shorter cards. The three-card cuttlefish scene fits all approved text at a common 25 px, with a larger share of the artwork covered by the stack.

The headline pilot tests the Polar Bear opening and outro together plus the Honey and Parker Solar Probe openings. It keeps the existing headline font size and approved words, then chooses line breaks and tighter spacing within a manually marked area. The Polar Bear opening and outro use matching headline bounds. The Cuttlefish opener exercises the review fallback because the marked area cannot fit the headline at its existing size. Its comparison is pixel-identical.

Review files are in `output/diagnostics/shorts-text-audit/point-3/`. Matched panels share the same approved wording, artwork, camera motion, caption schedule, and original audio mix.

The production Shorts renderer now uses the shared comparison-card sizing and keeps the existing outlines and local text contrast treatment. It measures the approved labels at a common font size and centers each full text block. Headline repositioning and the card-wide backing remain pilot designs.
