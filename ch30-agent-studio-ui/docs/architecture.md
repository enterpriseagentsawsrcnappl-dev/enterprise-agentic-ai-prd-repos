# Agent Studio UI architecture

This diagram shows the React control-plane UI: routes guarded by sign-in and permissions, pages that call a single typed API client, and a streaming client for run events. The browser talks only to its own origin, and Vite's dev and preview servers forward `/v1`, `/health`, `/openapi.json` and `/docs` to the platform API in ch26. The session token is the only browser-side state, kept in sessionStorage.

```mermaid
flowchart LR
  Browser["Browser"] --> Main["main.tsx and App.tsx routes"]
  Main --> Guards["RequireAuth and RequirePerm in guards.tsx"]
  Guards --> Shell["AppShell with navigation"]
  Main --> Login["LoginPage"]
  Shell --> Pages["pages workspace knowledge admin learn developer"]
  Pages --> Hooks["useAsync and usePaged hooks"]
  Pages --> Client["api and apiBlob in api client.ts"]
  Pages --> Stream["streamRunEvents in api sse.ts"]
  Login --> Auth["AuthProvider in AuthContext.tsx"]
  Auth --> Session[("sessionStorage token and user")]
  Client --> Session
  Client --> Proxy["Vite dev and preview proxy vite.config.ts"]
  Stream --> Proxy
  Proxy --> API["Platform API ch26 at API_PROXY_TARGET"]
  Container["Dockerfile vite preview port 5173"] -.-> Proxy
```
