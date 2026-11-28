# Shared media and voice settings, and focused story improvements

Status: implementation authorized and implemented on 15 November 2026; see verification notes below.
Prepared: 15 November 2026. Review project: `4d8ed95f0067`.

## Purpose and scope

Address four observations: poorly composed authentic images, an unconvincing opening/thumbnail promise, unexplained narrowing to monarchs and milkweed, and narration that needs more intentional performance.

The authentic-media and Gemini-voice settings apply to BOTH Shorts and long-form. Opening/story/performance prompt improvements initially target the reviewed long-form workflow. This does not authorize rewriting the Shorts writer. Both formats retain their existing research, approvals, visual treatment registry, rendering, alignment and publication workflows except for the explicit integration points below.

This is a forward-looking change. Existing approved projects retain their selected media, voice, script and artifacts. Any demonstration on the review project must be an explicitly requested comparison or versioned revision, not an automatic replacement.

## Findings from the current code

- `hitl/worker.py` already persists shared `/ttsprovider` preferences and snapshots future-project settings. It does not expose a shared Gemini voice or authentic-media preference.
- `workflow/engine.py` constructs both formats' voice specifications. Shorts currently reads the default Gemini voice from the legacy `longform_tts_voice` configuration; long-form additionally accepts a creation-setting override.
- Shorts media selection is in `providers/asset_planner.py`; acquisition and archival fallback are in `workflow/assets.py`. Long-form selection is in `providers/longform_visuals.py`, discovery orchestration in `workflow/longform_visuals.py`, and acquisition in `providers/longform_media.py`.
- `providers/whole_story.py` writes the whole long-form script, including a `delivery_direction` per narration block. Therefore performance direction can improve within the existing writing call.
- `providers/gemini_tts.py` already passes approved words separately from style metadata. It combines voice style, block direction, a generic narrator instruction and an optional long-form delivery profile from `audio/delivery.py`.
- `rendering/longform_motion.py::render_motion_thumbnail` takes clean opening art, applies the opening camera composition, and draws one headline. Publication selects an existing thumbnail artifact in `workflow/longform_publication.py`.

Paths above are relative to `src/autonomous_studio/`.

## 1. Shared authentic-media preference

### Product behavior

- Add `/authenticmedia yes|no|reset`; with no argument, show the current effective preference.
- Display `Authentic media (Shorts and long-form): yes/no` and its source in `/settings`.
- `no` means every newly planned image scene/background uses image generation. It does not turn code diagrams into image scenes or replace their local SVG assets.
- Research may still retrieve written sources. Music licensing and local branding assets remain unaffected. Authentic scene-media attribution disappears only when no authentic media is actually used; source references supporting the script remain.
- Recommended rollout: preserve the existing installation default; explicitly save `no` for this bot when the user approves implementation. A missing field on an old project must not silently turn its selected media into generated media.
- Snapshot `authentic_media_enabled` and its source at project creation for both formats. `/reset` returns to the configured installation default.

### Changes and enforcement

1. Add the configuration default and shared runtime preference using the existing settings persistence mechanism. Document precedence: saved Telegram preference, then environment default. Persist the effective value in each new project.
2. Include the effective policy in each format's existing planning request. When disabled, remove authentic media from the permitted choices and request a direct generation direction, rather than a source-search request with a fallback.
3. Enforce the setting before archival network work in both acquisition paths. Treat a newly generated plan that contradicts the policy as a clear planning-contract error; do not silently obtain authentic media or rerun the planner. The generation route should use the existing image-generation machinery directly, not pretend a Commons request failed.
4. Keep the existing project image budget and generation-failure behavior. Disabling authentic media can increase image expenditure; it must not bypass the budget or substitute an unrelated code scene when generation fails.
5. Keep composition requirements in generated-image directions: actual subject, intended framing, overlay-safe space and motion-safe margins. Preserve current contrast checks. Generation does not by itself guarantee visible subjects or readable text.

### Impact and proof

- Shared impact: settings, project creation, model-request cache inputs and usage estimates.
- Separate integration required: Shorts asset planner/acquirer and long-form visual planner/discovery/acquirer.
- Regression tests: both formats receive the saved preference; disabled runs make ZERO discovery, archival visual-review and archival-download calls; generated assets still acquired; enabled runs retain current behavior; reset and restart persist correctly; old approved projects remain unchanged; budget exhaustion and image service failures remain visible.
- No new inference call. Existing planning prompts change and need model confirmation before implementation. More image requests may occur because authentic selections are no longer available.

