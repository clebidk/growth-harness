# Owned first: what a brand can do without anyone else

The order of work for every client: finish what the client controls, then ask other people for help. Third-party coverage still counts, and for some questions it counts more. It comes later because the client cannot decide when it happens.

Read on 2026-12-28. Most studies below come from companies that sell AI-visibility tools, and most show association, not cause. Vendor studies are marked (V).

## 1. The rule

| Who controls it | Fix types | Place in the list |
|---|---|---|
| The client | `facts`, `technical`, `page_edit`, `new_page`, `profile` | First |
| Someone else | `outreach`, `community` | After every owned fix |

- `profile` covers accounts and feeds the client runs: Google Business Profile, Merchant Center, Bing Places, store catalogs, directory entries it can edit.
- `growth-harness evidence-check` fails a fix list that ranks a third-party fix above an owned one.
- Owned fixes still need evidence. If there is no owned fix worth making, say so. Do not invent one to fill the list.
- Write third-party gaps down as facts when you find them, so the later list is ready.

## 2. What to do, in order

1. **Be reachable.** Search crawlers allowed, pages indexed and allowed a snippet, facts in the raw HTML. This is a gate: failing it can hide a page, passing it earns nothing extra.
2. **Say one thing everywhere.** One current price, spec, warranty and review count on every page, profile and feed. Remove expired offers.
3. **Fill in the profiles and feeds you run.** Products: store catalog and Merchant Center. Local services: Google Business Profile, Bing Places and the main directories.
4. **Give each buyer question one page that answers it.** Improve the page that exists before writing another. The page must be about that question, state the price, and show a real date.
5. **Add what only you know.** Own test results, measurements, job photos, real costs, honest limits. Compare fairly with named rivals, using sourced facts.
6. **Measure for free.** The frozen question set, Search Console, and the AI Performance report in Bing Webmaster Tools.

## 3. How good the evidence is

| Action | Evidence | Strength |
|---|---|---|
| Allow `OAI-SearchBot` | [OpenAI](https://developers.openai.com/api/docs/bots): sites that opt out are not shown in ChatGPT search answers. `GPTBot` is for training and does not control this. | Strong, official |
| Be indexed and allowed a snippet | [Google](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide) requires both for its AI features. | Strong, official |
| Keep facts in raw HTML | [Summary of several tests](https://www.advancedwebranking.com/blog/what-ai-search-crawlers-read) (V): most assistants missed text that needs JavaScript when they fetched a page live. | Good; small tests |
| Product feeds and catalogs | [OpenAI](https://help.openai.com/en/articles/11128490-shopping-with-chatgpt) uses merchant metadata to pick products and says Shopify catalogs are already connected. [Google](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide) says Merchant Center and Business Profile can help. | Good for being eligible; effect size unknown |
| Match the question, state the price, keep it current | [Controlled test](https://arxiv.org/html/2605.25517), 252,000 trials on six models: topic match and list position mattered most; price and a recent date helped; formatting barely did. | Good, but a lab test of citations, not recommendations |
| Improve pages that miss the question | [Lab study](https://www.searchenginejournal.com/adding-stats-quotes-barely-moved-ai-citations-study-finds/600401/): targeted fixes raised citations from about 57% to 80%. Generic added statistics and quotes reached 59% to 61%. In a small ChatGPT search test, 39% rose to 48%. | Moderate |
| Local: website and Business Profile | [BrightLocal](https://www.brightlocal.com/research/local-ai-visibility-study/) (V), 1.9 million citations: business websites 42%, Google Business Profile 28.5%. ChatGPT hardly used Business Profile. | Moderate; shows what is cited, not what works |
| Local: more Google reviews | [Insites](https://insites.com/blog/what-ai-uses-to-choose-local-businesses-and-what-it-ignores/) (V), 10,000 businesses: strongest link of the signals tested. Customers write them; the client can only ask. | Weak to moderate; association |

## 4. What not to spend time on

- **`llms.txt` for visibility.** Google says it ignores these files. Keep one only if it is free to maintain.
- **Schema as a growth lever.** [Ahrefs](https://ahrefs.com/blog/schema-ai-citations/) (V) compared 1,885 pages that added it with 4,000 that did not: no measurable gain in ChatGPT or AI Mode, and a small drop in AI Overviews. Keep correct schema for normal search features.
- **Many near-identical pages.** Google treats pages mass-produced to sway rankings or AI answers as spam. One good page per question.
- **"Best of" lists that put yourself first.** They can get cited without getting you picked: in [one check](https://searchengineland.com/google-ai-overviews-cite-self-serving-listicles-recommend-competitors-480573) of software searches, Google left the publisher out of the recommendation 69% of the time. [Ahrefs' own test](https://ahrefs.com/blog/self-promotional-content-ai-seo-experiment/) (V) found they helped a new, narrow topic and did little for an established one. Compare fairly and disclose who is writing.

## 5. Where owned work runs out

- **Being picked for "best X" depends heavily on others.** In [AirOps' study](https://www.airops.com/research/the-influence-of-offsite-signals-in-ai-search) (V) of 21,311 brand mentions, 85% came from other sites and 13% from the brand's own. In [another study](https://arxiv.org/html/2606.20065) (V) of 102 brands, 2.9% of citations went to the brand's own site.
- **Mentions elsewhere track visibility; page count does not.** Across [75,000 brands](https://ahrefs.com/de/blog/ai-brand-visibility-correlations/) (V), mentions around the web correlated at 0.66 to 0.71 and number of site pages at about 0.19.
- **Studies that say brands control most citations count differently.** [Yext's 86%](https://searchengineland.com/ai-search-citations-brand-controlled-sources-463166) (V) adds websites (44%) and listings (42%). It is about where citations point, not who gets recommended.
- **So set the expectation early.** Owned work should first move accuracy, citations and narrow questions such as size, price and use. Broad "best" questions will probably lag until others write about the client. This is our inference; the client's own runs decide it.

## 6. When to start third-party work

Start when the owned list is shipped or has nothing left worth doing, and a rerun shows questions where:

- the client's page is cited but the client is not recommended, or
- the answers cite lists, reviews or threads that leave the client out.

Outreach stays a draft until the owner approves it. Coverage that arrives by itself is welcome at any time: record it with its date, so a later gain is not credited to an owned fix.
