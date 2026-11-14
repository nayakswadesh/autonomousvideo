# Shorts message continuity

Implemented 24 October 2026 for new drafts and requested revisions.

The selected hook, first-frame text, narrated explanation, spoken payoff, and publication title
should advance one viewer question. This uses the existing requests and response fields.

- `providers/openai.py`: the writer connects question, clue, interpretation, and answer using
  hook/thesis/narrative_beats/payoff. Qualifications stay near the claims they qualify. Revisions
  and validation repairs protect the explanation and spoken answer when removing secondary facts.
- `providers/asset_planner.py`: image planning receives the approved opening text, thesis, and
  payoff alongside the hook and narration. Imagery establishes unfamiliar subjects concretely
  and preserves the opening promise without suggesting a stronger conclusion.
- `workflow/publication.py`: deterministic title selection prefers the chosen hook. It does not
  append raw brief text or offer unchosen hooks as if they described the approved script. A title
  from the brief remains a fallback when no hook exists.
- `workflow/engine.py`: timing repair context includes thesis and payoff alongside the current
  hook, script, and measured timing.

No extra model calls, response fields, review gates, or CTA/timing policy changes were added.
Writing and repair model routing remains as configured. Existing approved artifacts are not
rewritten by deploying these changes.

Validation covers the writing contract, image-planner handoff, deterministic title selection,
and the existing Shorts workflow. The next human assessment is a new topic through Telegram;
prompt checks do not establish an improvement in retention. Use collected YouTube analytics to
evaluate that after publication.