## 2. Opening and thumbnail: one promise, one headline

### Product behavior

The thumbnail contains one image and one prominent headline. The eventual YouTube title is a separate metadata field, not another line added to the image. The thumbnail, title and first spoken passage should promise the same experience, without requiring identical words or the same camera crop.

For this project, “From egg to monarch” describes a sequence but offers little curiosity and assumes knowledge of monarchs. “What begins on a milkweed leaf?” puts the plant ahead of the transformation. “What happens inside?” is an illustrative alternative, not approved final copy.

### Changes

- In the existing story-direction and whole-story writing prompts (`providers/whole_story.py`), ask for a concrete, newcomer-readable opening promise, earned by the story. Avoid an unexplained species/plant name as the primary hook unless that name matters to the audience's question. Use current story/opening fields; do not add a competing opening-package generation stage.
- In `providers/longform_visuals.py`, tie the opening image and thumbnail headline to the approved promise. Require a prominent focal subject and clear space for the headline; avoid answering the central question merely to label the picture. Retain current clean-art/no-baked-text image instructions.
- In `rendering/longform_motion.py`, assess thumbnail framing separately from the opening camera frame. Use existing clean art first. If the same art cannot support both, do not automatically spend on another image; present the limitation and seek approval for a separate request.
- Keep title/description generation in the existing publication stage (`workflow/longform_publication.py`), grounded in the approved story and selected headline. Review current prompt first and edit only if it fails that connection.
- Preserve publication thumbnail selection and upload plumbing. No new thumbnail-selection system or Shorts thumbnail redesign in this scope.

### Verification

- Render a thumbnail comparison and the first short opening clip from approved material, with paid generation authorized separately if needed.
- Inspect at thumbnail size: focal subject identifiable, one readable headline, subject not obscured, promise accurate. Human review decides whether it is compelling; no new hard validator attempts to score attractiveness.
- Test existing selected-thumbnail reuse and preservation through publication. Do not rerender the full video for this review.

## 3. Orient unfamiliar viewers without restoring claim-led narration

### Changes

- Refine only the long-form direction/script prompts in `providers/whole_story.py` with topic-independent audience-orientation guidance. Do not put project names, species names or a particular narrative approach into the production instruction.
- When narrowing a broad topic to a specific example, establish what the example is and why we are following it before relying on its particulars. This applies to people, organisms, places, events, objects and processes. Keep example-specific facts distinct from general explanations.
- Introduce unfamiliar names and technical terms through their role in the story, using ordinary language first when helpful. Give only the context needed to understand the next development; omit names that do not earn their cognitive cost. Do not force definitions for familiar words or require a glossary-like introduction.
- Make important connections explicit: how a newly introduced entity relates to the subject, why an observation matters, and how an explanation follows from what the viewer already knows. Briefly orient changes of time, place, scale or viewpoint when the connection would otherwise be unclear. Do not assume that a relationship obvious in the research is obvious to the audience.
- Preserve the whole-story freedom to choose material. Research provides factual boundaries, not a compulsory inventory of claims or terminology.
- Let the chosen narrative progression carry the story. Retain distinctions, caveats and repetition when they resolve a likely misunderstanding or advance the story; avoid repeatedly correcting a misconception that has not been established. Do not mandate transformation, investigation or any other approach for every topic.
- If existing audit guidance needs clarification, treat unexplained narrowing, jargon or missing explanatory connections as editorial review warnings, not new mandatory coverage failures. Do not introduce another audit call or an automatic rewrite loop.

### Impact and verification

- Future long-form direction and script generation only; research methodology, script schema, claim policy, visual treatment selection and Shorts writing stay intact.
- Review sample outputs across unrelated domains, including a broad topic narrowed to an example, an unfamiliar technical concept, and a change in historical or spatial context. Check that viewers can follow who/what is involved, why it matters and how developments connect, without forced definitions, a prescribed opening formula or increased factual density. Include a familiar-subject example to check that the guidance does not cause unnecessary explanation. Prompt tests verify the instruction; they cannot prove audience engagement.
- No automatic script revision for `4d8ed95f0067`.

