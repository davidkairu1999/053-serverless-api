# Learning guide — personal work pending

Implementation evidence is not personal mastery. Documentation review, a personal
source walkthrough and an independently implemented change remain pending.

## Source-reading order

1. `events/health.json` and `events/quote.json`: identify the v2 envelope separately
   from the nested request body string.
2. `app/handler.py`: follow byte decoding, route selection, quote validation and
   final proxy serialization. Explain why booleans need a strict integer check.
3. `tests/test_handler.py`: examine malformed envelope, duplicate-key, encoding,
   size and quantity boundaries; compare each rejection with the public contract.
4. `Dockerfile` and `template.yaml`: distinguish image construction, local RIE
   invocation, SAM HTTP conversion and unperformed AWS deployment.
5. `scripts/sam_tool.py`, `scripts/deny_cloud/sitecustomize.py` and safety tests:
   trace credential isolation and the denial boundary before AWS SDK transport.
6. `scripts/runtime.py`, `scripts/verify_runtime.py` and evidence failure tests:
   inspect exact ownership checks, bounded waits and truthful teardown reporting.
7. `.github/workflows/verify.yml`, lockfiles and verification documentation:
   separate dependency provenance, unit coverage, runtime evidence and scanning.

## Prediction exercises

- Predict the quote for two notebooks and three pencils before running the demo.
  Identify why the output stays 3195 cents without a rounding policy.
- Predict the distinct responses to quantity `true`, quantity `1.0`, duplicate SKU,
  unknown SKU, unknown JSON field and duplicate JSON key.
- Compare a 4096-character ASCII body with 2049 two-byte UTF-8 characters. Explain
  why the decoded-byte bound, not Python character count, decides admission.
- Explain why an RIE HTTP transport response can be 200 while its nested application
  `statusCode` is 422. Contrast this with SAM's direct HTTP response to `/quote`.
- Predict the recorded result if all HTTP checks pass but owned-network teardown
  fails. Run the corresponding failure-injection test and read its assertion.

## Debugging exercises

Use only synthetic inputs and the owned instance. Never introduce real credentials.
Change an event version locally and inspect the fixed error response; restore it
afterward. Read an intentionally malformed base64 event and determine which stage
rejects it. With a Docker engine available, compare a container that is running with
a function that successfully responds. On failure, start with sanitized
`evidence/runtime.json`; review ignored local logs privately if needed. Verify the
selected explicit context and loopback port before investigating application code.

Do not operate on existing Kubernetes clusters, cloud accounts or unrelated Docker
resources. The lab does not require system installation or global settings changes.

## Interview questions

- What does API Gateway payload format 2.0 add around a Lambda request body?
- Why must event validation and business validation be separate boundaries?
- How can JSON duplicate keys or Python's `bool` subclassing `int` create ambiguity?
- What is the difference between a language unit test, RIE invocation, SAM local
  routing and deployment on the actual AWS control/data planes?
- What do a pinned image digest and hash-locked tooling establish, and what do
  they not establish about vulnerabilities or correct runtime behavior?
- Why should failed cleanup change the release result even after application tests
  passed? How do ownership labels constrain safe cleanup?
- Which production concerns are intentionally missing from a stateless local API?

## Reserved independent challenge — unimplemented

Add a local DynamoDB-compatible persistence adapter with an isolated emulator.
Design the boundary and record schema, preserve the fictional data policy, give the
emulator a unique owned resource namespace, test adapter success/failure behavior,
and verify teardown. Do not call real DynamoDB or deploy resources. This repository
does not contain the adapter or emulator; the learner must implement the change.
