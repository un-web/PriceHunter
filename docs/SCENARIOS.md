# Scenario contract

Scenarios are created/edited/paused by the operator. Example:
```yaml
name: SSD NVMe 2TB
enabled: true
marketplaces: [ozon]
search:
  mode: query
  value: "SSD NVMe 2 ТБ"
  sort: price_ascending
  max_items: 50
filters:
  price_min_minor: 100000
  price_max_minor: 1500000
  currency: RUB
  exclude_words: [корпус, переходник, коробка]
anomaly:
  methods: [manual_threshold, historical_median]
  threshold_percent: 35
  target_price_minor: 400000
schedule:
  interval_minutes: 360
notifications:
  telegram: true
  email: true
```
This is a proposed schema and **illustrative** example; actual validator will define exact fields. Validation must reject ambiguous time intervals, invalid currency and contradictory limits. A single scenario can map to multiple marketplace jobs; unsupported filter capabilities must be visible.
