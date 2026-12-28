# Growth Harness

A living, theory-first skeleton for helping product, service, and software businesses grow their reach, general search visibility, answer engine optimization (AEO), and visibility inside large language model (LLM) assistants.

The goal is simple: help small businesses and startups get found and recommended more often, when buyers search Google and when they ask ChatGPT, Perplexity, Gemini, Claude, Copilot, or Grok what to buy, who to hire, or which tool to use. More of the right recommendations means more leads, more business, and a wider spread of the brand.

**Status: execution foundation.** The method, playbooks, and templates remain the source of truth. This release adds stage contracts, a SQLite run store, deterministic validators, a golden eval suite, and a draft-only weekly runner. See the [roadmap](#roadmap) and [quickstart](#quickstart).

## What the harness covers

| Surface | Question it answers | Where it lives here |
|---|---|---|
| What the client controls | What can we fix ourselves, before asking anyone else? | [frameworks/owned-first.md](frameworks/owned-first.md) |
| Reach and brand spread | Do the sources buyers and engines trust mention us, accurately? | [frameworks/openaeo.md](frameworks/openaeo.md) (third-party lists, communities, profiles) |
| General search (SEO) | Can Google and Bing find, index, and rank the pages that matter? | [frameworks/openaeo.md](frameworks/openaeo.md) (site readiness, top-20 pages), [frameworks/general-search-pages.md](frameworks/general-search-pages.md) (page opportunities and reviewed page changes) |
| AEO / GEO | When an engine writes one answer, are we in it, cited, and described correctly? | [frameworks/openaeo.md](frameworks/openaeo.md) |
| LLM visibility over time | Week to week, are we recommended more often, and what is the next fix? | [frameworks/aeo-scout.md](frameworks/aeo-scout.md) |

## How the pieces fit

```
frameworks/        the source methods, written up as theory
  owned-first.md   the order of work: what the client controls, then third parties
  openaeo.md       deep audit method (from Jam's OpenAEO) + curated 2026 AEO resources
  aeo-scout.md     weekly visibility loop (from Jayden's AEO Scout concept)
  general-search-pages.md  Search Console opportunities, page map, reviewed page changes (adapted from Conqueror)
playbooks/         how the harness adapts to each business type
  product-dtc.md   physical products and direct-to-consumer brands
  service-local.md local and professional service businesses
  software-saas.md software, SaaS, and developer tools
templates/         blank worksheets for real runs later
  buyer-prompt-audit.md
  weekly-fix-list.md
  search-opportunity-map.md
specs/             stage contracts and the reconciled engine catalog
schemas/           JSON Schemas for brand, prompts, runs, answers, scores, facts, fixes, approvals
src/growth_harness Python library and CLI
evals/golden/      public-safe synthetic answers with reference labels
fixtures/          synthetic Cedar & Steam examples (not a real brand)
```

The loop the harness is built around:

1. **Discover** the questions buyers actually ask, in the category's words and in the buyer's own words.
2. **Ask** a fixed set of those questions on the AI engines buyers use, and look at what ranks on Google for the same questions.
3. **Score** mentions, citations, and real recommendations separately, and note which competitors win instead.
4. **Diagnose** why: wrong facts, missing pages, crawler blocks, absence from the third-party lists and communities engines cite.
5. **Fix** with a short, ranked list where every action points to evidence and what the client controls comes first.
6. **Rerun** the same questions the same way and compare against the noise floor.

## Where to start

- New to AEO: read [frameworks/openaeo.md](frameworks/openaeo.md) sections 1 to 3.
- Planning ongoing tracking: read [frameworks/aeo-scout.md](frameworks/aeo-scout.md).
- Improving pages for Google search: read [frameworks/general-search-pages.md](frameworks/general-search-pages.md), then copy [templates/search-opportunity-map.md](templates/search-opportunity-map.md).
- Working with a specific kind of business: open the matching file in [playbooks/](playbooks/).
- Running a client audit later: copy [templates/buyer-prompt-audit.md](templates/buyer-prompt-audit.md), then [templates/weekly-fix-list.md](templates/weekly-fix-list.md).
- Running the validators or weekly dry run: follow [quickstart](#quickstart) and [SKILL.md](SKILL.md).

## Quickstart

Python 3.11+ is required.

```bash
python3 -m pip install -e ".[dev]"
pytest
growth-harness schema-check
growth-harness contracts-check
growth-harness prompt-lint fixtures/synthetic/cedar-and-steam/prompt_set.v1.json \
  --brand fixtures/synthetic/cedar-and-steam/brand.json
growth-harness evals
growth-harness weekly --db /tmp/cedar.db \
  --config fixtures/synthetic/cedar-and-steam/business_config.json \
  --brand fixtures/synthetic/cedar-and-steam/brand.json \
  --prompt-set fixtures/synthetic/cedar-and-steam/prompt_set.v1.json
```

By default the weekly command uses a synthetic fixture collector and calls no live engines. It never sends outreach or publishes pages. Stage contracts: [specs/stage-contracts.md](specs/stage-contracts.md). Agent entry point: [SKILL.md](SKILL.md).

### Beyond the fixture

Every command below is offline and free unless a flag says otherwise.

```bash
growth-harness weekly ... --answers answers.json      # replay answers you recorded elsewhere
growth-harness weekly ... --live --max-cost-usd 0     # asks the real assistants, free sources only
growth-harness site-check --dir saved-site/           # robots.txt, llms.txt and *.html from disk
growth-harness site-check --url https://example.com --page / --allow-network
growth-harness gsc-import --csv Queries.csv --brand brand.json
growth-harness calibrate                              # baseline scorer on the harder labelled set
growth-harness calibrate --scorer llm --max-cost-usd 5   # paid: calls the Claude API
growth-harness approve diff --db g.db --id appr-...
growth-harness approve export-outreach --db g.db --id appr-...
growth-harness attribute --db g.db --before run-1 --after run-2
```

- **Live collection**: see [below](#live-collection). `LiveCollector` in `runner/adapters.py` also takes provider functions of your own.
- **LLM judge**: install with `pip install -e ".[judge]"`, then `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`. `GROWTH_HARNESS_JUDGE_MODEL` picks the model. The default cap is $0, which blocks every call.
- **Attribution** reports association, not cause. Read each delta next to the untargeted answers and the noise floor.

### One folder per client

Client data never goes in this repository, which is public. Each client gets a folder that is the root of its own private repository, so several clients can run at the same time without sharing anything.

```bash
growth-harness client init ../client-acme --brand brand.json --config business_config.json --prompt-set prompt_set.json
growth-harness client check ../client-acme
growth-harness client lock ../client-acme
growth-harness live-check ../client-acme              # free: calls, estimated cost, missing keys
growth-harness worksheet ../client-acme               # a page for copying the other answers by hand
growth-harness weekly --client ../client-acme --live --max-cost-usd 0 --answers answers.json
growth-harness score-tally --client ../client-acme --run run-...
growth-harness approve list --client ../client-acme
growth-harness client status ../client-acme ../client-beta   # stage and next step of each client
```

- `--client` replaces `--db` (and the brand, settings and question files) on `weekly`, `score-tally`, `approve`, `attribute` and `audit-trail`.
- Commit `data/store.json`, the full record. `data/harness.db` is a working copy, rebuilt when it is missing and ignored by git.
- If `store.json` changed after the local database was saved, such as after a `git pull`, commands stop instead of overwriting it.
- A run is refused when the brand, questions and settings belong to different clients, when the database holds another client's data, or when the run id is already used.
- `client lock` records what the baseline measures in `baselines.json`: the questions, the scoring version, the brand's names, domains and competitors, the assistants, and the location. `weekly --client` refuses to run before that, or after any of it changes.
- To change something on purpose, run `client lock --new-baseline --reason "..."`. Changed questions also need a higher version number. Runs from different baselines can't be compared with `attribute` or resumed into each other.
- `client status` works out each client's stage from its committed files: setup, collecting, baseline, diagnosing, fixing, rerun or blocked. It changes nothing, shows name mentions and cited links separately, and keeps going when one folder is broken. Add `--json` for scripts.
- `weekly --client` requires `--live` or `--answers`, so synthetic fixture answers cannot enter a client's record.

### Live collection

Answers come from the real apps for free, or from paid APIs. The client's `engines` setting picks where each one comes from.

**A run for $0**

1. `live-check FOLDER` lists what is collected automatically, what is copied by hand, and any missing key.
2. `worksheet FOLDER` writes one HTML page for the apps nothing reads for free. It copies each question, opens the app, takes the pasted answer and sources, and saves progress in the browser. `--engines` picks other assistants, for example all five. Download the answers file when it is done.
3. `weekly --client FOLDER --live --max-cost-usd 0 --answers answers.json` takes the assistants in the file from the file, asks the others live, and scores the whole set. It refuses to start if an answer is missing. Leave out `--live` when every answer is in the file.

`save-answers FOLDER answers.json` also keeps each answer as its own page, `answers/LABEL/ENGINE/QUESTION.md` in the client's repository. `--answers` takes that folder too, and scores it the same as the downloaded file. The header has one JSON value per line, and everything below it is the answer word for word:

```markdown
---
business_id: "acme"
prompt_set_id: "acme-weekly"
prompt_set_version: 1
engine: "chatgpt"
surface: "consumer_app"
prompt_id: "cat-01"
question: "best kettle for home"
sample: 1
model: "Free, signed out"
collected_at: "2026-01-02T03:04:05+00:00"
collected_by: "hand"
collection_error: null
cited_urls: ["https://example.com/kettles"]
---

The answer, word for word.
```

| Engine and surface | Source | Key, as an environment variable |
|---|---|---|
| `chatgpt:consumer_app`, `gemini:consumer_app` | The real app, read by the Bright Data scraping service. 5,000 answers a month are free. | `BRIGHTDATA_API_KEY` |
| `google:ai_overviews` | Google search, by hand with `worksheet` | none |
| `perplexity:consumer_app`, `claude:consumer_app`, `grok:consumer_app` | The real app, by hand with `worksheet` | none |
| `chatgpt:api` | Paid. OpenAI API, model `chat-latest` | `OPENAI_API_KEY` |
| `gemini:api` | Paid. Gemini API with Google Search | `GEMINI_API_KEY` |
| `perplexity:api` | Paid. Perplexity Agent API, effort `fast` | `PERPLEXITY_API_KEY` |
| `claude:api` | Paid. Claude API, needs the `judge` extra | `ANTHROPIC_API_KEY` |
| `grok:api` | Paid. xAI API | `XAI_API_KEY` |

- Keep no money in the Bright Data account. It then stops at the free allowance instead of charging, and the run pauses.
- Do not let a bot or an agent ask the questions in the apps unless the owner has accepted the risk. The terms of ChatGPT, Claude, Perplexity and Grok, read on 2026-12-28, forbid automated access or extraction, and accounts can be suspended. Gemini's `robots.txt` closes its chat pages to automated tools. An agent can save, check and score answers a person has pasted.
- Copy by hand the same way every time: signed out or in a private chat, a new chat per question, the same plan. The page asks for the model and plan and saves them with each answer.
- AI Overviews and Gemini are separate assistants. When Google shows no overview, record `collection_error: "no overview shown"`. That question is neither a miss nor a failure: it leaves the named and linked rates, and `score-tally` and `client status` say for how many questions an overview was shown. Do not search again to get one.
- App and API answers are different series. `score-tally` reports each one under `by_series` and blocks a headline when a run mixes them.
- Scraping an app may break that app's terms. Decide that per client before using the scraping service. A person asking and pasting avoids automated access, but read each app's terms: Perplexity's also restrict collecting its content by hand.
- `live-check FOLDER --ask "a question"` asks every automatic source once and saves nothing. It costs money only for the API sources.
- `--max-cost-usd` is required with `--live`. It caps the whole run, including earlier parts of a resumed one, and cannot exceed the client's own limit. The last call can go slightly over, because search results have no fixed size.
- `max_tokens` in the settings counts search results too. Allow about 15,000 per API answer.
- A bad key, an empty balance or an unknown model pauses the run without marking answers as failed. Fix it and use `--resume RUN_ID`.
- Prices and model names were read on 2026-12-28 and are in `ENGINES`. Changing a model starts a new series.
- The scraping service and the Gemini API cannot ask from a city. The Gemini API also takes no country, so its answers depend on where the command runs.

If a client's name is also ordinary words, set `"name_is_common_phrase": true` in `brand.json`. Then only the exact capitals count as the name, and "Fresh Start's" does not. A competitor named after an everyday word can have the same setting inside `seed_competitors`; there "Relay" and "Relay's" count and "relay" does not.

Changing how answers are scored means raising `SCORER_ID` in `scoring/baseline.py`, which asks every client for a new baseline. `tests/test_scoring_version.py` fails when the scoring code changes, as a reminder to decide.

Fixtures use the fictional brand Cedar & Steam (`cedarandsteam.example`). They contain no client data.

## Roadmap

| Phase | What | Status |
|---|---|---|
| 1. Theory skeleton | Method write-ups, business-type playbooks, blank templates | Done |
| 2. First manual runs | Fill the templates by hand for real businesses; refine the playbooks from what the runs show | Planned |
| 3. Stage contracts | Formal Discover / Ask / Score / Diagnose / Fix / Rerun and general-search contracts | Done |
| 4. Structured state and validators | JSON Schemas, SQLite store, prompt-lint, failure-classify, evidence-check, score-tally, noise-floor | Done |
| 5. Golden evals and CI | Synthetic golden set, calibrated baseline scorer, LLM-judge interface, GitHub Actions | Done |
| 6. Weekly automation | Checkpointed runner, observability, draft-only approval queue, SKILL.md | Done |

## Sources and attribution

This skeleton builds on public work by others and credits it throughout:

- **Jam, OpenAEO**: [github.com/wespreadjam/openaeo](https://github.com/wespreadjam/openaeo), MIT licensed. The main source for [frameworks/openaeo.md](frameworks/openaeo.md). Introduced in [this post](https://x.com/spreadjam/status/2127504549909078019).
- **Jam, aeo resources 2026**: [github.com/wespreadjam/aeo-resources](https://github.com/wespreadjam/aeo-resources). A curated link collection, announced in [this post](https://x.com/spreadjam/status/2129984280021397896). It carries no license file, so this repo links to it and summarizes it rather than copying it.
- **Jayden (@thejayden), AEO Scout**: [this post](https://x.com/thejayden/status/2131147338584367224). The source for the weekly loop in [frameworks/aeo-scout.md](frameworks/aeo-scout.md).
- **cris (@crissbuilds), Conqueror promo**: [this post](https://x.com/crissbuilds/status/2133880657864798367). It led to [Conqueror](https://conquerorapp.com/) and its public repository [Shipper-dot-now/conqueror-seo](https://github.com/Shipper-dot-now/conqueror-seo) (FSL-1.1-ALv2). The general-search workflow ideas in [frameworks/general-search-pages.md](frameworks/general-search-pages.md) are adapted from those public pages in our own words; nothing is copied.

Numbers quoted from those sources are theirs, measured in their audits, and are labeled that way. They are not results of this harness.

## License

MIT. See [LICENSE](LICENSE). Upstream material keeps its own terms.
