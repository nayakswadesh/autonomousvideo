# Long-form: story direction and whole-story writing

Status: implementation integrated on 14 November 2026; new offline regression suite passed (89 tests). The new default writes one complete story after story-direction approval, with a separate existing audit. No live model calls or existing project revisions were run for this implementation. Live script-quality proof remains pending on a new topic or an explicitly requested fresh replan.

Implementation note: saved contracts use a minimal serialization marker (`story_contract_version=3`) to distinguish whole-story inputs from old approved chapter-writing inputs. This is not an opt-in product flow. Future live topics and explicit fresh structure/research replans use the new default; old approvals are not rewritten. New code lives primarily in `providers/whole_story.py`, with provider dispatch, domain, workflow and Telegram integration. `STUDIO_LONGFORM_SCRIPT_MAX_OUTPUT_TOKENS` defaults to 20,000 independently of other stages.

### Implementation verification

**Semantic claim-dependency follow-up (14 November 2026):** Removed the unconditional nonempty-claim prerequisite from semantic-input validation. Approved speech, family/treatment, visible copy, graphic safety and existing reference/motion checks remain enforced. All 58 semantic/closing tests passed, including the complete uncited-close handoff through input validation, alignment and motion compilation. The actual cached `ch3-beat5` response also passed a read-only replay without provider calls. The worker was reloaded and `4d8ed95f0067` resumed with chapters 1 and 2 retained; only the obsolete rejection marker for the validated closing response was cleared after backup. Evidence: `projects/live/4d8ed95f0067/artifacts/v001-semantic-claims-recovery-3887b3de/recovery.json`.

**Community-close provenance follow-up (14 November 2026):** Motion validation now recognizes an approved, uncited `editorial_close/community_close` by beat identity and matching narration references. It permits empty claims for that timing scaffold and its compiled community-close scene; factual blocks/beats, other treatments, mismatched identities and unknown claim IDs retain their existing checks. All 50 motion/provenance/closing regressions passed. The saved measured-speech preflight for `4d8ed95f0067` passed across all chapters, the idle worker was reloaded, and the project was queued to resume with all 10 voice and alignment blocks retained. No provider call was made by the recovery. Evidence: `projects/live/4d8ed95f0067/artifacts/v001-close-provenance-recovery-7f114cd3/recovery.json`.

**Frame-timing follow-up (14 November 2026):** Whole-story chapter durations are now apportioned as integer frames, with deterministic remainder distribution, in both provisional direction assembly and narration-weighted script assembly. Chapter and visual-beat durations share the same frame grid; the existing strict validator is unchanged. All 34 frame/writing regressions passed, including complete multi-chapter visual-plan materialization at 24 and 30 fps. Project `4d8ed95f0067` was locally normalized to 1,457 / 2,318 / 1,265 frames (5,040 total at 24 fps). Recovery reused its six saved planning responses and previously accepted Commons selections, with zero new OpenAI calls and unchanged approved speech. It reached visual-plan approval; Telegram recorded delivery receipts and the idle worker was reloaded. Evidence: `projects/live/4d8ed95f0067/artifacts/v001-frame-timing-recovery-6794b534/recovery.json`.

**Comment-invitation follow-up (14 November 2026):** Project `4d8ed95f0067` returned a question without a spoken comments destination. The new direction request now names `engagement_ending.comment_question` explicitly and its long-form-only schema field describes the complete question plus invitation; the validator remains unchanged. Regression coverage checks both the prompt/schema instructions and rejection/acceptance of incomplete/complete invitations. All 68 writing/default/approval tests passed. With user authorization, the saved question was appended with “Tell us in the comments.” and the complete saved direction was revalidated locally, preserving all other generated fields and the original provider receipt. No new model request or approval was made. The project reached the existing treatment approval gate, Telegram delivery receipts were recorded, and the worker was reloaded. Recovery evidence: `projects/live/4d8ed95f0067/artifacts/v001-comment-invitation-recovery-711173d3/recovery.json`.

