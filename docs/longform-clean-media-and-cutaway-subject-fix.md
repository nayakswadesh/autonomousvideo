# Clean image acquisition and required cutaway subjects

Implemented 16 November 2026 after review of project `9dac2f109665`.

## Duplicate reveals on image scenes

Acquisition used to burn the first approved overlay into the image unless a
`fresh_media_epoch` existed. Motion rendering then drew that same label at its
speech cue. All 17 generated scene images in the reviewed cut contained this
bottom plate in addition to the timed reveals.

`providers/longform_media.py` now saves clean generated/authentic imagery without
drawing reveal text. The motion renderer remains the owner of timed reveals;
subtitles retain their independent setting. Existing acquired files are not
overwritten by normal acquisition/resume.

## Empty subject in a guided cutaway

The approved `cutaway/guided` scene described a membrane containing RNA. Semantic
planning supplied two part illustrations, but no main illustration and the
unregistered symbol `bubble`. The resolver accepted a generic box for that
unresolved main subject. Asset validation checked the callouts but accepted the
box as ready.

The existing focal-inset main-subject pipeline now also covers guided cutaways:

- The existing semantic request schema requires a nonempty whole-subject concept.
  Its prompt distinguishes this illustration from the smaller callout assets.
- Both treatments reuse a ready detailed local subject when available; otherwise
  their explicit subject request goes through the existing illustration resolver.
- Missing descriptions and generic box placeholders fail clearly. A failed
  illustration request cannot silently become a neutral shape.
- Production validation requires a resolved detailed subject for both treatments.
- Guided cutaways keep their existing independent callouts and placement logic.
  Focal insets retain their one-base-image crop/feature-location behavior. No
  additional planning or feature-location call was added for guided scenes.
- Base acquisition also runs when an older beat lacks `screen_blueprint`.

No changes to Shorts, script generation, TTS, model routing, or reveal timing were
required. The user confirmed Luna for the changed existing semantic request.

## Project recovery

The user authorized at most one new illustration through the current configured
semantic illustration model and a rebuilt video for Telegram approval. Recovery
must reuse the 17 saved clean scene images, existing audio, word timings, music,
callout illustrations, and approved script/visual plan. The older review and its
source files remain on disk. Only the missing base subject and its two callout
locations are repaired locally; this does not replan the story.

The rebuild uses the existing versioned semantic-reuse path, including the
no-new-planning-call guard, and supersedes the older pending video approval.
The replacement cut requires a new human video approval.

## Verification

- 129 offline tests passed across guided-subject procurement, focal-inset
  compatibility, screen blueprint, semantic assets and clean acquisition.
- Eight new acquisition tests cover generated/authentic images with and without
  a fresh-media flag, pixel identity and preservation of already acquired files.
- Affected older expectations were updated and 12 targeted tests passed.
- No audience-quality or factual-image accuracy guarantee is inferred from tests;
  the repaired illustration and video still receive visual review.

Local recovery evidence and previews:
`output/diagnostics/9dac-clean-cutaway-20261116/`.

## Rebuild checkpoint and correction

The one authorized illustration was acquired successfully with
`gpt-image-2.5-flare` (26 of the 30 saved image requests used). Clean media and the
repaired guided scene were staged and validated without changing the script,
audio, labels or cue times. The original review files remain unchanged.

The existing rebuild helper then rejected chapter 2 because its empty semantic
batch is schema 1. All four beats in that chapter are image scenes; it has no
semantic decisions to migrate or regenerate. The helper currently requires
schema 2 unconditionally, even for an image-only chapter. This separate
rebuild-orchestration issue was explained before correction and authorized by
the user.

The rebuild now verifies the saved input hash using the batch's original format,
then upgrades an empty schema-1 batch only if every compiled shot is a media shot.
It records the schema-2 hash after validation. Nonempty legacy batches, missing
decisions, changed inputs and missing designed scenes still fail. Six dedicated
regressions cover these cases; the existing rebuild regression also passed
(7 tests total).

The project is being rebuilt as v2 using the normal semantic-reuse path, with all
provider requests disabled. The old pending video approval is superseded, without
approving the replacement. No additional illustration or TTS request is permitted.

At the user's request, ongoing progress monitoring is left to Telegram. A one-time
hidden local handoff waits for the controlled render launcher to exit, then starts
one normal worker only if no worker is already running. The normal durable review
outbox sends the new video/approval or reports a saved render failure. The handoff
script and logs are in the local recovery evidence directory. No publication is
auto-approved and no recurring app automation was created.
