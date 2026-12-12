# Marketplace adapters

Each site adapter implements a contract for public search, category navigation, filter/sort capability discovery, listing extraction, optional detail verification, and explicit error mapping. The adapter returns normalized observations and provenance or structured, explainable errors.

Target IDs: ozon, wildberries, yandex_market, megamarket, aliexpress.

Implement `FakeMarketplaceAdapter` first using committed deterministic fixtures. Real adapters require a feasibility review (public data access, applicable site terms and restrictions, regional differences, permissions, rate/volume expectations). Do not use authentication or hidden endpoints as an unreviewed shortcut. If a site is incompatible, report UNSUPPORTED or ACCESS_RESTRICTED rather than returning invented records.

## Ozon fixture adapter

`OzonFixtureAdapter` replays synthetic pages matched by search mode, exact
query or category value, and sort. Each page carries an explicit result status.
Listing prices use the shared text normalizer, with seller, variant, region
and price conditions carried into observations when supplied. Missing prices
remain unknown. Invalid prices produce a parse error. Fixture provenance is
stored alongside each observation.

Create an enabled Ozon scenario with query `SSD` and sort `relevance` to
exercise the sample with the standard worker.

```sh
price-hunter-worker --once --ozon-fixtures config/ozon-catalog.example.json
```

The adapter applies RUB price bounds and title exclusions and caps returned
items at the scenario scan depth. Unknown queries, categories, sorts and
unsupported filters return an explicit unsupported result. The sample also
contains the empty category `demo-storage`. The fixture cannot confirm an
offer for delivery. See [access feasibility](ACCESS_FEASIBILITY.md) for the
live access decision.