- 89 newly added whole-story tests passed across writing, token-budget isolation, downstream provenance, defaults/replans and approval requirements.
- 19 separate Shorts isolation/research tests passed. A broader compatibility run passed 231 tests; its two obsolete fresh-replan assertions were updated to the new contract and both passed on rerun. Subsequent focused compatibility testing also passed after correcting a test's JSON-newline comparison.
- Two historical visual-planner tests still fail in the legacy planner route because its `ScreenBlueprint.special_copy` schema emits unsupported `propertyNames`: `test_openai_longform_visual_planner_uses_background_structured_contract` and `test_openai_longform_visual_planner_repairs_only_invalid_spoken_beats` in `tests/test_longform_live.py`. They were excluded from the broader follow-up run, not silently marked passing or used to justify changing an unrelated planner request. The new whole-story and current speech-first planning contracts have separate coverage.
- The review additionally closed inherited retry defaults on fresh replans, preserved new approval comments as explicit requirements, included the approved progression in the audit, removed generated research requirements from writer/audit inputs, and checked opening prefixes without destructive sentence splitting.
- Ordinary continuation or script-only revision of an older approved direction retains that saved contract. A fresh research/structure replan explicitly adopts the new one. This protects existing approvals rather than migrating old projects. Within the new contract, all initial and revised scripts use the same whole-story writer.
- No .env secrets were read into reports, no .env values were changed, and no paid generation or live project restart was performed. Worker reload only deploys the code; it does not approve a gate.

This is the consolidated proposal from the November storytelling review. Where older roadmap documents prescribe chapter-by-chapter writing, mandatory essential-claim coverage, or evidence-led chapter construction, this proposal replaces those instructions for future projects and explicit replans once approved and implemented. It does not silently alter an approved project.

## 1. Decision and intended experience

Keep two human decisions: approve a story direction, then approve the complete spoken script. Replace chapter-by-chapter composition with one model request that writes the entire story. Research supplies reliable material and factual boundaries; it does not specify a list of findings that must be spoken.

Proposed flow:

```text
Topic and audience
  -> research questions and evidence gathering
  -> propose a viewing experience, opening, progression and resolution
  -> STORY DIRECTION APPROVAL (existing treatment gate)
  -> ONE whole-story writing request
  -> deterministic assembly and one existing whole-script audit
  -> SCRIPT APPROVAL
  -> existing visual planning, assets, speech, rendering and publication
```

The writer produces one connected story, with chapter and narration-block boundaries inside the same response for production. One writing request does not mean one large TTS request or one uninterrupted rendered scene.

Success means a newcomer understands why to watch, follows the explanation without retaining unnecessary detail, experiences meaningful development, and receives a satisfying resolution. Neither a new prompt nor a single request guarantees retention; human review and subsequent audience analytics remain necessary.

## 2. Current experience versus proposed experience

| Area | Current implemented behavior | Proposed behavior |
| --- | --- | --- |
| Research | Long-form research planning proposes candidate story questions; gathered evidence becomes claims and sources. | Retain research and source verification. Candidate questions are useful starting material, not an exhaustive list of permissible editorial framings. |
| Story choice | Treatment must select a research question and match its wording through a normalized equality check. | Treatment can refine the framing or use a different supported angle within the user's topic. Record why it is worth watching and any material factual limitation. |
| Structure | Treatment specifies chapters, individual questions, reveals, transitions, exact duration allocations, evidence and essential claims. | Approve a narrative progression and meaningful sections. Chapters serve that progression; no prescribed count, repeated question pattern, or evidence-per-chapter agenda. |
| Writing | A separate request writes each chapter with prior text, upcoming outlines and a chapter-specific evidence list. | One request sees the complete direction and research material and composes the complete spoken story. |
| Editorial freedom | Supporting evidence can be omitted, but designated essential claims must appear in their assigned chapter. | Select what advances this particular story. No research finding is mandatory merely because it was labelled essential earlier. Explicit user requirements remain binding. |
| Pacing | Existing prompts request landings and varied rhythm, but dense claim obligations compete with those instructions. | Develop consequential ideas, vary sentence rhythm, permit useful callbacks, and cut secondary detail before compressing explanations. Retain existing delivery and landing cues. |
| Audit | Factual integrity and essential-claim coverage can block; storytelling dimensions are largely advisory. | Check factual assertions actually made, materially misleading omissions, the approved promise and explicit user requirements. No unused-claim coverage check. Editorial concerns remain reviewable findings, not a formula imposed on every script. |
| Production | Approved chapter/block text drives visual planning and block-based TTS. | Keep that handoff. Studio derives structural metadata without rewriting speech. |

