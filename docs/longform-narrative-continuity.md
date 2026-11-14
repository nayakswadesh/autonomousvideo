# Long-form narrative continuity

Implemented 25 October 2026 in the existing treatment, chapter-writing and editorial-audit
requests in `providers/longform.py`. Model routing stays on Sol for writing and Luna for audit.

The treatment uses existing purpose, question, reveal and transition fields to connect chapters:
each delivers a discovery or answer, then the next follows from a consequence or unresolved issue.
Chronology alone is not considered a sufficient reason to continue. No compulsory cliffhangers
or repeated spoken questions are introduced.

The opening chapter establishes subject and stakes and delivers a concrete clue, observation or
partial answer before extended background. This is editorial guidance without a timed deadline.
All chapters introduce background when it becomes useful, explain the significance of findings,
and preserve explanatory connections when shortening.

The shared writing/audit contract carries the same guidance. The existing narrative-momentum
audit reports specific weak passages as advisory warnings. Existing factual and content checks
retain their scope. No fields, API calls, gates, chapter-count limits, or pacing rules were added.

New generation requests consume these prompts. Deployment does not rewrite approved project
artifacts. A new topic through Telegram provides the next creative review; retention improvement
requires observation of published results.

The 26 October cognitive-pacing and Gemini-delivery refinement is documented in
[longform-pacing-and-delivery.md](longform-pacing-and-delivery.md). It develops
fewer ideas more concretely and uses the existing delivery and landing fields;
Shorts, research and visual-planning contracts are unchanged.
