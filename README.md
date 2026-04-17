# Document Intelligence Platform — Full Documentation

## Table of Contents

1. [What This System Does](#what-this-system-does)
2. [Why This System Exists](#why-this-system-exists)
3. [Architecture](#architecture)
4. [Project Structure](#project-structure)
5. [The JSON Execution Envelope](#the-json-execution-envelope)
6. [Pipeline Flow](#pipeline-flow)
7. [File-by-File Reference](#file-by-file-reference)
8. [API Endpoints](#api-endpoints)
9. [Testing](#testing)
10. [Design Principles](#design-principles)
11. [Setup & Running](#setup--running)

---

## What This System Does

This is a **FastAPI microservice** that acts as a downstream processing layer for a document extraction platform. The upstream system (OCR / ML pipeline) extracts data from shipping documents (PDFs, manifests, invoices) and produces a structured **JSON Execution Envelope** containing the extracted fields along with confidence scores.

This service receives that envelope and performs three jobs:

1. **Validates** the extracted data — checks that required fields exist, that confidence scores meet thresholds, that dates are reasonable.
2. **Matches** commodity descriptions to HS (Harmonized System) codes using an LLM — only when the extracted commodity code has low confidence.
3. **Routes** the document to one of three outcomes: `auto_approve`, `hitl_review` (human-in-the-loop), or `rejected`.

Everything is **configuration-driven from the envelope itself** — thresholds, routing rules, and workflow names come from the incoming data, not from hardcoded service config.

---

## Why This System Exists

In logistics and customs processing, shipping documents arrive in high volume. An upstream OCR/ML system extracts fields like shipment IDs, dates, commodity codes, and recipient names — but extraction is never perfect. Each field comes with a confidence score (0.0–1.0).

The problems this service solves:

- **When can we trust the extraction?** Low-confidence fields need flagging.
- **What if the commodity code is wrong?** The LLM can cross-check the commodity description against a reference catalog and suggest a better HS code.
- **Who reviews problems?** Depending on the client's configuration, failed documents either go to a human reviewer or get rejected outright.
- **Audit trail**: Every decision must be traceable. The envelope accumulates audit entries from each processing stage, so you can see exactly what happened and why.

---

## Architecture

```
                         ┌─────────────┐
                         │  Upstream    │
                         │  OCR/ML     │
                         │  Pipeline   │
                         └──────┬──────┘
                                │ JSON Execution Envelope
                                ▼
                    ┌───────────────────────┐
                    │   FastAPI Routers     │
                    │  /validate /match     │
                    │  /process  /health    │
                    └───────────┬───────────┘
                                │
                  ┌─────────────┼─────────────┐
                  ▼             ▼             ▼
          ┌──────────┐  ┌──────────┐  ┌──────────┐
          │Validation│  │ Matching │  │ Logging  │
          │ Service  │  │ Service  │  │ + Audit  │
          └────┬─────┘  └────┬─────┘  └──────────┘
               │              │
               │         ┌────┴────┐
               │         ▼         ▼
               │    ┌─────────┐ ┌───────┐
               │    │  Groq   │ │ Mock  │
               │    │  API    │ │ LLM   │
               │    └─────────┘ └───────┘
               │
               ▼
     Enriched Envelope (validation_results,
       matching_results, decision, audit)
```

### Layer Separation

| Layer | Files | Responsibility |
|-------|-------|----------------|
| **Routers** | `app/routers/*.py` | HTTP concerns only — receive request, call service, return response |
| **Services** | `app/services/*.py` | Pure business logic — validation rules, LLM calls. No HTTP imports. |
| **Models** | `app/models/*.py` | Data contracts — Pydantic v2 schemas for envelope, responses |
| **Config** | `app/config.py` | Service identity constants only (name, version). No business logic. |
| **Tests** | `tests/*.py` | Mock all external calls, test business rules in isolation |

---

## Project Structure

```
document_intelligence/
├── app/
│   ├── __init__.py              # Empty — marks directory as Python package
│   ├── main.py                  # FastAPI app factory, 422 handler, logging, router registration
│   ├── config.py                # SERVICE_NAME and VERSION constants
│   ├── models/
│   │   ├── __init__.py          # Empty
│   │   ├── envelope.py          # All Pydantic v2 envelope models (10 models)
│   │   └── responses.py         # HTTP error response models (3 models)
│   ├── services/
│   │   ├── __init__.py          # Empty
│   │   ├── validation.py        # Validation logic — schema, confidence, date, routing, audit
│   │   └── matching.py          # LLM matching + graceful degradation
│   ├── data/
│   │   ├── __init__.py          # Empty
│   │   └── catalog.py           # In-memory commodity catalog (HS codes)
│   └── routers/
│       ├── __init__.py          # Empty
│       ├── health.py            # GET /health
│       ├── validate.py          # POST /validate
│       ├── match.py             # POST /match
│       └── process.py           # POST /process (full pipeline)
├── tests/
│   ├── __init__.py              # Empty
│   ├── conftest.py              # Shared fixtures and LLM mocks
│   ├── test_validate.py         # 51 validation tests
│   ├── test_match.py            # 30 matching tests
│   └── test_process.py          # 33 pipeline + health + edge case tests
├── requirements.txt             # All dependencies with version pins
├── .env.example                 # Environment variable template
└── README.md                    # This file
```

---

## The JSON Execution Envelope

The envelope is the **single data contract** that flows through the entire system. Every endpoint receives it and returns it. The service **never removes or overwrites upstream fields** — it only appends new sections.

### Input Envelope (what arrives)

```
envelope_id              → Unique identifier for this processing run
schema_version           → Envelope format version (e.g., "envelope-v1")
tenant                   → Who this document belongs to (id + name)
document                 → What document was processed (type, filename, pages)
extraction               → All extracted fields, each with value + confidence
processing_instructions  → Client-specific config: threshold, workflow, hitl flag
validation_results       → null (to be filled by this service)
matching_results         → null (to be filled by this service)
decision                 → null (to be filled by this service)
audit                    → [] (entries appended by each processing stage)
```

### Output Envelope (what's returned)

Same as input, but with four new sections populated:

- **validation_results** — passed/failed, list of failed fields, reasons for each failure
- **matching_results** — matched HS code, confidence, rationale, source (catalog/llm/no_match)
- **decision** — routing decision: auto_approve, hitl_review, or rejected
- **audit** — chronological trail of everything that happened, with timestamps

---

## Pipeline Flow

The main pipeline (`POST /process`) executes in this exact order:

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐     ┌────────────┐
│   Ingest    │────▶│   Validate   │────▶│    Match     │────▶│  Deliver   │
│  (receive   │     │  (always)    │     │  (conditional│     │ (return    │
│   envelope) │     │              │     │   — only if  │     │  enriched  │
│             │     │              │     │   commodity  │     │  envelope) │
│             │     │              │     │   confidence │     │            │
│             │     │              │     │   < threshold│     │            │
└─────────────┘     └──────────────┘     └──────────────┘     └────────────┘
```

### Stage 1: Validation (always runs)

Three checks are performed, in order:

**1a. Schema completeness check**
- `shipment_id.value` must exist and be non-empty
- `recipient_name.value` must exist and be non-empty
- At least one of `commodity_code` or `commodity_desc` must be present

**1b. Confidence threshold check**
- Every field in `extraction` is checked against `processing_instructions.confidence_threshold`
- The threshold comes from the envelope — never hardcoded
- Fields with confidence below threshold are collected with a reason string

**1c. Date validation**
- `ship_date.value` is parsed as ISO 8601 (YYYY-MM-DD)
- Must not be in the future
- Must not be older than 365 days from today

**1d. Decision routing** — based on collected failures:
- No failures → `auto_approve`
- Failures + `hitl_on_failure=true` → `hitl_review`
- Failures + `hitl_on_failure=false` → `rejected`

**1e. Audit** — an AuditEntry is appended to `envelope.audit` with timestamp, service name, result, and details.

### Stage 2: Matching (conditional)

Only runs if `commodity_code` is missing or its confidence is below the threshold.

**2a. Commodity description resolution**
- Uses `commodity_desc.value` if available, otherwise falls back to `commodity_code.value`

**2b. LLM call via Groq API**
- Sends the commodity description + full reference catalog to `llama-3.3-70b-versatile`
- LLM returns a JSON object with: matched_code, match_confidence, rationale, source
- 10-second timeout on the HTTP call

**2c. Graceful degradation**
- If the LLM call fails (timeout, HTTP error, bad JSON, any exception):
  - Sets `matching_results` to no_match
  - Overrides `decision.route` to `hitl_review`
  - Logs an audit entry with `result="error"`
  - Returns normally — **never crashes the pipeline**

**2d. Post-match override**
- Even on success, if the match confidence is below 0.70, overrides route to `hitl_review`
- This catches cases where the LLM found a match but isn't confident enough

**2e. Audit** — an AuditEntry is appended with match details.

### Stage 3: Deliver

The enriched envelope is returned as the HTTP response body. No fields from the original input are modified or removed.

---

## API Endpoints

### `GET /health`

Returns service health and identity.

**Response:**
```json
{
  "status": "ok",
  "service": "document-intelligence",
  "version": "1.0.0"
}
```

### `POST /validate`

Runs validation checks only. No LLM call.

**Request body:** Full Execution Envelope (JSON)

**Response:** Envelope with `validation_results`, `decision`, and `audit` populated.

### `POST /match`

Runs LLM commodity matching only. No validation.

**Request body:** Full Execution Envelope (JSON)

**Response:** If matching was needed, envelope with `matching_results` and `audit` populated. If matching was not needed (commodity_code confidence >= threshold), returns envelope unchanged.

### `POST /process`

Full pipeline: validate → match (conditional) → deliver.

**Request body:** Full Execution Envelope (JSON)

**Response:** Fully enriched envelope with results from all executed stages.

---

## Design Principles

1. **Threshold from envelope, never hardcoded** — `confidence_threshold` is always read from `processing_instructions`. Different clients can send different thresholds without any code change.

2. **Audit is append-only** — Every stage appends to `envelope.audit`. No stage ever clears or replaces the list. This ensures a complete chronological trail.

3. **Business failures are not HTTP errors** — Low confidence scores, invalid dates, and missing commodity codes are expected business outcomes. They return HTTP 200 with a populated `decision` field. Only structurally malformed JSON returns HTTP 422.

4. **Graceful LLM degradation** — The LLM can be down, slow, or return garbage. The service always recovers: routes to human review, logs the error, and returns normally.

5. **Envelope is the unit of work** — Every service function takes an `Envelope` and returns an `Envelope`. No service takes individual fields. This keeps the contract simple and the audit trail intact.

6. **Pure service layer** — Services have zero HTTP imports. They contain pure business logic that's testable without starting a web server.

7. **LLM swap point** — The LLM integration is isolated in `_call_llm()` in `matching.py`. To switch providers, only that function and the underlying call need to change. Everything above it is LLM-agnostic.

---

## Setup & Running

```bash
# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env — add your GROQ_API_KEY, set USE_MOCK_LLM=false for real calls

# Run the service
uvicorn app.main:app --reload

# Run tests (no API key needed — LLM is mocked)
pytest -v
```

---

## What I Would Add Next

- Persistent audit trail (PostgreSQL with asyncpg)
- Multi-tenant configuration store (thresholds and rules per tenant_id)
- Async task queue for batch processing (Celery + Redis)
- OpenTelemetry traces with envelope_id as the span attribute
- Rate limiting per tenant_id