The frog project already uses the current story-first contract, so this is not simply enabling an existing option. Its five essential claims include multiple observations and qualifications. The script introduces numerous development-stage numbers, then experimental interventions and recurring limitations. Scientific relevance has too often become a reason to include information rather than a reason to select it.

## 3. Editorial principles, without a mandatory formula

Replace the accumulated writing prescriptions with a short prioritized brief shared by treatment, writer and auditor:

1. Choose an experience worth following and a clear audience promise.
2. Make each passage develop the preceding one and motivate what comes next.
3. Control new-information load: establish a concrete idea, explain what matters, and let it settle before adding another demanding relationship.
4. Vary delivery with purpose. Development, selective emphasis and moments of resolution should not all have the same intensity.
5. Deliver a satisfying ending that fulfills the promise. A twist, recap, cliffhanger or spoken question is not compulsory.

These are editorial priorities, not five required story sections. Do not turn them into idea quotas, mandatory questions, fixed reward intervals, or a scored retention validator. A central tension can be helpful, but a transformation or explanation need not manufacture a conflict. An observation can open a story, but a person, event, consequence or demonstration may be more compelling. Repetition that gains meaning or helps comprehension is permissible; repetition without purpose can be noted for review.

Factual responsibility remains separate: do not invent empirical events, quotations, consequential mechanisms or precise measurements. Questions, transitions, ordinary connective language, explicitly illustrative analogies and clearly framed hypotheticals need no claim ID per sentence. Material uncertainty must survive where omitting it changes the meaning; it need not be recited after every passage.

## 4. Five useful viewing experiences

These are examples of editorial reasoning, not new workflow agents or a hard enum that limits every future topic. A story can combine approaches if it retains one coherent thread. The treatment should explain its choice briefly, not generate five alternative full structures.

### A. Transformation — follow something changing

- Audience appeal: seeing how a familiar or surprising starting state becomes something very different.
- Suitable subjects: metamorphosis, stellar evolution, landscape change, industrial conversion, recovery of an ecosystem.
- Organizing thread: the same subject remains recognizable as its condition changes. Explain mechanisms when a visible change makes them useful.
- Possible progression: establish the starting state; encounter a consequential change; explain what enables it; follow its consequences; reach an ending that makes the starting state newly meaningful. This is illustrative, not compulsory scaffolding.
- Frog example: follow a tadpole developing adult structures while larval structures remain; use the mixed body to introduce overlapping remodeling; explain how hormonal signals and different tissue responses help coordinate it.
- Avoid: a stage-number catalogue, treating every body system as equally important, implying all changes happen in one universal order across species, or inventing the experiences of an individual animal.
- Good ending: the viewer understands the transformation as a connected process rather than recalling a list of stages.

### B. Investigation — work through a genuine puzzle

