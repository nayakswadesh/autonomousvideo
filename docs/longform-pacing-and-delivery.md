# Long-form cognitive pacing and Gemini delivery

Implemented 26 October 2026. This is a narrow refinement of the existing story-first
writer and Gemini adapter, not a new agent, workflow stage, or model migration.

## Writing

The existing treatment request scopes fewer explanatory turns developed fully,
without a fixed chapter or idea quota. Each reveal should establish a concrete
observation, explain its mechanism or meaning, and show its significance before
advancing to a new conceptual distinction.

The shared writer/auditor contract refines `newcomer_clarity` and
`narrative_momentum`: avoid stacking unresolved distinctions, retain explanatory
connections, mix concise landing sentences with fuller explanations, and keep
qualifications in proportion. Never omit uncertainty that materially changes a
claim, invent an empirical example, or turn an unresolved result into a positive
conclusion merely to manufacture a reward.

The chapter request uses the existing `delivery_direction` field for concise vocal
performance (energy, selective emphasis, and the concluding thought), not simply an
editorial task such as "explain the evidence". Existing `landing_after` fields and
the exact hook/engagement contracts remain unchanged.

The existing audit treats cognitive density and landing placement as advisory
`narrative_momentum` warnings, not new clarity failures or demands for more claim
coverage. Factual guardrails and essential-content requirements remain intact.

## Narration

New live long-form topics snapshot a `longform_delivery_profile` in their existing
creation settings. The profile contains its name and actual style text, allowing
future defaults to change without silently changing a saved project's delivery.
Gemini uses it only for long-form projects whose saved provider is Gemini.

The style requests an unhurried conversational explanation, varied cadence,
deliberate unfamiliar terms and consequential statements, selective emphasis,
natural sentence endings and a stable narrator identity. It does not demand a
fixed words-per-minute rate, a uniformly slow reading, or theatrical vocal effects.
Approved words, capitalization and punctuation remain verbatim; delivery direction
goes only into `speech_metadata.style`. No inline tags are introduced in this step.

Existing block gaps remain 0.12 seconds (`ordinary`), 0.65 seconds (`idea_landing`)
and 0.9 seconds (`chapter_turn`). This does not remove the natural pauses Gemini
produces inside a block. Models may interpret performance instructions differently;
the next listening review is necessary to judge the actual improvement.

## Identity and compatibility

- Both TTS reservation/cache lookup and actual synthesis receive the same profile.
- The profile's content participates in the long-form voice signature when used;
  the complete Gemini request already participates in its audio-cache key.
- Existing projects with no profile retain their previous payload/signature.
- Shorts ignore this profile, even if one is accidentally present in their settings.
- OpenAI TTS ignores the Gemini profile and retains its existing signature.
- No existing approved script, audio file, video, schedule or approval is rewritten.
- Updated writer prompts affect newly requested drafts; existing approvals are not
  invalidated or automatically regenerated. A future explicit creative revision
  can consume the updated writing instructions.

## Scope unchanged

Research, visual planning, illustration/image generation, measured speech
alignment, rendering algorithms, publication and Telegram approval gates are
unchanged. Existing duration expansion and never-speed-up rules still apply.
No fields were added to the provider's treatment or chapter response schemas.
No model calls were added. Treatment/chapter writing remains `gpt-6.1-sol`, audit
remains `gpt-6-luna`, and speech remains the saved Gemini model/voice (currently
`gemini-3.8-flash-tts` / `Aoede`). Longer actual audio may increase speech usage.

## Verification and next review

Offline tests cover profile persistence/isolation, legacy voice identity, exact
spoken text, actual adapter requests and cache reuse, consistent reservation
payloads, shared writing/audit guidance and non-blocking pacing findings. Existing
landing-gap, measured-duration, captions on/off, Telegram and Shorts tests provide
workflow regression coverage. These checks do not prove better engagement.

The user will initiate a fresh topic through Telegram. Review the treatment and
script as usual, then judge whether the narration is understandable and well
paced in the new video. No existing project comparison or paid test generation
is required by this implementation.

Verification on 26 October: 39 focused delivery/writer tests, 59 current
production-policy tests and 91 broader workflow tests passed (189 total). Two
older visual-planner tests fail before HTTP because the legacy `ChapterVisualDraft`
schema contains `ScreenBlueprint.special_copy.propertyNames`, rejected by the
existing strict-schema validator. That planner/schema path was not changed here.
The current `ChapterVisualSelection` schema uses fixed `SpecialCopySelection`
properties and its production-policy schema tests passed. The legacy failures
were left unchanged rather than expanding this update's scope. All eleven saved
voice signatures in completed project `3d2237d40117` were also verified unchanged.

References:
- https://ai.google.dev/gemini-api/docs/speech-generation
- https://developers.openai.com/api/docs/guides/prompting