## 4. Shared Gemini voice setting; better long-form block performance

### Voice setting

- Add `/geminivoice <name>|reset`; no argument shows the effective voice and supported choices. Show it alongside `/ttsprovider` in `/settings` and command help.
- Apply the selected voice to future Gemini projects in BOTH formats. Saving a Gemini voice while OpenAI is selected is allowed, but must clearly say it takes effect when Gemini is used. Never write a Gemini name into OpenAI's voice configuration.
- Introduce an unambiguous shared configuration name, retaining `STUDIO_LONGFORM_TTS_VOICE` as a legacy fallback. Do not rename or invalidate saved project voice IDs. Precedence: Telegram voice, shared environment default, legacy environment default, current built-in default.
- Validate before saving against the documented Gemini prebuilt voice catalog for the configured TTS model. Normalize only unambiguous case differences; reject unknown names and preserve the previous setting. Do not infer voice existence with an LLM or generate a sample on every settings change.
- Start with the documented prebuilt voices, with a dated catalog and a maintenance test. The provider also documents an Extended Voice Library endpoint, but that is not automatically proof that it enumerates every prebuilt voice. Do not invent a universal voice-discovery endpoint. Custom/extended voice enrollment is outside this change.
- No topic presets, automatic genre classification or switching voices inside a project.

### Performance instructions

- Improve the existing `delivery_direction` output in the long-form whole-story writing request. Generate notes for every block in the same request as the complete script, with the whole story visible. Use the current field/schema where possible.
- Notes should be selective and concrete: a meaningful phrase to emphasize, a contrast to distinguish, a phrase to let settle, or a gentle energy change. Ordinary connective blocks can have simple neutral direction. Do not demand an elaborate performance for every sentence.
- Keep canonical narration free of directions/markup. Pass the approved text verbatim and delivery notes through the existing metadata channel in `providers/gemini_tts.py`.
- Review the generic adapter/profile language for repetition or conflict with block notes. Keep one short stable narrator baseline. If simplifying the shared payload changes Shorts delivery, explicitly test that impact; do not silently apply a long-form performance profile to Shorts.
- Retain one TTS request per existing block. Generate all directions in the single writing request, then synthesize blocks independently as today. This preserves caching, targeted retries and measured alignment. No audio batching redesign or inline-tag parser in this phase.
- Voice and performance changes must affect the TTS cache key; current full-payload hashing already supports this and should be verified, not replaced. Leave prepared-audio approval locks intact.

### Verification and limits

- Unit tests: valid/invalid voice, case normalization, reset, persistence, both creation paths, OpenAI isolation, old-project stability, metadata vs spoken-text separation and cache invalidation.
- Listen to the same technical and narrative blocks with current Aoede direction versus revised Aoede direction. Optionally compare one user-selected voice afterward; a voice change and a direction change should not be conflated.
- Verify transcription/alignment still consumes canonical narration and actual audio. New performances can alter durations; never reuse old alignment for regenerated audio.
- Performance instructions influence delivery; they do not guarantee precisely timed pauses or a particular emotional result. Listening approval is essential.

