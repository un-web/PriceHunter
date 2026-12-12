# Candidate offer verification

PH-013 introduces an offline comparison function for independently obtained
public listing and detail-page observations. It verifies source ID, marketplace,
seller, SKU variant, delivery region, payment/price condition, currency, URL and
exact displayed price. Mismatches become rejected or unverified.

The collection pipeline accepts an explicit detail reader. It calls the
reader only for anomaly candidates with an enabled alert channel, at most
once per offer in a run and up to ten times by default. The reader supplies
an independently obtained observation labeled `public_detail`. The detail
timestamp must fall within five minutes after the listing observation
timestamp used by the run, including the same timestamp. Missing seller,
variant, region or price conditions leave the candidate unverified.

Verification reasons and the detail timestamp and price are stored with
the candidate. Successful verification can update an existing candidate
and release its pending outbox entries without creating duplicate alerts.
CAPTCHA, access restrictions and detail collection limits stop the run.
The offline worker supplies no detail reader. Dispatch remains a separate
operation and requires explicit opt-in to send.

**Not a live website integration:** site-specific detail retrieval is gated by
PH-009 and acceptable-use evidence in ACCESS_FEASIBILITY.md. Never label an offer
confirmed from a listing alone or from synthetic mirrored detail evidence.
Availability and complete checkout cost still need independent confirmation.
