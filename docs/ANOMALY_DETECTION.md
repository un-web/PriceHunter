# Anomaly detection

## Methods
1. Manual price threshold: alert if verified listing price <= scenario threshold.
2. Historical baseline: compare current offer with robust median of comparable observations over configured window.
3. Statistical category signal: low-price outliers within **homogeneous** groups (same model/specification where possible), using median and MAD/IQR.
4. Cross-market: compare verified identical model/variant and comparable price conditions; later milestone.

Deviation percentage = (reference - current) / reference * 100, for positive validated reference. 35% is a suggested configurable threshold, not an agreed fixed threshold.

## Pipeline
Collect -> normalize -> identify offer/model/variant -> prefilter -> calculate baseline with sample size -> generate candidate -> verify price and product detail (when possible) -> assign confidence/status -> deduplicate event -> enqueue notification.

Missing price, ambiguous variants, discounts tied to special payment methods, shipping differences, coupons, currency, bundles, incorrect titles or accessories must not silently count as confirmed savings. Never use marketplace crossed-out/list prices as market value without independent evidence.

## Testing
Fixtures for same SKU, different variants, price type, shipping cost, cold start with no history, one-off outlier, stale observation, repeated notifications and missing baseline.
