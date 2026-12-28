# AEO Scout: the weekly AI-assistant visibility loop (theory only)

A theory blueprint for the ongoing half of the Growth Harness. OpenAEO ([frameworks/openaeo.md](openaeo.md)) is the deep, one-time audit. AEO Scout is the light weekly loop that keeps watching after the audit and turns gaps into a short fix list.

Source: Jayden (@thejayden), ["Steps to build an AEO Grok Bot"](https://x.com/thejayden/status/2131147338584367224), posted Dec 10 2026. The post is a recipe, not released code. This page describes the capability in plain terms and adds guardrails from the OpenAEO method. It contains no execution code.

## 1. The source recipe, as posted

The post opens with a promotional claim about AEO and then gives six steps:

1. Create a new bot named "AEO Scout".
2. Give it the job: "You audit how businesses show up in ChatGPT, Perplexity, Gemini and Grok. For every business I give you, find where they're missing and tell me how to fix it."
3. The audit: write 20 buyer prompts like "best [service] in [city]"; run them across every AI engine; list who gets mentioned and who doesn't; pull the sources each engine cites.
4. The fix list: JSON-LD schema (LocalBusiness, FAQPage); an llms.txt file; real FAQ pages answering those 20 prompts; allow GPTBot and PerplexityBot in robots.txt; get listed on the sites the engines already cite.
5. The pitch: screenshot ChatGPT not mentioning them; write a DM saying ChatGPT recommends their competitors, not them, and how you would fix it.
6. The retainer: add a weekly routine that reruns the 20 prompts; send the client a report when they move up.

The post names clinics, law firms, dentists, and gyms as target clients and suggests a monthly price. That is the author's suggestion, not a measured result, and the post reports no results from its own run.

## 2. Core capability

Each week, ask the same fixed set of buyer questions on ChatGPT, Perplexity, Gemini, and Grok. Record whether the business is named or recommended and which competitors appear instead. Record which sources each engine cites. Turn the gaps into a short weekly fix list.

\`\`\`
fixed buyer-prompt set (frozen)
        |
        v
ask on ChatGPT, Perplexity, Gemini, Grok   (same way, same place, every week)
        |
        v
log: named / recommended / cited, competitors named, sources cited
        |
        v
compare with last week and with the noise floor
        |
        v
weekly fix list (short, ranked, each item tied to evidence)
        |
        v
ship fixes (owner approves) --> next week's rerun shows what moved
\`\`\`

## 3. The weekly loop, step by step

### 3.1 Set up once

- **Business profile:** name, aliases, domain, what it sells, who buys, market and city, and any company it is confused with.
- **Prompt set:** 20 buyer prompts as the post suggests, built with the OpenAEO prompt rules: from what the business does rather than keywords, a mix of category words and buyer job words, real constraints (city, budget, situation), and no branded prompts inside the visibility numbers. Keep a few branded prompts apart for accuracy checks.
- **Freeze it:** ids and wording stay identical week to week. New prompts get new ids.
- **Baseline:** run the set twice, a few days apart, before shipping anything, to learn the noise floor.
- **Business baseline:** record the last 30 days of AI referral visits, AI-attributed leads, and self-reported "found you through an AI assistant" answers, if the business tracks them.

### 3.2 Every week

1. **Collect.** Ask each prompt on each engine, the same way each week: consumer apps, a fresh or temporary chat, the right location. Save each full answer with its cited sources, date, and engine.
2. **Check answers are answers.** Mark errors, cut-off replies, and wrong-company answers as collection failures, not as "not named".
3. **Log.** For each answer record: brand mentioned, brand recommended, brand's position, brand's domain cited, competitors recommended (in order), no vendor recommended, and cited sources.
4. **Score.** Per engine and per cohort: recommended rate, first place, mention rate, citation rate, share of voice against each competitor, and the share of answers where nobody is recommended.
5. **Compare.** Against last week and the baseline. Only call a change real if it is bigger than the noise floor and on prompts collected the same way.
6. **Diagnose.** For prompts the business loses, note who wins, which sources the answer cites, and whether those sources name the business.
7. **Write the weekly fix list.** Three to seven items, ranked with owned fixes first ([owned-first.md](owned-first.md)), each tied to the prompts and sources that justify it. Use [templates/weekly-fix-list.md](../templates/weekly-fix-list.md).
8. **Record shipped fixes** with dates, so later weeks can tie movement to work.

### 3.3 Fix types the source names, with OpenAEO guardrails

| Source fix | Guardrail |
|---|---|
| JSON-LD schema (LocalBusiness, FAQPage) | Schema should describe what the visible page says; it is a clarity aid, not a ranking promise. |
| llms.txt | Cheap; helps coding agents more than chat answers. Keep it current. |
| FAQ pages answering the 20 prompts | Write real answer pages, one question per page, answering in the first two sentences, with facts as text. Avoid templated filler. |
| Allow GPTBot and PerplexityBot in robots.txt | Check robots per host first. Allowing search crawlers is a visibility choice; training crawlers are a separate choice for the business. |
| Get listed on sites engines already cite | Build the target list from cited sources, ranked by how often answers cite them; pitch neutral publishers only. |

## 4. Weekly report shape

Keep it to one page:

1. One-sentence verdict for the week.
2. Scoreboard per engine: recommended, first place, cited, with denominators ("4 of 20").
3. Change vs last week, marked as inside or outside the noise floor.
4. Competitors recommended most often instead.
5. Prompts where nobody is recommended (open ground).
6. Wrong facts found this week, with the source page.
7. The weekly fix list.
8. What this week did not measure.

## 5. What the pitch step means for the harness

The source recipe includes an outreach DM built on a screenshot of the business missing from an answer. In the Growth Harness this is only ever a draft. Nothing is sent, posted, or published without the business owner's explicit approval, and any claim in outreach must match the logged answers exactly.

## 6. How it relates to OpenAEO

| | OpenAEO audit | AEO Scout loop |
|---|---|---|
| Cadence | One deep pass | Weekly, light |
| Engines | Claude, ChatGPT, Gemini, Perplexity, Google AI Mode, Copilot | ChatGPT, Perplexity, Gemini, Grok |
| Depth | Prompt research, scoring, accuracy, competitor analysis, site checks, developer-tool checks | Fixed prompt set, mention and citation log, competitor log, short fix list |
| Output | Full report and ranked fix list with drafts | Weekly one-page report and fix list |

Use the OpenAEO audit to build and freeze the prompt set and to find the first fixes. Use AEO Scout to watch what moves week to week.

## 7. Limits

- One answer per prompt per engine per week is a sample. Answers vary between runs.
- Engines differ in how they collect sources; compare each engine with itself over time.
- A weekly loop shows visibility, not revenue. Pair it with the business baseline.
- No execution code is included here. Automation is a later roadmap phase.
