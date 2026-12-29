# Main control flow of bearer token verification and rate limiting (library, not an agent)

This state diagram shows what happens to one bearer token and then to the tenant's request count, as implemented in `verify_token` and `RateLimiter.hit`. A token must pass signature, issuer, audience and expiry checks before it becomes a principal with permissions. The limiter counts each request in a Redis window and switches to the in-process window when Redis fails.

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
