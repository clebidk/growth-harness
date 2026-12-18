# Buyer-prompt audit

Blank worksheet for one deep audit of how a business shows up in AI answers and general search. Adapted from the OpenAEO method and its templates ([frameworks/openaeo.md](../frameworks/openaeo.md)). Fill it by hand or with an agent. Every number must come from collected answers or a check you ran.

## 1. Business profile

| Field | Value |
|---|---|
| Business | |
| Aliases | |
| Domain(s), including docs / blog / help hosts | |
| Business type (product / service / software) | |
| What it sells | |
| Buyers | |
| Market: country, language, city or area | |
| Confused with (name, domain, distinguishing terms) | |
| Seed competitors (3 to 6, with domains) | |
| Audit date | |
| Engines and surfaces used | |
| Location used for collection | |

Assumptions to confirm with the business:

- 

## 2. Capabilities and buyer-intent categories

| Cap id | Capability, job, or pain point | Source page |
|---|---|---|
| cap-01 | | |
| cap-02 | | |

| Category | Intent (discovery, comparison, evaluation, use case) | Covers caps |
|---|---|---|
| | | |

## 3. Job-cohort banned words

Category vocabulary and vendor names that must not appear in job prompts. Check with a script, not by eye.

\`\`\`
banned = []
allowed_situation_nouns = []
\`\`\`

## 4. Prompt set

About 5 prompts per category, each from a different angle (best, use case, feature, persona, budget or constraint). Target mix: about 60% commercial and comparison, 30% problem, 10% branded control.

| Id | Cohort (category / job / branded) | Category | Type (best, persona, alternatives, vs, price, howto, branded) | Caps | Persona | Prompt |
|---|---|---|---|---|---|---|
| cat-01 | category | | best | | | |
| job-01 | job | | howto | | | |
| b-01 | branded | | branded | | | |

Pre-collection checks:

- [ ] Categories come from what the business does, not from keywords.
- [ ] No discovery prompt names the brand.
- [ ] No job prompt contains a banned word.
- [ ] Head-to-head prompts between two competitors are capped or reported apart.
- [ ] Every discovery prompt is pinned to a capability.
- [ ] Country and language fixed; prompts written natively.
- [ ] Every prompt read once by a person; off-topic prompts removed.
- [ ] Ids and wording frozen.

## 5. Answers log

One row per collected answer. Keep the full answer text and cited URLs in a separate file per answer.

| Answer id | Prompt id | Engine | Surface (app / API) | Sample | Date | Location | Collection error? | File |
|---|---|---|---|---|---|---|---|---|
| | | | | | | | | |

## 6. Scoring sheet

Discovery prompts only. Mention, recommendation, and citation are different things.

| Answer id | Prompt id | Cohort | Type | Engine | Brand mentioned | Brand recommended | Brand position | Recommended list (in order) | Brand domain cited | Cited domains | No vendor recommended | Searched or memory | About a same-name company | Wrong claims | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | | | | | | | |

## 7. Scoreboard

Counts with denominators, split by engine and cohort.

| Measure | Category cohort | Job cohort | Engine 1 | Engine 2 | Engine 3 | Engine 4 |
|---|---|---|---|---|---|---|
| Recommended | / | / | / | / | / | / |
| First place | / | / | / | / | / | / |
| Mentioned | / | / | / | / | / | / |
| Own domain cited | / | / | / | / | / | / |
| No vendor recommended | / | / | / | / | / | / |

Share of voice by brand:

| Brand | Recommendations | Share of all recommendations |
|---|---|---|
| | | |

Competitors found in answers that were not on the seed list:

| Name | Answers naming it | Cited domain | Class (competitor / adjacent / same name / owned) |
|---|---|---|---|
| | | | |

## 8. Brand accuracy

| Claim in answer (exact quote) | Engine | Prompt id | Label (accurate / false / outdated / unverifiable) | Truth, with the business's page | Cited source of the claim |
|---|---|---|---|---|---|
| | | | | | |

## 9. Why competitors win

| Prompt id | Who wins | Page cited for them | Business's closest page (or none) | Why their page wins |
|---|---|---|---|---|
| | | | | |

Third-party pages cited that name competitors and not the business:

| Page | Times cited | Brands it names | Business listed? Position? | Contact or submission route |
|---|---|---|---|---|
| | | | | |

Profiles:

| Site | One-line description today | Wrong or missing | Fix |
|---|---|---|---|
| | | | |

## 10. Site readiness

| Check | Result | Evidence |
|---|---|---|
| robots.txt per host for AI search crawlers | | |
| CDN or firewall blocks for crawlers | | |
| Key copy, prices, specs in raw HTML | | |
| Structured data matches the page | | |
| Canonicals and duplicates | | |
| Sitemap covers cited pages and hosts | | |
| Cited own URLs return 200 | | |
| Title, meta description, llms.txt current | | |
| Search Console and Bing Webmaster Tools | | |
| Google rankings for the most commercial prompts | | |

## 11. Numbered facts

Write facts before actions. Each fact is one sentence with numbers straight from the data.

1. 
2. 
3. 

## 12. Ranked fix list

5 to 15 actions. Each cites a fact. Rank by how many buyer prompts it could move, weighting close-to-buying prompts higher.

| Rank | Action | Type (page edit / new page / outreach / community / technical) | Fact ids | Who wins now and why | Prompts it should move | Done when |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |

## 13. Business baseline (last 30 days)

| Measure | Value |
|---|---|
| AI referral visits | |
| Leads or signups from AI referrals | |
| Self-reported "found us through an AI assistant" | |
| Branded search impressions | |

## 14. Limits

- Engines measured, and engines buyers use that were not measured:
- Samples per prompt:
- One day, one location:
- Collection failures:
