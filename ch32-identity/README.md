# ch32-identity

**Book chapter 32: Agent Identity, Authentication and Delegated Authorization.** JWT issuance and verification, PBKDF2 password hashing, RBAC roles and clearance, and rate limiting.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Client["Client or UI"] --> Api["Platform API deps.py in ch26"]
  Api --> Auth["auth.py verify_token issue_token hash_password"]
  Auth --> Rbac["rbac.py permissions_for allowed_classifications"]
  Auth --> Settings["agentic-core Settings jwt secret issuer audience"]
  Api --> Limiter["ratelimit.py RateLimiter hit"]
  Limiter --> Redis[("Redis fixed window counter")]
  Limiter --> Local["in-process window local stand-in"]
  Rbac --> Tables["ROLE_PERMISSIONS and ROLE_CLEARANCE tables"]
  Rbac --> Ch24["ch24 KnowledgeService search filters by clearance"]
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant C as "Client"
  participant API as "Platform API deps and auth route"
  participant Auth as "auth.py"
  participant RB as "rbac.py"
  participant RL as "RateLimiter"
  C->>API: POST v1 auth login username password
  API->>Auth: verify_password against stored pbkdf2 hash
  Auth-->>API: true
  API->>Auth: issue_token sub tid roles exp
  Auth-->>API: HS256 JWT and ttl seconds
  API-->>C: access token
  C->>API: request with Bearer token
  API->>Auth: verify_token iss aud exp iat sub
  Auth->>RB: permissions_for roles
  RB-->>Auth: permission set
  Auth-->>API: Principal
  API->>RL: hit tenant key and limit
  alt within limit
    RL-->>API: allowed with remaining count
    API-->>C: route response
  else over limit
    RL-->>API: denied
    API-->>C: 429 RATE_LIMITED
  end
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  [*] --> TokenReceived
  TokenReceived --> Rejected : jwt decode fails and TokenError raised
  TokenReceived --> PrincipalBuilt : claims valid and roles mapped to permissions
  PrincipalBuilt --> RedisCounted : hit with redis incr
  PrincipalBuilt --> LocalCounted : redis unavailable so in-process window
  RedisCounted --> Allowed : count within limit
  RedisCounted --> Limited : count above limit
  LocalCounted --> Allowed : count within limit
  LocalCounted --> Limited : count above limit
  Rejected --> [*]
  Allowed --> [*]
  Limited --> [*]
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant C as "Client"
  participant Deps as "deps require tools invoke"
  participant Auth as "auth.py verify_token"
  participant Route as "tools route invoke_tool"
  participant GW as "ToolGateway invoke"
  C->>Deps: POST v1 tools name invoke with Bearer token
  Deps->>Auth: verify_token
  Auth-->>Deps: Principal with roles and permissions
  Deps->>Deps: check tools invoke permission
  Deps-->>Route: principal
  Route->>Route: RunContext with permissions and allowed_classifications
  Route->>GW: invoke ctx tool arguments
  GW-->>Route: ToolOutcome after policy decision ch33
  Route-->>C: outcome as dict
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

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

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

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
