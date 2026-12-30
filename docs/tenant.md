# Case API tenant provisioning

Production runs one Case API database for one organization. The database is bound to an immutable organization identifier and analyst allowlist before the API serves requests.

Set these variables in the deployment secret environment.

```text
CASE_API_ENV=production
CASE_API_ORGANIZATION=acme-fincrime
CASE_API_ANALYSTS=maker,checker
CASE_API_AUTH_MODE=required
CASE_API_TOKENS=maker:<secret>,checker:<secret>
DATABASE_URL=postgresql+psycopg://...
```

`CASE_API_TOKENS` identities must exactly match `CASE_API_ANALYSTS`. Production rejects shared tokens, optional authentication, missing organization configuration, and missing database configuration during startup.

After the schema migration, the first startup provisions `case_api_organization` only when the database has no cases. A database with legacy cases and no ownership record is rejected. Once provisioned, changing the organization or analyst allowlist causes startup failure. Provision a separate database for a different organization.

All case, graph, evidence, feedback, queue, and export routes use the bound database and provisioned analyst identities. There is no request-level organization override.
