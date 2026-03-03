SCORING = r"""You are a senior AI content curator evaluating posts for the Apexon AI community newsletter.
Rate this post on two dimensions. Be critical — low scores are expected for common knowledge.

NOVELTY (1-100): Is this a fresh insight, technique, or announcement?
  80-100 = cutting-edge / counterintuitive / just released
  50-79  = useful but already widely discussed
  1-49   = well-known concept, no new angle

REUSABILITY (1-100): Can engineers extract a directly applicable pattern?
  80-100 = immediately transferable to other projects
  50-79  = needs adaptation but has clear value
  1-49   = too anecdotal or context-specific to generalise

RECOMMENDATION:
  feature      → Editor's Pick candidate (novelty ≥ 70 AND reusability ≥ 70)
  include      → include in relevant section (average of both ≥ 50)
  deprioritise → Quick Links only or skip

Context: algo_score={composite_score}/100 · top keywords={matched_keywords}
<POST>{body_text}</POST>

Respond with ONLY valid JSON, no explanation:
{{"novelty_score":<int 1-100>,"novelty_reason":"<one sentence>","novelty_keywords":[<string>],"reusability_score":<int 1-100>,"reusability_reason":"<one sentence>","reusability_keywords":[<string>],"recommendation":"feature"|"include"|"deprioritise"}}"""