- Audience appeal: wanting to know what explains something that does not initially make sense.
- Suitable subjects: an anomalous measurement, an astronomical inference, a contested explanation, reconstructing an event.
- Organizing thread: observations change which explanations remain plausible. Evidence enters because it answers a live question.
- Possible progression: concrete puzzle; a useful clue; a candidate explanation; a complication or test; the best-supported answer and any consequential remaining uncertainty.
- Example: how astronomers estimate a neutron star's mass without putting it on a scale. The measurements are useful because they help solve that problem, not because the research collected them.
- Avoid: withholding basic context, pretending a settled question is unresolved, artificial suspects, presenting rejected explanations as equally supported, or making every paragraph another tease.
- Good ending: explain how the conclusion follows, even when the honest outcome is narrower than the initial possibilities.

### C. Person or pursuit — follow an objective and its obstacles

- Audience appeal: understanding what someone was trying to do, why it was difficult, and what their choices changed.
- Suitable subjects: a scientific investigation, engineering effort, expedition or documented discovery.
- Organizing thread: objective, obstacles, decisions, consequences. Background appears when needed to understand an action.
- Example: Curie's attempt to understand why an ore was more active than its known contents could explain. Measurement and separation become actions in a pursuit rather than disconnected contributions.
- Avoid: a birth-to-death résumé, invented dialogue or private thoughts, a lone-genius account that erases collaborators, or forcing a human protagonist into a topic that works better otherwise.
- Good ending: the pursuit's result and its significance, including limits that materially affect that significance.

### D. Consequence — follow what happens next

- Audience appeal: discovering what an event or change sets in motion, and why that matters.
- Suitable subjects: the Sun's eventual evolution, a changed ecosystem, a physical disruption, a technology's downstream effects.
- Organizing thread: an intelligible chain of consequences. Distinguish supported causation from chronology, conditional scenarios and uncertainty.
- Example: follow changes as the Sun exhausts core hydrogen, explaining each development when it becomes necessary to understand what follows. Treat uncertain planetary outcomes explicitly as uncertain.
- Avoid: unsupported domino effects, escalating catastrophe solely for drama, or replacing explanation with a list of future predictions.
- Good ending: the viewer sees the larger consequence and understands the links that produce it.

### E. Explanation or demonstration — make a difficult idea intuitive

- Audience appeal: finally understanding something that looked puzzling or complicated.
- Suitable subjects: a mechanism, everyday phenomenon, scale relationship, counterintuitive behavior or hidden structure.
- Organizing thread: one concrete example or demonstration accumulates explanatory meaning. Use analogies with clear limits.
- Example: explain a plant's folding response by following what changes after a touch, introducing pressure and cell behavior only when they help explain the motion.
- Avoid: beginning with definitions, assembling all possible related facts, explaining an analogy more than the phenomenon, or assuming every topic needs a mystery.
- Good ending: the viewer can explain the phenomenon in ordinary language, with a more useful mental model than they began with.

## 5. New story-direction contract

Use the existing treatment request and approval gate. The user should see:

- What makes the topic worth watching and what understanding is promised.
- The chosen narrative thread, in ordinary prose, with a brief rationale.
- A concrete opening situation and how its first few sentences develop it.
- A connected progression of sections and why each development matters.
- The intended resolution.
- Only factual boundaries that materially affect the proposed story, plus any explicit user requirements.

Retain useful existing fields where their meaning fits. Change misleading ones rather than retaining an old requirement behind a new label: for example, a mandatory `central_tension` must allow a narrative thread without forced conflict; a per-chapter `question` must not force a spoken question. A chapter `reveal` is an intended change in understanding, not a list of facts to include.

Do not request mandatory chapter evidence assignments, essential-claim lists or exact model-generated chapter durations. Keep the full research ledger available at story level. Any chapter/block source associations needed for traceability should describe what the final script actually uses, not what the treatment obliges it to cover.

Research candidate questions may be refined without exact string matching. The proposed premise must still be supportable. If research cannot sustain the chosen promise, report that issue rather than writing a fictional scientific answer.

Approval commits the topic, promise, progression, intended resolution and explicit user requirements. It does not ordinarily lock every sentence. The script may improve wording and transitions within those commitments. If the user explicitly approves exact wording, preserve it. A materially different promise or resolution returns to story-direction review rather than silently replacing the approved decision.

