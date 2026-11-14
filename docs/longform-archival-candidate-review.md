# Long-form archival candidate review

Implemented 31 October 2026. Text queries, source/licence checks and generated
fallbacks remain unchanged. Production long-form discovery now reuses the Shorts
Luna image verifier with a landscape preview. Shorts retain their existing crop
and request wording.

The existing visual plan supplies the subject, purpose, narration anchor and
opening status. No new planner fields or planning calls are added. A maximum of
three distinct metadata-compatible candidates are visually reviewed per request.
The subject must actually be visible in context. Openings additionally require a
prominent focal subject that remains identifiable at small size. This checks
visible fitness, not scientific authenticity or proof of a narrated event.

Candidate checks and decisions are persisted immediately under
`projects/live/<id>/archival-reviews/vNNN.json`, including the requirement, source,
model and reason. Review-provider usage is captured by the normal stage trace.
Three rejections return to the existing generated fallback. A review-service or
image-decoding failure stops the stage instead of treating unreviewed pixels as
irrelevant. Source metadata still requires context/rights review.

Offline tests cover first-candidate rejection, subsequent acceptance, shortlist
limits, opening prominence, durable reports, missing verifiers, service failure,
and production wiring. The existing Shorts reviewer tests remain passing.
