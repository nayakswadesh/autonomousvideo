# Additional visual designs — review pack

Status: review only. No production selection, planner prompt, model call, project
state, approval or treatment registry has been changed.

Open `output/treatment-variants-review/index.html` for the four design boards,
side-by-side videos and eight individually playable variants. The combined
`comparison-reel.mp4` runs for approximately 42 seconds. In comparisons, the current
production render is on the left, followed by the two alternatives.

| Existing family / treatment | Additional design A | Additional design B |
| --- | --- | --- |
| claim_boundary / bounded_statement | Statement + margin note | Emphasis + scope ribbon |
| concept_contrast / juxtaposition | Open editorial columns | Stacked comparison bands |
| synthesis / mosaic | Staggered graphic tiles | Accumulating spotlight list |
| evidence / signal_to_inference | Open evidence path | Linked observation rows |

These are alternative compositions for existing treatments, not additional
semantic choices. They consume the same validated `Scene` objects. Original text,
spoken anchors, measured cue times, graphic visibility and illustration references
are retained. Existing narration is extracted from each source chapter; there are
no image, writing or speech API calls. The narration is not sped up or rewritten.

Each alternative provides measured wrapping within its allotted rectangles,
readable minimum type sizes and a reserved lower caption area. Individual previews
omit burned-in subtitles to isolate the design. The baseline video retains its
existing subtitles. Design boards omit captions in all three panels.

The layouts vary hierarchy, alignment, spatial grouping and entrance movement.
They do not add factual copy, new reveal slots or graphics where the approved
scene specifies none. Optional supporting detail remains unused in treatments
that do not render it.

## Implementation and verification

- Review renderer: `src/autonomous_studio/rendering/semantic_variants.py`.
- Reproducible offline pack: `scripts/render_treatment_variants_review.py`.
- Origin, exact scene data, timing and container QA: the pack's `manifest.json`.
- Layout measurements: each variant's `*-layout.json`.
- Tests: `tests/test_semantic_variants.py`, plus existing semantic diagram and
  extended-family tests (46 passing together).

Tests cover maximum permitted copy, three/four-input mosaic layouts, optional
graphics, contrast of at least 4.5:1, safe text bounds, reveal visibility before and
after each approved cue, unsupported variant rejection and production context
isolation. No copied text is shortened or silently dropped.

If approved, integration should add a separate presentation-variant selection
within each existing treatment. It should not multiply the visual planner's
semantic treatment menu. That production integration is outside this review pack.

## Subtitle review (production integration remains on hold)

The `subtitles/index.html` gallery and `subtitles/subtitle-comparison-reel.mp4`
reuse the source chapters' SRT timestamps and the actual production `_caption`
painter. All eight alternatives are shown with original narration. This is not
an approximation of the production subtitle style.

All captions in these four excerpts fit on one line. A separate static two-line
stress test uses longer extracts of the same narration; it is explicitly labelled
and does not propose new caption timing or grouping.

The two-line panel begins at y=442 in 960x540 design coordinates, versus y=472
for one line. The earlier y=462 text boundary therefore protects one-line
captions only. Both mosaic alternatives place their takeaway too low for two-line
captions. Their stress boards demonstrate the overlap. The six other designs
have no text overlap with two-line captions in these specific example scenes;
this does not establish safety for every permitted text length or graphic layout.

Suggested review revisions, not yet implemented:

- **Compact staggered tiles:** retain the existing tile composition and reveal
  order; reduce excess vertical padding and move the takeaway into a dedicated
  band above the two-line caption area.
- **Compact spotlight list:** retain accumulating rows and highlighting; reduce
  row spacing and reserve a separate takeaway band above captions. Keep prior
  rows readable and retain all three/four inputs.

Both should keep a visible gap above the actual subtitle panel, preserve readable
minimum fonts and exact copy, and be tested with maximum permitted text and
graphics before production approval. Do not shrink subtitles or change narration
to accommodate these layouts.

An additional maximum-copy check found that `evidence_path` with graphics and a
maximum-length inference can also enter the two-line subtitle panel. The actual
dinosaur excerpt does not overlap. Prefer `linked_rows` for longer inference
copy, or refine the open evidence layout's lower text boundary before integration.
The remaining five layouts had no text intersection in this tested maximum-copy
matrix. Actual eight preview clips each passed decoding and audio checks and had
zero text/subtitle intersection frames. See `subtitles/audit.json` and
`subtitles/maximum-copy-audit.json` for the measurements.

## Refined subtitle-safe previews

The recommendations have now been applied to the review renderer only. New
outputs are in `output/treatment-variants-review/subtitles-refined/`; earlier
review clips and stress boards are preserved in `subtitles/`.

- Compact staggered tiles have shorter cards, reduced row spacing and a takeaway
  band ending at y=432 rather than y=461.
- Compact spotlight list uses shorter rows, keeping all inputs visible, and moves
  its takeaway above y=432.
- Open evidence path moves the illustrations and lower text areas up. Observation
  and inference text now fit within y=432, including maximum-length inference
  copy with illustrations.

The production two-line caption panel starts at y=442 at 960x540. These three
refined designs leave at least a 10px text clearance. No subtitle fonts, scene
copy, spoken anchors, reveal counts, audio or approved graphic choices changed.
The five unaffected designs remain unchanged.

Expanded tests exercise the eight variants with maximum copy, graphics on/off
and mixed, intermediate entrances, pairwise text collisions and unchanged scene
data. Compact mosaics additionally cover three/four inputs and 960x540,
1280x720 and 1920x1080 output. All 16 maximum-copy/graphic configurations now
clear two-line subtitles. Separate static two-line boards use longer extracts
of approved narration and are explicitly labelled as typography stress tests.

Production selection and integration remain on hold pending visual approval.

## Production integration approved

The user approved integration after reviewing the subtitle-safe refinements.
The production architecture and verification details are documented in
`docs/longform-presentation-variants.md`. Earlier preview artifacts are retained
as review history; the integration adds deterministic persisted layout selection
without changing model treatment choices.
