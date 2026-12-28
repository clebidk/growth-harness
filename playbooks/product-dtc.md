# Playbook: product and direct-to-consumer brands

Theory skeleton for physical products sold online or in stores. Status: skeleton; refine after the first manual runs.

Sources: OpenAEO method rules in [frameworks/openaeo.md](../frameworks/openaeo.md). Jam's audits mostly cover software, so this page adapts their rules to products and flags where the adaptation is ours.

## What is different for products

- Buyers ask about products by use, budget, size, material, and compatibility, and often compare across marketplaces and review sites.
- Answers lean on third-party sources: review roundups, buying guides, video reviews, forums, and retailer pages.
- Product facts (price, dimensions, materials, warranty, shipping, availability) change often and are easy for engines to get wrong.
- Shopping features inside AI assistants may show products directly; treat those as a separate surface to observe.

## Buyer-prompt set

Build from what the product does for the buyer, not from keywords.

| Cohort | Example shape | Notes |
|---|---|---|
| Category | "best [product type] for [use] under [budget]" | Add real constraints: size, material, budget, who it is for. |
| Job / problem | the problem in the buyer's words, product vocabulary banned | Example shape: "how do I [get a result] without [pain]". |
| Comparison | "[competitor product] alternatives", "[product] vs [competitor product]" | Cap head-to-heads between two rivals. |
| Purchase detail | "is [product type] worth it", "what should I look for in [product type]" | Close to buying; weight higher in the fix list. |
| Branded (diagnostic) | "how much does [brand] cost", "is [brand] good" | Accuracy only; excluded from visibility. |

Competitors are other products sold to the same buyer, including marketplace sellers and house brands. Build the list from the answers.

## Where answers get their sources

Check, from the collected answers:

- Buying guides and "best [product]" roundups, and whether they include the brand.
- Video reviews and comparisons.
- Forums and community threads.
- Retailer and marketplace listings that state specs and prices.
- The brand's own product pages, buying guides, and FAQ.

## Brand accuracy for products

Check claims about price, sizes, materials, compatibility, warranty, shipping, returns, and availability. Trace each wrong claim to the page it came from: the brand's own pages, an old listing, or a third-party review.

## Site readiness for product pages

- Price, specs, and availability as text in the raw HTML, not only in images, sliders, or scripts.
- Product structured data that matches the visible page.
- One consistent description of the product across the site, marketplaces, and profiles.
- Retired products redirected to the closest live product.
- AI search crawlers allowed on product and guide pages, checked per host.

## Fix types, in priority order

Work through what the client controls before asking anyone else ([owned-first.md](../frameworks/owned-first.md)).

**The client controls**

1. **Fix facts:** one price, one spec, one warranty wording everywhere, including marketplaces.
2. **Technical:** crawler access, text in HTML, dead cited URLs.
3. **Profiles and feeds:** store catalog and Merchant Center complete and matching the site.
4. **Answer pages:** buying questions written as the buyer's exact question, with a comparison table of real specs.
5. **Honest comparison pages:** against the products AI recommends instead, with facts for the brand too.

**Others control, later**

6. **Third-party placement:** the cited roundups, reviews, and videos that leave the brand out.
7. **Community:** genuine, disclosed answers in cited threads where the product fits.

## Weekly loop

Run the frozen prompt set weekly with the AEO Scout loop ([frameworks/aeo-scout.md](../frameworks/aeo-scout.md)). Watch recommended rate and first place per engine, competitor products named instead, and wrong product facts.

## Open questions for first runs

- How often do AI shopping features appear for the prompt set, and should they be logged separately?
- Which third-party sources dominate for this product category?
