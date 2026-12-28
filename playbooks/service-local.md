# Playbook: service and local businesses

Theory skeleton for local and professional service businesses: clinics, law firms, dentists, gyms, agencies, consultants, trades, and similar. Status: skeleton; refine after the first manual runs.

Sources: OpenAEO method rules and its agency case study, [agency-services-firm.md](https://github.com/wespreadjam/openaeo/blob/main/knowledge/case-studies/agency-services-firm.md); Jayden's AEO Scout recipe, which targets clinics, law firms, dentists, and gyms ([frameworks/aeo-scout.md](../frameworks/aeo-scout.md)).

## What is different for services

- Location matters. Prompts carry a city, neighborhood, or "near me", and answers change with the engine's location.
- Trust and proof decide the choice: reviews, credentials, licenses, case studies, named results.
- Engines lean on directories, review sites, map listings, and "best [service] in [city]" lists.
- For a services firm, proof pages (case studies with facts) act like product pages. Jam's agency case found directories and "best agencies for X" lists were the independent sources engines cited, and the costliest wrong facts came from the firm's own footprint (four different prices across pages and profiles).
- In the same case, about 99% of job answers named no studio at all: the vacancy is often large.

## Buyer-prompt set

| Cohort | Example shape | Notes |
|---|---|---|
| Local category | "best [service] in [city]" | Jayden's example shape. Vary neighborhood and need. |
| Situation / job | the problem in the client's words, service vocabulary banned | Example shape: "my [problem] keeps [happening], who can help". |
| Fit and constraint | "[service] for [situation]", "[service] that takes [insurance / payment]", "[service] open [time]" | Real constraints. |
| Price and process | "how much does [service] cost in [city]", "what happens at a first [appointment]" | Close to hiring. |
| Branded (diagnostic) | "is [business] good", "where is [business] located" | Accuracy only. |

Record the location used for collection. If the business serves several areas, run location-specific sets apart.

## Where answers get their sources

- Directories and review platforms for the category.
- Map listings and their reviews.
- Local "best of" lists and local press.
- Community threads about local recommendations.
- The business's own service pages, location pages, and case studies.

## Brand accuracy for services

Check claims about services offered, service area, hours, prices or price ranges, credentials and licenses, insurance accepted, and contact details. Local listings often carry old hours or old addresses.

## Site readiness

- Service, location, price range, hours, and credentials as text in the raw HTML.
- LocalBusiness (or a more specific type) and FAQPage structured data that matches the visible page.
- Consistent name, address, and phone across the site, listings, and directories.
- AI search crawlers allowed on service and location pages, checked per host.

## Fix types, in priority order

Work through what the client controls before asking anyone else ([owned-first.md](../frameworks/owned-first.md)).

**The client controls**

1. **One set of facts:** services, prices or ranges, hours, service area, credentials, the same everywhere.
2. **Technical:** crawler access, text in HTML, dead cited URLs.
3. **Profiles the client runs:** Google Business Profile, Bing Places and the main directories, complete and consistent.
4. **Proof pages:** case studies or results pages with facts engines can quote, grouped by service or vertical.
5. **Answer pages:** real question pages answering the frozen prompt set, one question per page.
6. **Asking for reviews:** ask every real customer; never fake or incentivized reviews that break platform rules.

**Others control, later**

7. **Third-party lists:** cited "best [service] in [city]" lists that leave the business out.
8. **Community:** genuine, disclosed answers in cited local threads.

## Weekly loop

Run the frozen prompt set weekly with AEO Scout. Watch recommended rate per engine and per location, competitors named instead, directory sources cited, and wrong local facts.

## Open questions for first runs

- How much do answers change between nearby locations?
- Which directories dominate for each service category?
