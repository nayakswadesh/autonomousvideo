# Adaptive semantic card layouts

Production integration: 2026-11-05, following approval of the isolated frostbite comparisons.

The `causal/mechanism` and `cutaway/guided` renderers delegate to `rendering/adaptive_semantic_cards.py`. Other treatments retain their rendering paths. Planning schemas, model prompts, reveal anchors, asset resolution, narration and caption timing are unchanged.

Each layout measures all sibling labels and supporting text before drawing any reveal. It chooses shared card dimensions for the scene, preserving consistent sizes throughout animation. Complete words wrap to at most two lines per text slot. The layout prefers available width/height before reducing fonts within explicit readable floors; it raises an error if text still cannot fit, rather than clipping or deleting words.

Causal mechanism cards centre their labels, reserve separate supporting-text columns, derive connector endpoints from card width, and position the fixed mechanism legend above the cards. Guided cutaways use a consistent right-hand callout column, reserve space only for visible graphic assets, and centre each text block vertically. Base-image coordinates and leader lines use the resulting illustration bounds. The guided layout supports one to three callouts, as allowed by the existing scene schema.

The layouts reserve the area below design coordinate y=440 for subtitles. New text records include their owning slot bounds, and each rendered line is checked against those bounds. Production scene preflight exercises the same layouts before full rendering.

Verification: 107 focused tests passed across adaptive cards, semantic diagrams, extended families and treatment variants. The approved offline pilot additionally covered short, mixed and approximately 50%/70% longer synthetic copy with captions on/off. Those synthetic probes bypassed schema character caps solely to test physical layout; this integration does not relax planning/schema limits or promise unlimited text capacity.

For ca1d2309560c, a new immutable review cut replaces the two affected shots using the production renderer. It preserves the original audio stream, subtitle cues, frame boundaries and duration. It is adopted through the existing review-variant mechanism and remains subject to prototype approval.