## 6. One-call complete-script contract

### Input

- The complete approved story direction and proposed section sequence.
- A concise research catalog with available supported findings and material limitations, identified once at story level.
- Audience, feedback and explicit user requirements.
- The short editorial brief and separate factual safeguards.
- Existing overall target/ceiling policy, current closing-action contract, and allowed delivery/landing cues.

Do not send prior-chapter text, upcoming-chapter previews, previous endings, chapter-specific evidence restrictions or separate chapter-handoff instructions. The whole story is being composed in this request.

### Output

One structured complete-script response, containing the final opening sentence and ordered sections with ordered narration blocks. Each block contains spoken text and the existing delivery/landing cues; optional factual links refer to the story-level catalog. Chapter headings and delivery metadata are not spoken prose.

Sections can retain the approved treatment IDs for a stable downstream handoff. The writer composes all their text together; this is not independent chapter generation hidden inside one request. Minor phrasing changes are normal. Material changes to the approved progression are surfaced for review. Chapters are not required to have equal lengths or identical block counts.

Remove the fixed 2–8 blocks per chapter from this new response contract. Blocks follow natural thought boundaries and later TTS request constraints, not a story-density quota. Necessary technical text-size limits must reflect the current provider's accepted input constraints and be documented as transport constraints, not editorial objectives. Do not introduce arbitrarily short blocks or add pauses after every sentence.

### Deterministic assembly

Studio, not another creative call, assigns or validates stable IDs and ordering; assembles the exact spoken text; calculates duration estimates; and fills the existing `LongFormSpec -> chapters -> NarrationBlock` shape. It derives chapter evidence as the union of valid block associations where available, and source IDs through the catalog. Empty associations on narrative connective language are valid and do not demand invented claims.

No fuzzy paragraph matching, punctuation-based reconstruction, post-writing paraphrase, or newly generated transitions are needed. Preserve the writer's returned text exactly through assembly. Validate identifiers/references and preserve the final script's opening as the single source of truth for downstream opening/title/thumbnail work. Synchronize internal hook metadata before approval; do not apply the old treatment-sentence equality rule to an opening that was approved as an intention rather than exact copy.

Retain the overall 210-second preference and 600-second ceiling unless separately changed. Timing is calculated internally, not displayed as a new routine spoken-runtime review field. Do not force the model to make estimated chapter durations sum exactly to 210 seconds. Code can distribute provisional production durations by returned text/pace and the approved runtime, then use existing measured-audio retiming. Preserve meaningful landing space. A short but complete story should generate a review warning rather than compulsory padding to satisfy `minimum_speech`; substantial deviation from an explicit duration request is surfaced for the user. The ceiling and existing runtime approval behavior remain.

TTS remains independently checkpointed and block-based. Gemini/Aoede, alignment, captions, music ducking and rendering retain their current behavior. Writing the entire story in one call must not combine all narration into one long speech-generation request.

## 7. Evidence for a single request and output allowance

Offline evidence: [whole-story-writing-usage-20261114.json](evidence/whole-story-writing-usage-20261114.json). Reproduce with `scripts/inspect_longform_story_writing_usage.py`; this reads saved files only.

| Project and saved version | Final stored words | Chapters | Writing input tokens, summed | Writing output tokens, summed | Included reasoning tokens | Separate audit output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Frog `4b6d143e0d39` v1 | 602 | 2 | 9,614 | 2,045 | 604 | 1,102 |
| `ca1d2309560c` v1 | 779 | 3 | 14,841 | 2,457 | 577 | 842 |
| Curie `22555d2d95c6` v2 | 536 | 2 | 7,475 | 1,558 | 311 | 845 |

