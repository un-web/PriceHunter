# Candidate offer verification

PH-013 introduces an offline comparison function for independently obtained
public listing and detail-page observations. It verifies source ID, marketplace,
seller, SKU variant, delivery region, payment/price condition, currency, URL and
exact displayed price. Mismatches become rejected or unverified.

**Not a live website integration:** site-specific detail retrieval is gated by
PH-009 and acceptable-use evidence in ACCESS_FEASIBILITY.md. Never label an offer
confirmed from a listing alone or from synthetic mirrored detail evidence.
Availability and complete checkout cost still need independent confirmation.
