# ch32-identity

**Book chapter 32: Agent Identity, Authentication and Delegated Authorization.** JWT issuance and verification, PBKDF2 password hashing, RBAC roles and clearance, and rate limiting.

## Contents

| File | Purpose |
|---|---|
| `agentic/identity/auth.py` | Authentication: password hashing and bearer-token validation. |
| `agentic/identity/ratelimit.py` | Per-tenant request rate limiting (denial-of-wallet control). |
| `agentic/identity/rbac.py` | Role-based permissions (RBAC). Coarse API gates; OPA adds attribute-based checks per tool and data action. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Third-party dependencies (pinned)

- `pyjwt==2.15.1`
- `redis==8.2.1`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch32-identity
```

## Tests

15 unit tests in `tests/unit/`.

```bash
cd ch32-identity
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.