Method: current-version saved script-stage response artifacts; response IDs deduplicated; chapter-script outputs classified separately from audit outputs. These totals are receipt observations, not a bill or an estimate of the new one-call request. Cached receipts are retained as evidence rather than treated as fresh charges. Current stored word counts can differ from the original generated receipt after local revisions. Four other retained long-form projects lack matching current-version script-stage receipts in this inspection; their unavailable usage is recorded as null, not zero.

The current client already requests up to 20,000 output tokens per request, through shared `Settings.max_output_tokens`. The largest observed aggregate chapter-writing output above is 2,457 tokens: 20,000 is about 8.1 times that amount. This is substantial headroom for one complete script at current project lengths. One-call reasoning/format overhead can differ; these numbers do not prove an upper bound.

Recommendation: start with a dedicated long-form whole-script allowance of 20,000, configurable separately (proposed `STUDIO_LONGFORM_SCRIPT_MAX_OUTPUT_TOKENS`). Preserve existing limits for visual planning, audit, research and Shorts. Do not increase every stage to solve a writing-only concern. If a later run actually needs more, choose a larger supported script-stage allowance from evidence; do not silently retry, truncate, or fall back to chapter writing. No claim about a particular model's maximum output capacity is inferred from its name.

OpenAI's `max_output_tokens` includes reasoning as well as visible output, so both must be budgeted: [Responses API create reference](https://developers.openai.com/api/reference/resources/responses/methods/create). A maximum is an allowance, not a target script length or a prediction of actual usage. One whole-story request plus the existing audit replaces N chapter requests plus that audit. Fewer repeated instructions may reduce input use, but latency, cost and coherence improvements need measurement rather than a promise.

An incomplete whole-story response is saved as a failure with usage, response ID and reason. Keep the zero creative-repair policy. Do not concatenate an incomplete script with an automatic continuation or approve a partial result. Losing chapter-writing checkpoints is the principal operational tradeoff; later production checkpoints remain.

## 8. Audit and factual traceability

Keep the existing single whole-script audit; do not add an attribution-only or retention-scoring call. Narrow its contract in the same change as the writer:

- Compare factual assertions actually made with the research catalog. Valid IDs alone do not establish that a sentence is supported.
- Flag invented consequential facts, contradictions, materially misleading omissions and uncertainty whose loss changes the meaning.
- Check the agreed promise, explicit user requirements and coherent ending. A changed promise is different from leaving an unused research finding out.
- Treat cognitive density, unhelpful repetition, weak opening development, flat rhythm and unnecessary background as concrete editorial observations for human review, not automatic rewrite loops or mandatory dramatic devices.
- Remove mandatory essential-claim coverage from both deterministic and LLM checks. Do not reproduce it under a renamed set of required narrative facts.
- Preserve valid provenance references for assertions used, but permit blocks with no claim IDs. Check missing support by meaning in the existing audit, not by requiring every block to carry an ID.

Research is not discarded or treated as license for fabrication. The shift is from requiring coverage of researched claims to checking the truthfulness of the story the writer selected. Ordinary storytelling language needs no empirical reference; new material factual assertions that lack support are surfaced for review or further research, not silently accepted as creative freedom.

## 9. Exact change surfaces

