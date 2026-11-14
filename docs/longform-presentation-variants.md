# Long-form presentation variants

The production pipeline supports the original layout plus two approved visual
variants for each of four existing treatments:

| Family / treatment | Alternatives |
| --- | --- |
| claim_boundary / bounded_statement | Statement + margin note; emphasis + scope ribbon |
| concept_contrast / juxtaposition | Open editorial columns; stacked comparison bands |
| synthesis / mosaic | Compact staggered tiles; compact spotlight list |
| evidence / signal_to_inference | Open evidence path; linked observation rows |

## Decision ownership

The visual planner still chooses the semantic family, treatment, text, graphics
and spoken anchors. The model-facing contracts and models are unchanged.

After assets and semantic scenes are assembled and cues aligned to measured
speech, studio code selects a compatible presentation. Rendering reads that saved
choice; it never independently chooses or rerolls a layout. No API calls are added.

For each scene, the selector tests the registered layouts at the actual output
dimensions. Measured text must fit without clipping or collisions. When captions
are enabled it reserves the production two-line subtitle panel. The original
design remains a candidate when it passes these same checks. For example, its
low takeaway position may disqualify the original mosaic when captions are on.

Among compatible choices, code avoids the last presentation used for that
treatment where possible, then favours the least-used layout. A stable hash of
project ID, creative version, beat ID and candidate breaks ties. History spans
chapters; compatibility takes priority over variety. Existing valid saved choices
take priority over rebalancing, so restarts cannot alter reviewed output.

No copy is shortened, reveals dropped, narration rewritten or assets regenerated
to force a candidate to fit. If every candidate fails, production stops with the
individual reasons. Trying alternative registered layouts is a local layout check,
not an AI creative retry.

## Persistence and cache behaviour

- New live long-form projects snapshot `longform_presentation_policy=balanced-layouts-1`
  in their creation settings.
- `longform_presentation_selections[chapter_id][beat_id]` stores the variant,
  policy, creative version, scene fingerprint, reason and excluded candidates.
- The semantic stage persists this state and a
  `presentation-selection-report.json` artifact before chapter encoding.
- Each saved motion shot contains `presentation_variant`. Reconstruction restores
  it from matching project state. Missing or stale choices require preparing
  scenes first; rendering cannot silently select a replacement.
- Chapter render hashes include presentation selections and the presentation
  renderer version. They do not invalidate paid semantic-planning inputs.
- A changed scene, caption policy, dimensions or creative version invalidates the
  applicable selection. Unchanged scenes retain their saved choices.

Existing projects without this policy retain the original layout. There is no
automatic migration or rewrite of approved artifacts. Shorts, image scenes,
closing scenes and the other treatment families are unaffected.

## Implementation

- Registry, dispatch and executable preflight:
  `src/autonomous_studio/rendering/presentation.py`.
- Approved alternative compositions:
  `src/autonomous_studio/rendering/semantic_variants.py`.
- Deterministic selection and reconstruction:
  `src/autonomous_studio/workflow/presentation_selection.py`.
- Studio-owned persisted record:
  `src/autonomous_studio/domain/presentation.py`.

The new variant renderer preserves minimum readable sizes, text wrapping,
contrast-tested colours, optional graphic visibility and speech-driven entrances.
The compact mosaic and evidence layouts reserve extra clearance above two-line
subtitles. Production preflight checks intermediate reveal/entrance states as
well as opening and final states; encoding performs another selected-layout check
for alternative variants before it starts writing frames.

## Verification and offline proof

Tests cover cross-chapter rotation, deterministic tie-breaking, actual fit and
candidate rejection, all-candidate failure, restart persistence, cache changes,
production dispatch, captions on/off encoding, glyphs, maximum copy, mixed
graphics, three/four-input mosaics and unchanged approved scene data.

`scripts/render_presentation_production_proof.py` renders a complete offline review
of project `0414b832065b` using an in-memory copy and existing approved motion
plans, assets and narration. Output is under `output/presentation-production-proof`.
It saves decisions before encoding and verifies original chapter hashes after
assembly. It does not update live state, send approvals, publish or call models.

Integration verification: 108 targeted/regression tests passed across the main
suite and the two added stage/default-policy checks. The completed offline proof
is 1920x1080, 255.4 seconds, with playable video and audio. Its selection report
demonstrates variation across chapters; original source chapter hashes and the
live project's presentation policy remain unchanged. Telegram was reloaded with
the integration after confirming there were no active production jobs.
