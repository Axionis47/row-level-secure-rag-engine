# Row-Level Secure RAG Engine

Build retrieval that enforces tenant and document access rules in the data store before chunks can reach application code or the model.

- Map a verified caller identity to tenant and role memberships on the server. Apply row-level security to the principal used for retrieval and cover every retrieval entry point.
- Keep cached results scoped to the effective authorization context and define what happens to caches when access changes.
- Verify that a junior employee cannot retrieve an executive M&A chunk even under an exact query. Also verify authorized retrieval, cross-tenant isolation, and access removal.

## Required architecture

Use hexagonal architecture (ports and adapters). Keep policy in the domain and coordinate use cases in the application. Keep external I/O in adapters. Dependencies point toward the domain.

Accept a verified principal and search query in the retrieval use case. Require the principal on the search port and enforce it through row-level policies in the database adapter. Pass only authorized results to the response generation adapter.

## Test data

Use excerpts from public SEC 10-K filings for realistic retrieval queries. Seed a fictional M&A memo and a document for a second tenant, each with unique searchable text. Maintain a principal-by-document access matrix with expected results for junior, executive, revoked, and cross-tenant access. [SEC EDGAR search](https://www.sec.gov/search-filings)

## Repository demos

Use synthetic fixtures. Keep credentials and customer data out of version control. Record which checks ran and which integrations require a live environment.
