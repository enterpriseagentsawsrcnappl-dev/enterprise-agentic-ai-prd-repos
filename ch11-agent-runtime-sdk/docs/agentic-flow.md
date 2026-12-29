# Main control flow of the agent SDK contracts and event store (library, not an agent)

This module contains no agent loop. Its control flow is the set of guards a run passes through: cancellation and token budget checks, a structured-output check on the result, and an event stream that ends at a terminal event type. The states of RunState are listed in the code but transitions are performed by the host runtime.

```mermaid
flowchart TD
  Start["Host step begins"] --> Cancel{"is_cancelled returns true?"}
  Cancel -- yes --> RunCancelled["raise RunCancelled"]
  Cancel -- no --> Budget{"total_tokens plus extra_tokens above token_budget?"}
  Budget -- yes --> Exceeded["raise BudgetExceeded"]
  Budget -- no --> Emit["event calls emit callback"]
  Emit --> Result["AgentResult built by host"]
  Result --> Valid{"validate_result checks answer and citations?"}
  Valid -- no --> ValueErr["raise ValueError"]
  Valid -- yes --> Stored["EventStore emit writes run_events row"]
  Stored --> Terminal{"event_type in TERMINAL set?"}
  Terminal -- yes --> Close["Stream ends for consumers"]
  Terminal -- no --> Start
```
