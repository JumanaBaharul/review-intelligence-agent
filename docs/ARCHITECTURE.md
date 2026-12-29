# ReviewLens architecture

The browser talks to one origin. In development Vite forwards /v1 to FastAPI. The FastAPI process serves the production bundle and starts the PostgreSQL polling worker. No parent files, external identity provider, embeddings, sibling applications or messaging systems are required.

```mermaid
flowchart LR
 UI[React operator workspace] --> API[FastAPI v1]
 API --> Auth[Scoped sessions and grants]
 API --> Ingest[Review validation and XLSX mapping]
 Ingest --> DB[(PostgreSQL)]
 Auth --> DB
 DB --> Queue[Lease one task]
 Queue --> Budget[Shared reservation]
 Budget --> Groq[Strict structured inference]
 Groq --> Validate[Check claims and exact evidence]
 Validate --> DB
 DB --> Read[Latest successful revisions]
 Read --> Insights[Counts and evidence links]
 Read --> XLSX[Two-sheet export by job]
```

## Boundaries

- **backend/access.py** authenticates Argon2id passwords and opaque eight-hour sessions. Session identifiers are hashed at rest. Mutating cookie requests require a trusted origin and CSRF token. An authenticated downstream bearer identity additionally needs a locally allowed actor, matching tenant and store grant. Membership can only be provisioned on the server. Viewer, editor and admin are separate grants. Mutation keys use the tenant, actor, method and path. The normalized payload, file hash when applicable, and preconditions are hashed. Advisory transaction locks serialize replay. The mutation result and audit reference commit with the write.
- **backend/domain.py and backend/resources.py** define strict versioned request, model and response types. The digest uses ten normalized fields and RFC 8785 serialization. An ID belongs to tenant, brand, store and source. Revisions use optimistic checks. An older job retains its immutable profile and review. Store profile versions and brand taxonomy versions evolve separately. The cache fingerprint also includes model and prompt identifiers.
- **Taxonomy** selects the first matching pack by category, industry and brand type. Services extend it. Stable custom IDs can override definitions. Alias ambiguity, missing parents and cycles fail validation. Taste is a child of Food Quality in hospitality. The parent receives no automatic sentiment. Unknown grounded concepts use new: labels and a provisional flag. Operators must review these before defining canonical attributes for future reviews. Historical results stay unchanged.
- **backend/provider.py** uses one constrained call for review-level interpretation and independent aspect judgments. Untrusted content is JSON data. No tools are available to the model. Business context excludes location IDs and review metadata excludes the reviewer. A length-preserving mask covers common email, phone and URL patterns. It is incomplete for arbitrary personal information. The full original stays in the scoped database. Use only synthetic input.
- **Validation** checks IDs, quotes, offsets, labels, confidence bounds and aspect uniqueness. Unicode offsets count code points. The UI uses Array.from. Exact contrast clauses can be split while retaining source coordinates. Live Mixed judgments require two distinct quotes and a confidence score. Historical results can have missing scores. Repeated literal phrases choose the first occurrence and flag ambiguity. Unsupported evidence fails. Literal matching alone cannot prove semantic entailment. Operators inspect the rationale, quotes and uncertainty.
- **backend/jobs.py** persists per-row outcomes. Workers claim due rows using FOR UPDATE SKIP LOCKED and commit a 100-second lease before inference. Completion checks the attempt. An expired claim can be recovered. The worker shares a database advisory lock and persisted 3,200-token reservation per start. There is one active call, a 61-second minimum reservation, a 40-start rolling 24-hour cap, provider cooldowns, 30-second HTTP timeouts and up to two transient retries. One validation repair is allowed on consecutive invalid outputs. Cooldowns release the attempt slot. Attempts older than one day fail. Explicit retry requeues only eligible failures. Quota coordination requires workers using the same database. Do not run live inference on two independent databases with the same credential.
- **backend/analytics.py** uses the latest successful revision per review reference. Dates use the review date with processing date fallback. Equal-length comparison precedes the inclusive selected interval. Language and date define the population. Attribute and sign select drilldown links. Counts keep Mixed separate. Two distinct same-sign mentions trigger recurrence by default. The API permits a higher minimum.
- **backend/excel.py** validates the first worksheet, headers, scope and row types. Limits are 2 MB compressed, 8 MB expanded, 128 archive entries and 100 rows. Formulas fail their row. External relationships and binary content fail the workbook. Exports preserve input order and write text as literal cells. The summary score is model confidence. Primary complaint maps to Complaint Category. AI Analysis includes suggested improvements. The detail sheet contains mentioned aspects only. The export route rejects ambiguous IDs across selected jobs.
- **Storage** uses SQLAlchemy Core and reviewed Alembic SQL. Composite foreign keys protect scoped identities. Task, result and aspect tables retain original joins. Result JSON preserves nested summaries and spans. Status and aspect indexes support the prototype. Analytics currently materializes the scoped successful set in memory. Move large datasets to SQL aggregation and keyset pagination before scaling.

See [the v1 contract](INTEGRATION_CONTRACT.md), [OpenAPI](openapi.json) and [evaluation](EVALUATION.md).
