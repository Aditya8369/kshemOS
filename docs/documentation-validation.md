# Documentation and API contract validation

Run the offline documentation validator from the repository root:

~~~sh
python scripts/validate_docs.py
~~~

The command checks repository-relative Markdown links in `README.md`, `docs/**/*.md`, and `backend/docs/**/*.md`. It compares **explicitly opted-in** endpoint references and request examples against FastAPI's locally generated OpenAPI specification (`app.openapi()`). It performs no external-link requests. Diagnostics use `file:line: message` so CI can identify the source of each failure.

External sites, mail links, and root-relative application URLs such as `/docs` are not treated as repository files.

## Validated route tables

To validate an API route table, place the marker `<!-- api-routes:check -->` immediately above it. Rows with HTTP method in column one and route in column two will be checked against OpenAPI until the next blank line.

~~~md
<!-- api-routes:check -->
| Method | Path |
| --- | --- |
| POST | /api/items/{item_id} |
~~~

Unmarked route tables are treated as explanatory to avoid reporting legacy illustrative routes as contracts.

## Validated request examples

Use a fenced `api-contract` block to check a request's HTTP method, route, and optional JSON body:

~~~md
```api-contract
POST /api/url-check/analyze
{"url":"https://example.invalid"}
```
~~~

The first nonblank line must be `METHOD /api/path`. If a JSON body follows, the validator checks it against the registered OpenAPI request schema, including required fields, basic types, enums, arrays and disallowed extra fields. Concrete IDs in URLs match OpenAPI parameterized routes, e.g. `{item_id}`.

Use an `api-illustrative` fence or `api-contract skip` to explicitly indicate an incomplete, fictional or non-contract example. Other code fences, Markdown prose and ordinary inline API mentions are not automatically treated as contractual examples.

This is structural schema validation, not API execution, authorization checking or full business-rule validation. No server is started and no external links are fetched.

## Local commands

From the repository root:

~~~sh
python -m pytest tests/test_validate_docs.py -q
python scripts/validate_docs.py --links-only
python scripts/validate_docs.py
~~~

Install `backend/requirements.txt` first when generating OpenAPI from the real application. For isolated, reproducible validation without backend imports, provide a previously generated local JSON file:

~~~sh
python scripts/validate_docs.py --openapi openapi.json
~~~

New documented API routes and request examples should opt in using the marker or fence above. Avoid tagging conceptual pseudocode as an actual API contract.
