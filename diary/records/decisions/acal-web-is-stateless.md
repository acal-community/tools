---
{
  "date": "2026-07",
  "id": "acal-web-is-stateless",
  "kind": "decision",
  "level": "principle"
}
---
## acal-web-is-stateless (July 2026) (→ ADR-0006)

The planned web UI (FastAPI + Jinja2 + HTMX) persists nothing. Policies and decision profiles
are uploaded and downloaded; neither is stored server-side. No database.

**WHY**: Two reasons, and the second is the real one.

Deployment: no DB means one process, `pip install` + `uvicorn`, ~60MB resident — it runs on a
Pi or a $5 VPS, which was a stated requirement.

Security: the documents this tool handles are **customers' authorization rules**. They describe
exactly who can reach what. A server that never stores them cannot leak them, and that property
is far cheaper to design in at the first commit than to retrofit after someone asks where their
policies are kept.

Stack rationale: FastAPI because the endpoint the web form POSTs to *is* the batch API,
auto-documented — the batch story falls out of the UI work rather than being a second parallel
implementation. HTMX because it is one script tag: no npm, no bundler, no Node in the deploy
path. Pyodide/WASM was considered and rejected — `cedarpy` is a Rust extension and Pyodide
cannot load arbitrary compiled wheels. Streamlit was rejected for ~300MB of dependencies and no
usable API.