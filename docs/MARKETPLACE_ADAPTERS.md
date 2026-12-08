# Marketplace adapters

Each site adapter implements a contract for public search, category navigation, filter/sort capability discovery, listing extraction, optional detail verification, and explicit error mapping. The adapter returns normalized observations and provenance or structured, explainable errors.

Target IDs: ozon, wildberries, yandex_market, megamarket, aliexpress.

Implement `FakeMarketplaceAdapter` first using committed deterministic fixtures. Real adapters require a feasibility review (public data access, applicable site terms and restrictions, regional differences, permissions, rate/volume expectations). Do not use authentication or hidden endpoints as an unreviewed shortcut. If a site is incompatible, report UNSUPPORTED or ACCESS_RESTRICTED rather than returning invented records.
