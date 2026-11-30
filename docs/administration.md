# Administration guide

Who can do what, how users and roles are managed, and how to configure
the catalog, issuer portals, and source verifiers without touching code.
Session/CSRF internals live in [security.md](security.md); this page is
the operator's view.

## Roles and access

Roles are Django groups with a cumulative hierarchy
(`admin` ⇒ `reviewer` ⇒ `viewer`), resolved in
`core/permissions.py`. Superusers bypass group checks.

| Area | viewer | reviewer | admin |
| --- | --- | --- | --- |
| Documents: list, queue, gallery, detail, original/thumbnail | ✅ | ✅ | ✅ |
| Upload certificates | ✅ | ✅ | ✅ |
| Review actions (edit, approve, reject, re-extract, teach alias, verify source) | — | ✅ | ✅ |
| Bulk review | — | ✅ | ✅ |
| Reports: list, detail, download | ✅ | ✅ | ✅ |
| Catalog: equivalence table (read) | ✅ | ✅ | ✅ |
| Catalog: entity/exam/alias/equivalence edits | — | ✅ | ✅ |

Editing an equivalence or an entity's `date_order` recomputes the stored
derived values (CEFR, UV L2 equivalence, dates, reasons, duplicate flags) of
every non-finalized certificate in scope and reports the counts
(`updated` / `unchanged` / approved drift) in the success message. Approved
certificates are never changed implicitly; use the commands below to audit
and optionally update them:

```bash
docker compose exec app python manage.py recompute_derived --dry-run
docker compose exec app python manage.py recompute_derived --exam <id> --entity <id>
docker compose exec app python manage.py recompute_derived --include-approved
```

`load_official_cefr_rules --reclassify` uses the same recompute path and
accepts `--include-approved` for audited updates of approved rows.
| Issuer learning: format profiles, field aliases, convocatorias | — | ✅ | ✅ |
| Verifier configs (`/verifier-configs/`) | — | ✅ | ✅ |
| Verifier `auth` block (credential env-var wiring) | — | read-only | ✅ |
| Users & roles (`/users/`) | — | — | ✅ |
| Program settings (`/admin-panel/configuracion/`) | — | — | ✅ |
| Document deletion (single / all) | — | — | ✅ |
| Django admin (`/admin/`) | — | — | ✅ |

A signed-in user with no role gets HTTP 403 on application pages.

## Managing users

`/admin-panel/usuarios/` (admin only) links to `/users/`:

