# Identity architecture

This diagram shows the three identity modules in this chapter: password hashing and HS256 token handling in `auth.py`, role and clearance tables in `rbac.py`, and the per-tenant limiter in `ratelimit.py`. The platform API in ch26 is the consumer that wires these together, and the limiter falls back to an in-process window when Redis is unavailable. Settings such as the JWT secret come from `agentic-core`.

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
