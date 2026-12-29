# Evaluation record

## Five-industry live check - 29 December 2026

Ran `python -m scripts.check_industries --live` with lens-5 and openai/gpt-oss-120b. All five synthetic requests passed validation and matched both the expected overall sentiment and the target attribute sentiment.

| Industry | Target | Overall and target result | Additional predictions |
|---|---|---|---|
| Restaurant | Taste | Positive | Food Quality, Positive |
| Hospital | Cleanliness | Negative | None |
| Retail | Product Availability | Negative | None |
| Banking | Charges | Negative | None |
| Automobile | Repair Cost | Positive | None |

The restaurant result also tagged Food Quality. The check allows extra attributes, so it cannot establish precision. It exercises the provider and validation directly and leaves the review database unchanged apart from quota accounting. These five simple English examples do not measure multilingual accuracy, mixed sentiment or performance on unseen data. The offline demo is independent of this run.

## Historical evaluation - 28 December 2026

Suitable for a local synthetic Assignment 3 demonstration. Keep a human in the evidence review loop. An ironic wait produced an extra Service Quality prediction. A neutral banking event initially received a positive label. Model confidence is self-reported and uncalibrated.

## Live Groq development runs

The server used openai/gpt-oss-120b, temperature 0, low reasoning effort, strict JSON schema, 1,500 completion tokens and local Pydantic validation. All inputs were synthetic. The run IDs are evaluation-R101 through evaluation-R107. These are selected successful development runs across different iterations. They include cases used to tune the prompt and validator. They cannot estimate accuracy on unseen reviews or measure the final prompt alone.

| Case | Prompt | Expected and observed overall | Observed aspect judgments | Accepted seconds |
|---|---|---|---|---:|
| R101 | lens-1 | Mixed | Staff Behaviour +, Service Quality +, Cleanliness −, Pricing − | 1.765 |
| R102 | lens-3 | Negative | Waiting Time − and extra Service Quality −. Irony and star conflict flagged | 1.297 |
| R103 | lens-1 | Positive | Tamil Service Quality + | 1.156 |
| R104 | lens-1 | Neutral | Facilities Neutral | 1.157 |
| R105 | lens-3 | Mixed | Taste Mixed, two judgments combined, combined score unavailable | 1.500 |
| R106 | lens-3 | Mixed | Hindi Staff Behaviour +, Billing − | 1.375 |
| R107 | lens-3 | Mixed | Staff Behaviour +, Cleanliness −, Pricing − | 1.641 |

Run `python -m scripts.measure` to score the normalized [recorded results](../samples/runs) against [labels](../scripts/sample.py) offline and regenerate the five-review example workbook. The dataset hash for the original six cases is 2edf6fd12153ba7fe49f559b6aeb31c5ccfac0c99633758b075ffd4444ad07ec. Adding R107 for recurrence produced f8c40f12d0f3fbf1563d6486a6d96441d9b588223018be886284b929ef5063a7. Each record contains its UTC time, prompt, model and input set hash. The recorded run predates the release commit.

- Review + canonical ID micro counts were 13 true positives, one false positive and zero misses. Precision was 13/14 (92.9%), recall 13/13 (100%) and F1 26/27 (96.3%). Zero provisional concepts appeared.
- Matched aspect sign agreement was 13/13. Overall agreement was 7/7. The overall confusion matrix has diagonal counts Positive 1, Negative 1, Neutral 1 and Mixed 4, with all off-diagonal entries zero.
- Exact original slices were 27/27 across recorded overall and aspect evidence. This tests span integrity. Semantic support was not independently adjudicated. R102's label set excludes the extra service aspect even though service delay may be plausible.
- Accepted call latency including local validation had median 1.375 s and nearest-rank p95 1.765 s, n=7. Excludes cooldown and rejected attempts. These figures do not represent batch throughput. The seven were measured serially under the shared PostgreSQL reservation guard.

## Full attempt accounting

The primary quota ledger recorded **17 starts**, including retries and the two banking API jobs, with a minimum separation of 61.107741 seconds. Ten calls produced locally accepted results, six were rejected during validation and one encountered a network failure. The app does not store raw provider responses, so raw JSON parse success independent of other validation is unavailable.

1. R102 failed twice on lens-1 and once on lens-2 with insufficient evidence for Mixed. lens-3 added an ironic example and stronger text-first guidance. R102 then returned Negative with both flags and the additional aspect.
2. R105 first failed on a duplicate, then on a single Mixed quote. R106 encountered a network failure, then failed the same Mixed check. The local validator now separates exact contrast clauses and merges opposite judgments only with distinct evidence. Both reruns passed. The validator changed during lens-3.
3. A separate authenticated job for “Loan approved on Tuesday.” returned Positive overall and Positive Loan Processing on lens-3. The expected reading was factual Neutral. lens-4 explicitly distinguishes successful events from satisfaction. The same case reran through the queue as Neutral/Neutral. Both jobs produced Excel rows matching their persisted responses. R101 reran separately on lens-4 in 1.594 s with the same four correct signs and Mixed overall. No other cases were remeasured under lens-4.

## Reproduction and limits

Use `python -m scripts.evaluate 0` for a single opt-in current R101 call or supply indices 0–6. New outputs go under ignored artifacts. Use `python -m scripts.live_smoke` against the running server for the banking workflow. Its fixed idempotency key replays the prior job on repeat. These commands need synthetic profiles and a server key. The routine test suite does not call Groq.