- **Create** (`/users/new/`): username, email, initial password
  (validated with Django's password validators), one role.
- **Edit** (`/users/<id>/`): role, email, activate/deactivate, reset
  password. Self-deactivation and removing your own admin role are
  guarded; the system refuses to leave zero active admins.
- Creation and role/password changes are logged (`user_created`,
  `user_updated`, `user_password_reset`).

Roles are seeded idempotently with
`python manage.py seed_roles` (deploy already runs it).

## Admin panel sections

`/admin-panel/` is the landing page; visibility follows the table above.

| Section | Path | Who | What it does |
| --- | --- | --- | --- |
| Aprendizaje del emisor | `/admin-panel/aprendizaje/` | reviewer+ | Links to the four issuer-learning tools below. |
| Usuarios y acceso | `/admin-panel/usuarios/` | reviewer+ (links gated inside) | User/role management. |
| Configuración del programa | `/admin-panel/configuracion/` | admin | Runtime-editable `APP_*` settings; see below. |

### Aprendizaje del emisor tools

| Tool | Path | Purpose |
| --- | --- | --- |
| Perfiles de formato | `/documents/format-profiles/` | Learned layout anchors per entity/exam/year; deactivate or re-score a cohort. |
| Aliases de campos | `/documents/field-aliases/` | Printed label variants learned from approved certs; activate/deactivate/reject. |
| Verificadores por emisor | `/verifier-configs/` | Data-driven source-verification rules; see below. |
| Convocatorias | `/documents/convocatorias/` | Admission periods; creating a new one closes the previous by default (concurrent periods optional), with manual close/reopen and document reassignment. See `docs/intake.md` "Convocatorias". |

## Runtime-editable settings

`/admin-panel/configuracion/` (admin) edits a subset of `APP_*`
parameters without redeploying: Ollama URL/model/timeouts/retries,
fallback model, OCR settings, Paperless/n8n endpoints and timeouts,
confidence and format thresholds, feature flags, inbox/sync timings —
including the watched inbox folders themselves (`inbox_dir`,
`inbox_extra_dirs`, `inbox_exclude_names`, `inbox_recursive`,
`inbox_poll_seconds`, `inbox_settle_seconds`, `inbox_max_attempts`). Inbox path changes apply
to the `watcher` service on its next poll because it shares the settings
cache; the path must exist inside the watcher container (mount local
directories or network shares there — see `docs/operations.md`).
`allowed_networks` (CIDR list) restricts which IP ranges can reach the
web UI at all — see `docs/security.md`.

How it works:

- Saving writes a `core.ProgramSetting` row and mirrors the value into
  the shared cache; all gunicorn workers pick it up immediately — no
  restart.
- Values are coerced to the type of the environment default and
  validated per field; invalid input is rejected per key.
- Each overridden row shows an `override` badge and a **restablecer**
  button; **Restablecer todos** clears every override.
- Overrides persist across restarts (DB wins over `.env`).

Not everything is hot-editable: secrets, DB/infra settings, and anything
consumed at process start still require `.env` + redeploy. The page
marks non-editable keys.

## Adding a new issuer entity

Reviewer or admin, no code changes:

1. **Catalog → Añadir entidad** (`/catalog/entities/new/`):
   name, aliases (comma-separated), first exam (name + language), and
   optional UV L2 equivalence rows (level + optional score band).
   Additional exams/aliases/equivalences are added from the entity
   detail page (`/catalog/entities/<id>/`).
2. **Issuer portal URL**: on the entity detail page ("Datos de la
   entidad") or at creation, set *Portal de verificación* to the
   issuer's public verification page (must be `http(s)`). Reviewers
   see it as a "Consultar en el portal del emisor" link on the
   certificate detail page; it is also seeded for known issuers via
   `seed_catalog` (`ENTITY_PORTAL_URLS`).
3. If the entity uses day-first vs month-first dates on its
   certificates, set *Orden de fechas en certificados* on the same
   form — extraction uses it to disambiguate dates.

## Configuring a source verifier

`/verifier-configs/` (reviewer+; the `auth` block is admin-only)
stores per-issuer verification rules as data. A certificate is checked
against the config whose `host` matches its `verification_url` host;
entity-scoped rows take precedence over host-global rows.

Fields:

| Field | Meaning |
| --- | --- |
| `host` | Domain (or parent domain) to match. |
| `entity` | Optional entity scope; empty = any entity on that host. |
| `url_template` | Verification URL; `{code}`, `{document_id}`, `{url}` placeholders. Must be http(s) on the same host. |
| `code_pattern` | Optional regex to recognize the issuer's code format. |
| `http_method` | `GET` (default) or `POST`. |
| `params_template` | Query/form fields for POST, e.g. `code={code}&id={document_id}`. |
| `body_template` | JSON body for POST, same placeholders. |
| `success_criteria` | JSON: `{"markers": [...], "require_pdf": true}` or `{"json_success_path": "a.b", "json_success_value": "V"}`. |
| `outcome_map` | JSON reclassifying responses, e.g. `{"not_found": "not_shared"}` → review reason `source_not_shared`. |
| `source_document_parser` | `pdf_text`, `json_fields`, or `html_fields` — how to read a returned source document for field comparison. |
| `source_field_patterns` | JSON: `{field: regex-with-one-group}` for `pdf_text`/`html_fields`, or `{field: "dotted.json.path"}` for `json_fields`. |
| `timeout_seconds` | 1–120 s. |
| `is_active` | Disabled configs are ignored. |
| `auth` | **Admin only.** JSON referencing credential env vars — never secret values: `{"type": "env", "username_env": "...", "password_env": "..."}` (HTTP Basic) or `{"type": "api_key", "key_env": "...", "header": "...", "prefix": "..."}`. Missing env vars yield `auth_not_configured` without sending the request; evidence records only the variable names. |

Reviewers editing a config that has `auth` see it read-only and their
saves preserve it.

### Credential env vars

1. Admin sets the `auth` block in `/verifier-configs/` naming the env
   vars (e.g. `"key_env": "CAMBRIDGE_RVS_API_KEY"`).
2. Add the actual values to `.env` on the host.
3. Recreate the app container so it picks them up:
   `docker compose up -d app watcher`.

Until the vars exist, verification reports `auth_not_configured` and
the certificate stays `self_reported` with a review reason — nothing
fails silently.

### Dedicated code verifiers

Some issuers are verified by code, not config rows — resolved by host
in `documents/services/verifiers.py::_VERIFIERS`: UV/GVA, Goethe,
Cervantes CSV, SIELE, CELU, CILS, and telc. Institutional portals
(Cambridge RVS, IELTS, PTE, OET, Trinity, TOEFL, FEI TCF, TestDaF)
currently have no automated verifier; their consultation links appear
via `Entity.verification_portal_url` for manual checks. Adding a new
dedicated verifier means a code change — prefer `VerifierConfig` rows
whenever the issuer's contract fits the generic engine.
