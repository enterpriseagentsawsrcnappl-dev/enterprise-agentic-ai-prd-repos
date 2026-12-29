# Main control flow of the run trace builder (library, not an agent)
This module is a library with no agent loop, so the diagram shows the control flow of trace(), which turns one run's event rows into waterfall spans. It pairs tool.call.requested with its completion event and emits every other event as its own span. The state names follow the branches in agentic/observability/metrics.py.

```mermaid
stateDiagram-v2
  state "Look up run trace id" as Lookup
  state "Load events ordered by seq" as Load
  state "Pair tool request with completion" as Pair
  state "Emit span for other event" as Emit
  state "Build span list" as Build
  [*] --> Lookup : trace run_id
  Lookup --> NotFound : no run row
  Lookup --> Load : run found
  Load --> Empty : no events
  Load --> Pair : next event is tool call
  Load --> Emit : next event is other kind
  Pair --> Load : open tool or close span
  Emit --> Load : append span
  Load --> Build : events exhausted
  Build --> [*] : run_id trace_id and spans
  Empty --> [*] : empty spans list
  NotFound --> [*] : AppError 404
```
