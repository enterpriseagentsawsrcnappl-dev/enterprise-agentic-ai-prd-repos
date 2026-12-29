# Request flow of login and an authenticated call

This sequence shows the two identity steps the platform API performs: exchanging a password for a token, and then verifying that token on a later request. Permissions are derived from roles on every request, and the tenant rate limit is counted before the route runs. The API and its database lookup belong to ch26; this chapter supplies the functions in between.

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