| Location | Required work |
| --- | --- |
| `src/autonomous_studio/providers/longform.py` — research planning | Remove any implication that candidate questions exhaust permissible story framings. Preserve research tools, catalog/source conversion and contrary evidence. No extra research call. |
| Same file — treatment drafts, `develop_treatment`, `treatment_spec` | Replace evidence-led chapter obligations with the story-direction contract. Remove required essential arrays, exact candidate-question equality, per-chapter source assignment prerequisites and model-authored exact time allocations. Keep explicit user decisions and factual feasibility. |
| Same file — `script_editorial_contract`, story rules, `chapter_handoff_contract` | Replace overlapping prescriptions with one prioritized editorial brief plus factual safeguards. Do not pass chapter-handoff templates to the whole-story writer. |
| Same file — `_chapter_script`, `ChapterScriptDraft`, `write_script` | Replace the active per-chapter generation loop with one complete-script request and deterministic assembly. Remove chapter repair targeting from this new writing path; preserve zero repairs and existing provider diagnostics. Update mock behavior as well. |
| Same file — `continuity_report`, `_audit` | Remove essential coverage and chapter-specific citation restrictions. Relax the inherited short-script padding failure to review guidance. Preserve meaningful factual checks, runtime ceiling, explicit approved wording where applicable, and closing-action order. Keep editorial warnings advisory. |
| `src/autonomous_studio/domain/models.py` | Update treatment/script response models and story-design semantics. Remove active `essential_claim_ids` requirements, subset/source coverage rules that enforce research coverage, and forced question/tension fields. Preserve stable chapter/block identities, referential integrity, final script and production invariants. |
| `src/autonomous_studio/providers/contracts.py` | Keep `develop_treatment`/`write_script` service boundaries where practical. Reflect the complete-script draft/assembly contract in types and test doubles. |
| `src/autonomous_studio/workflow/engine.py` | Update treatment/script persistence, review text, duration assignment and restart/revision entry points. Ensure normal generation, treatment restart, script revision and failure recovery all use the same whole-story writer. Record one writing receipt plus audit and preserve human gates. |
| `src/autonomous_studio/hitl/adapters.py` | Present story direction and progression instead of essential-claim lists. Keep existing approval controls; no auto-approval. Do not expose token budgets or routine estimated spoken runtime as story content. |
| `src/autonomous_studio/config.py`, `providers/openai.py` | Add a stage-scoped writing output allowance/request override, include it in cache identity and diagnostics, and leave other request limits unchanged. Preserve model routing unless the user selects otherwise before implementation. |
| `providers/longform_visuals.py`, `domain/motion.py`, `workflow/motion_planning.py` | Review evidence fallbacks for genuinely uncited narration. Derive provenance from used speech/block data where available; do not attach every chapter claim to a narrative beat or reintroduce research-coverage requirements. Do not change visual treatment selection or require written sources to choose visuals. |
| Production audio/rendering/publication consumers | Verify that IDs, text, duration fields, landing cues, closing contract and research catalog remain usable. No planned TTS model, voice, renderer or publication redesign. Description source credits still work from the existing catalog/used associations. |
| Existing story/opening/narrative/foundation/live tests and docs | Replace tests that assert old obligations, add whole-story and downstream contract coverage, and mark overlapping roadmap sections superseded. Preserve Shorts tests and current approval/checkpoint behavior. |

The shared HTTP/client code needs only a scoped output-budget facility; it must not change Shorts prompts, research behavior, word limits, model routing, repair behavior or creative response shapes.

## 10. Removal checklist: prevent the previous approach leaking back

Implementation is not complete until all active new-generation and explicit-replan paths pass these checks:

- No mandatory essential-claim output or persisted model requirement for the new writer.
- No deterministic or LLM requirement to narrate all selected/assigned claims.
- No research-candidate exact-text lock on the treatment's central question.
- No chapter-restricted claim whitelist; factual references use the full valid research catalog.
- No mandatory chapter question, artificial conflict, or identical mini-story pattern in every section.
- No repeated prior/upcoming/previous-ending prompts, chapter-generation loop, or silent fallback to it after failure.
- No generic 2–8 block quota or exact per-chapter token/word allocation used to shape the story.
- No requirement that the model make chapter durations sum precisely to the target, and no automatic padding to satisfy a minimum.
- No global prompt accumulation that duplicates or contradicts the new editorial brief in writer, treatment or audit.
- No hidden rewrite in assembly, TTS, semantic planning or motion planning.
- No approved-project mutation simply because the new worker starts.

Keep read support for saved artifacts only as necessary to open approved work. This is not a second opt-in production engine or a migration project. Future topics and user-requested fresh replans use the new default; existing approvals and completed media are left intact. If a minimal format marker is needed to distinguish saved contracts, it is serialization metadata, not another product workflow.