The proposed 40-review study, fluent reviewer adjudication, independent holdout, production load, human explanation ratings and confidence calibration remain open. The seven-case sample covers restaurant and hospital contexts. The banking smoke is separate. Retail and automobile pack behavior was verified deterministically. No live quality inference should be drawn for those two industries.

## Historical engineering verification (28 December)

On this Windows host, Python 3.12, Node 24, PostgreSQL 17 on 55432 and native PostgreSQL 16 on 55433 were exercised. Both databases reached lens_001. The original Pytest run passed 30 tests on each. A third 30-test run passed in disposable Linux Compose with a new PostgreSQL 17 database, fresh migration, demo provisioning and no model key. Counts are repeated executions of the same suite. Starlette warned about a deprecated HTTPX TestClient integration.

Ruff, ESLint, strict TypeScript and production build passed. Vite reported third-party use-client directive warnings. Playwright in headless Microsoft Edge passed against both 8001 and 5173, including keyboard drilldown, focus return, two-job download, single-job download, import preview, brand switch, mobile Tamil at 320 px, logout and no page exceptions. Sibling UI and API ports had no listeners. All four integration contract hashes matched. GitHub Actions, full manual screen-reader testing, browser zoom audit, real provider throttling and concurrent stress testing were not executed.

## Test coverage

Each row identifies what was actually checked. Live means inference on synthetic text. Offline tests use deterministic fixtures or previously recorded measurements. See [evaluation](EVALUATION.md) for failures and scope.

| Requirement | Implementation | Verification and result |
|---|---|---|
| A3-01 | Category, industry and brand type resolve a domain vocabulary | test_pack passed for five categories. Category selection covered directly. Industry and brand type are fallback inputs. |
| A3-02 | Independent explicit and implied mentions | R101 explicit. R102 inferred a service issue, considered extra by the reference label. Waiting Time correctly negative, labeled explicit by the model. Implicit recall remains unmeasured. |
| A3-03 | Positive, Negative, Neutral and Mixed per aspect | Live R101, R104, R105 plus test_split passed. |
| A3-04 | Score in [0,1] or unavailable with provenance | test_split rejects 1.2. test_evidence checks absence. R105 unavailable after merge. |
| A3-05 | Aspect feedback, quotes, offsets and impact | R101 Playwright highlight, test_evidence and 27/27 archived exact slices. Semantic support needs human review. |
| A3-06 | Unmentioned set difference | R101 waiting_time absent, R103 pricing absent, R104 Neutral mentioned. test_evidence passed. |
| A3-07 | Multiple attributes per identity | R101 four signed attributes across live, persistence and workbook checks. |
| A3-08 | Recurrence, denominators, evidence links | test_archived, test_lease_cache_recovery and Playwright confirm distinct counts, two cleanliness complaints and drilldown. |
| A3-09 | Custom attribute configuration per brand | test_profiles persisted Valet for both stores of one brand and checked isolation. |
| A3-10 | Definitions, aliases, hierarchy | test_pack resolves parent, rejects self-cycle. R105 uses Food Quality / Taste. |
| B3-01 | Five packs, services and brand extension | test_pack across restaurant, hospital, retail, bank and automobile. test_profiles changes services. |
| C3-01 | Reference R101 | Live lens-1 and lens-4 both Mixed and correct four signs. No waiting-time inference. |
| D3-01 | Review Summary | test_api verifies exact ordered headers. test_archived compares all fields including UTC processing day, blanks and recommendations. |
| D3-02 | Attribute-Level Sentiment | test_api verifies exact ordered headers and four joined R101 rows. test_archived compares all detail cells. test_literal verifies formula-like text. |
| E3-01 | Eight context fields, overall then aspect analysis | test_evidence inspects prompt keys. Actual structured results in samples/runs. |
| E3-02 | Praise, criticism, implicit meaning, sarcasm | R102 irony corrected after three rejected attempts. Extra service prediction remains. R105 opposite mentions combined. |
| E3-03 | Rating secondary | R102 five-star Negative with star conflict. |
| E3-04 | Intent, complaints, exact supporting text | test_exchange_contract and test_evidence reject forged quotes. Missing intent stays null. R101 primary complaint mapped to Excel. |
| E3-05 | Complete typed analysis and failure handling | test_schema, test_contract, test_exchange_contract, test_provider_failures and public OpenAPI. Malformed response repair bounded. |

### Additional gates

- test_api covers 202 replay, changed-payload 409, schema rejection, explicit revision, evidence lookup, scope and logout. test_guards and test_isolation cover CSRF, origin, actor, tenant, role and private job access.
- test_import and test_bulk cover formula rejection, duplicates, partial jobs, preview, recovery and download. test_retry covers bounded network retries. test_provider_failures uses offline HTTP doubles for 429, timeout, malformed output and 401.
- test_lease_cache_recovery simulates an expired claim, resubmission and ambiguous export. No external writes occur. Reply generation, delivery, platform orchestration and their acceptance gates are outside Assignment 3.
- [Standalone instructions](../README.md) and [demo](DEMO.md) include the executable commands. Live calls are opt-in. Model accuracy is a development measurement with unresolved errors, not a release guarantee.
