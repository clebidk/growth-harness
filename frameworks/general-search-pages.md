# General search page opportunities: from Search Console to a reviewed page change (theory only)

A theory write-up for the general-search side of the Growth Harness. OpenAEO ([frameworks/openaeo.md](openaeo.md)) covers whether engines can find, crawl, and index a site, and uses search demand only as a coverage check for buyer-intent categories. This page covers the next general-search question: which existing pages are close to winning on Google, which page should own which search, and how to change a page so the change can be reviewed and measured.

Source: cris (@crissbuilds), ["Introducing Jev 1.16 @typesafeai for SEO"](https://x.com/crissbuilds/status/2133880657864798367), posted Dec 18 2026. The post is a 38-second promo video for [Conqueror](https://conquerorapp.com/), and the author's thread replies only link the site and ask people to follow. The method ideas below come from Conqueror's public site and its public repository, [Shipper-dot-now/conqueror-seo](https://github.com/Shipper-dot-now/conqueror-seo) (Functional Source License 1.1, not an open license that allows relicensing), mainly the agent workflows in [`.agents/skills`](https://github.com/Shipper-dot-now/conqueror-seo/tree/main/.agents/skills). They are restated here in our own words, with the harness's guardrails added. No code or text is copied. The repository was read at its `main` branch on Dec 19 2026.

## 1. What the source shows, and what it claims

- **The post.** "Simply enter your website URL, and Conqueror will deep research competition and rank you #1 for thousands of keywords in seconds." The video shows a URL being entered, a Google AI Overview, a keyword table with intent and priority labels, a card claiming "#1" for five keywords, and traffic notifications.
- **The product, from its site and README.** Keyword research (volume, difficulty, intent, live Google results), competitor and backlink data, rank tracking, site audits, and AI citation tracking. An agent can pick a keyword, study the pages that rank for it, find the best page on the site or draft a new one, and write an improved version. The owner reviews it as a before-and-after and applies it when happy; changes can be rolled back; the tool then tracks clicks, impressions, and position for that page. It also offers scheduled refreshes of stale content.
- **Treat the claims as marketing.** "Rank you #1 ... in seconds" is a promotional claim. The site labels its growth charts as illustrations, and the repository's demo is labeled "Illustrative demo with a fictional brand." Neither the post nor the site reports a measured result, and this page adopts none of those numbers.
- **Tools are optional.** Conqueror's research uses a paid SEO data account. Everything on this page can be done with Google Search Console, the live Google results page, and a spreadsheet.

## 2. Where this fits

| | OpenAEO audit | AEO Scout loop | This page |
|---|---|---|---|
| Question | Are we found, cited, and recommended in AI answers? | Week to week, is that moving? | On Google, which pages are close to winning, and which page owns which search? |
| Starting point | What the business does | Frozen buyer-prompt set | The site's own Search Console queries and pages |
| Output | Ranked fix list | Weekly fix list | A page map and reviewed page changes, fed into the same fix lists |

The AEO rule stands: build buyer prompts from what the business does, not from keywords ([openaeo.md](openaeo.md), rule 1). Keywords are used here only for general search and as a coverage check.

## 3. The workflow

### 3.1 Start from first-party data

- Export Search Console performance by query and by page, and by query plus page, for the last 3 months. Add the last 16 months when you need to see a trend or a drop.
- **Striking distance:** queries where the site already earns impressions at an average position of roughly 5 to 20. These pages are already relevant to Google, so improving them is usually cheaper than starting a new page.
- Use Search Console numbers for the site's own performance. Third-party volume and difficulty estimates are estimates; label them that way.
- Record a baseline for each candidate page: clicks, impressions, click-through rate, and average position over the same window.

### 3.2 Pick opportunities by fit, not volume

Prioritize a query or page when:

- it matches what the business actually sells and the page can answer it well;
- the intent is clear from the live results (guide, comparison, product, local listing);
- the difficulty looks reasonable for the site;
- the results page is one the site can plausibly compete on (for example, not filled entirely by large marketplaces or directories);
- for local businesses, the local map results and proximity matter as much as the organic list.

Drop duplicates, off-topic terms, and branded-only queries. Never invent a metric; write "unknown" when no source gives one.

### 3.3 Map searches to pages

1. Group queries into page-level clusters by intent. Queries whose Google results show the same kinds of pages and answer the same need belong together. Similar words alone do not make a cluster; different intent, buyer stage, or result format means a split.
2. For borderline queries, compare the live results for overlap.
3. Give each cluster one home: an existing page to improve, a new page if nothing fits, or a "later / do not target" bucket.
4. **Cannibalization:** when the same query sends impressions to two or more of the site's URLs, the pages compete with each other. Note it and decide which page should own the query (consolidate, redirect, or re-focus) before writing anything new.
5. Check existing pages before proposing new ones, the same rule OpenAEO uses for fix lists.

### 3.4 Study the pages that win

For the cluster's main query, read the top results and note the page type, what each page answers first, and what makes it useful (specific facts, prices, tables, comparisons, dates). Look for the angle the business can answer better or more honestly. Do not copy competitors; write a stronger answer to the same need. Keep the content rules in [openaeo.md section 10](openaeo.md#10-content-quality).

### 3.5 Change the page as a before-and-after

- Write the proposed change next to the current page: title, headings, opening answer, facts, internal links, and anything removed.
- Say why each change is there, tied to the query, the Search Console numbers, or the winning pages.
- Keep a copy of the previous version so the change can be rolled back.
- A human reviews the before-and-after. Nothing is published, merged, or pushed live without the owner's approval. On a site managed in GitHub, that means a pull request the owner merges.

### 3.6 Measure the page afterward

- After 2 to 4 weeks, compare the page's clicks, impressions, click-through rate, and average position with its baseline, over the same length window.
- Record the ship date so movement can be tied to the change.
- Judge the page on its own numbers. A single position check on one day is not a result, and rankings move for reasons outside the change.
- If the page lost ground, compare against the saved previous version before changing it again.
- Feed what moved, or did not, into the weekly fix list ([templates/weekly-fix-list.md](../templates/weekly-fix-list.md)).

### 3.7 Refresh pages that slip

When a page that used to earn clicks starts losing impressions or position, check whether its facts, dates, prices, or comparisons are stale, and whether the results page now favors a different page type. Refresh with the same before-and-after review. Do not refresh pages that are holding steady just to change them.

## 4. Guardrails

- No promised ranks. Report measured Search Console numbers with their date window.
- Owner approval before any live change, publish, merge, or outreach.
- Outreach for links or listings is only ever a draft, and only to neutral publishers, as in [aeo-scout.md section 5](aeo-scout.md#5-what-the-pitch-step-means-for-the-harness).
- Separate evidence (Search Console rows, live results, page checks) from inference.
- Keep general-search keywords out of the AI-visibility prompt set and its scores.

## 5. Limits

- Search Console shows Google only, and average position hides variation by location and device.
- Striking-distance ranges are a rule of thumb, not a fixed threshold.
- Improving a page that ranks on Google does not by itself mean AI assistants will cite or recommend it. Check that separately with the frozen prompt set.
- No execution code is included here.

Worksheet: [templates/search-opportunity-map.md](../templates/search-opportunity-map.md).
