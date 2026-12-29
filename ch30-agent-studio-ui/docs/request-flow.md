# Request flow of a playground run

This sequence follows a user who starts a run in the Playground page: the page posts the run with an idempotency key, then follows the run's event stream until it reaches a terminal event. If the stream ends without one, the page reads the run record once to show its final state. The UI only calls the platform API, so the agent and tools are behind the API boundary.

```mermaid
sequenceDiagram
  participant U as "User"
  participant P as "PlaygroundPage"
  participant Api as "api client api"
  participant S as "streamRunEvents"
  participant Proxy as "Vite proxy"
  participant Plat as "Platform API ch26"
  U->>P: submit message and collection ids
  P->>Api: POST v1 agents id runs with Idempotency-Key
  Api->>Proxy: fetch with Bearer token
  Proxy->>Plat: forward request
  Plat-->>Proxy: 202 run
  Proxy-->>P: run status queued
  P->>S: follow run id with after cursor
  S->>Proxy: GET v1 runs id events stream
  Plat-->>S: SSE frames with id event_type data
  S-->>P: onEvent updates timeline and status
  Note over P,S: reconnects use after cursor up to 8 times
  S-->>P: terminal event name
  P->>Api: GET v1 runs id if stream had no terminal frame
  P-->>U: answer and citations
```
