# Main control flow of the Agent Studio playground and sign-in (UI, not an agent)

This state diagram shows the UI's main control flow: signing in, starting a run, following its events, and handling a waiting approval or an expired session. The transitions follow `AuthProvider.login`, `PlaygroundPage.start` and `streamRunEvents`, and a 401 from any call returns the UI to the sign-in state.

```mermaid
stateDiagram-v2
  [*] --> SignedOut
  SignedOut --> SigningIn : submit login form
  SigningIn --> SignedOut : error shown
  SigningIn --> SignedIn : token and user stored in sessionStorage
  SignedIn --> Submitting : start run with Idempotency-Key
  Submitting --> Streaming : 202 run accepted
  Submitting --> SignedIn : error shown
  Streaming --> WaitingApproval : run.waiting_approval
  WaitingApproval --> Streaming : run resumes after decision
  Streaming --> Reconnecting : stream error or closed without terminal
  Reconnecting --> Streaming : retry with after cursor
  Reconnecting --> Finished : retries exhausted then run record read
  Streaming --> Finished : run.succeeded or run.failed or run.cancelled
  Finished --> SignedIn : show answer and citations
  SignedIn --> SignedOut : logout or 401 unauthorized event
```