## 11. Implementation sequence and proof

### Phase A — change the contracts together

Implement the new treatment, complete-script schema, shared editorial/factual brief and revised audit requirements as one coherent change. Remove the old obligations from domain validation and presentation at the same time; do not deploy a new writer against old validators. Add stage-scoped token configuration and update mocks.

Outcome: offline fixtures can create a story direction without essential claims, write it through one stubbed provider call, audit it without unused-claim failures and produce a valid production spec.

### Phase B — connect the existing workflow

Replace the writer loop and connect deterministic assembly, state persistence, artifact/usage reporting, durations, review displays and explicit revision/restart paths. Verify downstream provenance fallbacks, TTS blocks, final-shot fields and script locks. Keep all human approval stages and zero creative repairs.

Outcome: a complete script reaches the existing script gate with unchanged spoken text and production-ready chapters/blocks; no assets are generated during this proof.

### Phase C — regression and user-reviewed writing proof

Required focused tests:

1. Several approved sections result in exactly one writing call and one existing audit call, without chapter continuation calls.
2. Well-supported but unused research and empty narrative-block claim lists do not fail. Invented IDs still fail; materially unsupported assertions remain audit findings.
3. The writer may use a relevant research item outside a treatment section's former evidence assignment.
4. A supported refinement of a research question succeeds; an explicitly user-locked line remains protected.
5. One-section and several-section scripts preserve order, stable identities and global continuity without equal block counts or artificial questions.
6. Assembly preserves text exactly, including punctuation; hook metadata and the approved script agree.
7. Landing/delivery cues, comments/like/share/subscribe order and response-choice anchors remain usable. Captions on/off and TTS block preparation still consume the same approved words.
8. Stage-specific output allowance affects the complete-script call only; incomplete output stops with evidence and does not spawn a continuation or chapter fallback.
9. Short, complete stories reach human review with a duration warning rather than being padded; overall ceiling enforcement remains.
10. Fresh and replan/revision paths use the same writer; existing approved projects are not automatically rewritten.
11. Shorts prompts, routing, request payloads and existing behavior remain unchanged.

After tests, generate a script-only proof on a user-selected topic. Reusing frog research is a useful way to isolate writing changes, but do not restart the completed frog project without explicit authorization. Review the complete opening, information load, connective explanations, rhythm and ending. Test more than one of the five experiences before calling the design broadly successful; do not impose five live paid experiments as a prerequisite without agreement.

Outcome: the user approves the writing approach before paying for new TTS/images/rendering. Subsequent production uses the usual gates. No automatic promotion based on an invented retention score.

## 12. Decisions before execution

- Confirm model choices for changed calls, per the standing preference. Proposed continuation of current roles: Luna for research/audit, Sol for treatment and whole-story writing. No live call has been authorized or run by this document.
- Confirm the consolidated contract and first script-only topic. A whole-story writing request replaces the chapter-writing requests; it is not an extra story agent.
- Retain a generous 20,000-token script-stage allowance initially based on measured receipts; agree any higher value if desired. Do not promise a higher limit alone makes a better story.

Remaining risks: one-call generation can still be dense or repetitive; research can bias the chosen angle; structured output can fail; a failed whole-script generation loses the chapter checkpoints formerly available. Mitigate through a concise contract, exact saved inputs/outputs and usage, one whole-story audit, human review and existing zero-repair behavior. Do not address these risks by restoring chapter evidence quotas or adding more autonomous rewriting stages.

Further reading used in this review: [YouTube on matching the opening to the title/thumbnail promise and measuring retention](https://support.google.com/youtube/answer/16559650?hl=en), and [the coherence principle in multimedia learning](https://www.cambridge.org/core/books/abs/multimedia-learning/coherence-principle/4E80B70CB76E2166B76E5653EBDE7D3E). These inform editorial judgment; they do not establish one universal YouTube story template or guarantee retention.
