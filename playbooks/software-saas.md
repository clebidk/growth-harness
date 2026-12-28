# Playbook: software, SaaS, and developer tools

Theory skeleton for software businesses. Status: skeleton; refine after the first manual runs.

Sources: OpenAEO, whose audits are mostly B2B software and developer tools ([frameworks/openaeo.md](../frameworks/openaeo.md)); [devtool playbook](https://github.com/wespreadjam/openaeo/blob/main/knowledge/playbooks/devtool-playbook.md); [geo for devtool founders](https://github.com/wespreadjam/aeo-resources/blob/main/geo-for-devtool-founders.md).

## What is different for software

- Buyers ask "best [category] for [use case]", "alternatives to [competitor]", "[tool] vs [tool]", and pricing questions, and then evaluate on integrations, security, and limits.
- For developer tools there are two jobs: discovery (being shortlisted) and execution (a coding agent installing and using it correctly from the docs).
- Docs are often the page engines read. Jam notes ChatGPT leaned on vendor docs more than other engines.
- The competitor is sometimes a do-it-yourself stack rather than another product.
- Compliance facts (security reports, data handling) can remove a product from the shortlist if stated wrongly.

## Buyer-prompt set

| Cohort | Example shape | Notes |
|---|---|---|
| Category | "best [category] for [team size / stack / use case]" | Real constraints. |
| Job / problem | the developer's or operator's problem, category vocabulary banned | Jam found job answers often name nobody. |
| Alternatives / comparison | "alternatives to [competitor]", "[brand] vs [competitor]" (branded comparison is diagnostic) | Weight close-to-buying prompts higher. |
| Pricing | "[category] with a free tier", "cheapest [category] for [use]" | Needs prices as text on the site. |
| Execution (devtools) | "how do I [task] with [product]", "does [product] support [constraint]" | Checks docs and currency. |
| Branded (diagnostic) | "what is [brand]", "how much does [brand] cost" | Accuracy only; also checks each product line. |

Being known for one product line can hide the others; ask problem-worded questions for each line.

## Where answers get their sources

- Vendor docs and comparison pages.
- Third-party "best [category]" lists, often written by competitors.
- Benchmark sites and directories (review sites, package registries, integration lists).
- Community threads, Q&A sites, and videos.
- GitHub repositories.

## Brand accuracy for software

Check claims about pricing and plan limits, free tier, integrations, supported platforms, self-hosting, security and compliance status, and product names after renames. Jam found competitors' comparison pages are a common source of wrong facts.

## Site readiness

- robots.txt per host; docs and marketing hosts can differ.
- Text in raw HTML for docs, pricing, and product pages.
- No accidental noindex on docs served to AI crawlers.
- One canonical quickstart per language with current package names and versions.
- llms.txt current, with every link resolving.
- Pricing in text with structured data.

## Fix types, in priority order

Work through what the client controls before asking anyone else ([owned-first.md](../frameworks/owned-first.md)).

**The client controls**

1. **Fix facts and stale docs:** one wording per fact, remove deprecated flags and old names.
2. **Technical:** crawler access, HTML content, dead cited URLs, redirects after renames or rebuilds.
3. **Buyer-question answer pages:** titled as the buyer's exact question.
4. **Honest comparison and alternatives pages:** against the competitors that lead AI answers, with facts for the brand too.
5. **Developer-tool execution:** docs a coding agent can install from, agent-facing surfaces, and listings in registries.
6. **Original data:** benchmarks or category pricing breakdowns that others cite; never invented.

**Others control, later**

7. **Third-party placement:** independent lists, benchmarks and directories the answers cite.
8. **Community:** genuine, disclosed answers in cited threads.

## Weekly loop

Run the frozen prompt set weekly with AEO Scout, keeping category, job, and branded questions apart. Watch recommended rate and first place per engine, competitors named instead, and wrong facts. For developer tools, add a periodic check that a coding agent can install from the docs alone.

## Open questions for first runs

- How differently do coding agents and chat assistants rank the same tools?
- Which registries and benchmark sites matter most per software category?