Provider reference checked 15 November 2026: [Gemini speech generation](https://aistudio.google.com/docs/speech-generation). It documents voice configuration, verbatim transcript input, turn-level `speech_metadata` and separate inline events. The initial plan uses turn metadata only.

## Implementation sequence and review gates

| Phase | Work | Reviewable outcome |
|---|---|---|
| A | Shared settings, voice catalog validation, project snapshots, both media branches | Offline tests prove settings persistence and no archival calls when disabled; no live project altered |
| B | Long-form opening promise and newcomer orientation prompt changes | Direction/script text samples for review before generating media |
| C | Opening image/thumbnail composition | One thumbnail and opening-clip comparison, paid requests only with explicit authorization |
| D | Long-form block performance notes and payload simplification | Controlled same-passage audio comparison and alignment check |
| E | Restart one worker after local checks and only when safe | Settings visible in Telegram; user starts a fresh Shorts and/or long-form topic; usual approvals remain |

A and B can be implemented independently. C depends on agreement about the opening promise. D does not require rebuilding media or changing the approved script. A full project rebuild is not needed to validate these individual changes.

## Model, cost and operational boundaries

- The user authorized implementation and confirmed keeping current model routing. No new planning call was added. See the implementation record below for deployment and test status.
- For subsequent prompt changes, confirm models with the user under their standing preference. Do not silently replace models or add inference stages.
- Proposed routing remains the installed routing, subject to that confirmation. Voice validation is deterministic. Delivery notes ride the existing writing call; image and TTS requests retain configured providers.
- Before live tests, agree on the exact number of text, image and TTS requests. Offline contract tests require none. Generated-only mode has a continuing image-cost impact, not just an implementation cost.
- Do not restart the worker mid-stage or auto-approve content. New live failures receive RCA before any fix. After resumption the user monitors Telegram.

## Acceptance criteria

1. One authentic-media preference and one Gemini voice preference control both future formats, survive restarts, and are visible in Telegram.
2. Authentic media disabled means no archival planning choice, search, review or acquisition, while code scenes and research remain available.
3. Invalid voice settings are rejected before persistence; existing projects retain their voice and artifacts.
4. Opening, thumbnail headline and eventual title express one honest promise, with only one headline on the thumbnail.
5. The long-form writer introduces representative examples understandably without reinstating essential-claim coverage.
6. Block-specific performance guidance reaches Gemini without changing the words or adding a planning call; listening confirms improvement before broad use.
7. Existing approval gates, budget checks, contrast safeguards, alignment, publication selection and Shorts writing remain operational.

## Implementation record — 15 November 2026

- Added `/authenticmedia` and `/geminivoice` queries/set/reset commands, shared settings display/help, audited runtime persistence, environment defaults and project snapshots. Voice validation uses the documented prebuilt catalog; voice settings are not genre presets. A new shared environment voice overrides the legacy long-form voice variable when present.
- Both media paths remove archival choices from the request schema when disabled, use direct generated requests and guard acquisition/replay paths. Missing flags retain legacy behavior. Contradictory media choices fail immediately, including malformed Shorts outputs that would otherwise trigger an automatic second attempt.
- Long-form direction/writing now include topic-independent audience orientation, an honest opening promise and concrete selective performance guidance. No species-specific instruction or mandatory new clarity gate was introduced.
- Future long-form projects snapshot `opening_composition_policy=subject-safe-v1`. The motion adapter carries `headline_layout=subject_safe`; the renderer uses the approved reserved text side and a narrower headline plate. Publication thumbnails use clean opening art with neutral still framing rather than sampling the video's zoom. Legacy snapshots keep their old layout.
- Publication copy receives the planned opening thumbnail headline in its existing request. No second headline is added to the image and selected-thumbnail/upload plumbing remains unchanged.
- New long-form projects snapshot `conversational-explainer-v2`. Gemini receives a concise stable baseline plus block notes in metadata; legacy profiles and Shorts retain their previous payload form. Audio requests remain per block and approved words remain verbatim. Voice/direction/profile changes affect existing cache/signature inputs.
- Offline verification includes settings durability and reset, both project creation paths, invalid voice rejection, zero archival calls in generated-only mode, immediate policy failure, topic-independent writing prompts, old-profile stability, thumbnail placement/framing and publication headline context. No paid test calls were made.
- Perceptual quality is not certified by these tests. A fresh project still requires normal direction/script/visual/video approvals and listening review. No script, visual plan, voice or thumbnail of `4d8ed95f0067` was replaced.

Deployment activation and final regression results are recorded locally in `output/diagnostics/shared-media-voice-deployment-20261115/`; this directory is ignored by Git.

Verification results:

- Writing/TTS/settings/image/publication regression group: 97 passed.
- Shared media-policy group, including the malformed archival choice regression: 17 passed.
- Cross-format assets/HITL/motion/publication/archival regression group: 86 passed.
- Final thumbnail/motion-wiring/publication-context follow-up: 7 passed. These groups overlap; counts are not a unique-test total.
- New/owned modules passed focused Ruff checks; existing unrelated lint in legacy modules was not broadened into this work.
- Deployment saved authentic media `no` for this bot; Gemini remains the provider and Aoede the effective voice. All 101 SQLite project records were verified unchanged while saving the preference. Worker launcher PID at activation: 24388.
- No paid generation comparison, new video render or project revision was performed. Narrative appeal and vocal performance still need listening/viewing review through a fresh project's normal gates.
