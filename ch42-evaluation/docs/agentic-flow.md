# Main control flow of the evaluation harness (library, not an agent)
The harness is a library that drives agent templates rather than an agent itself, so this diagram shows its suite loop from dataset load to the release gate. Each case runs the template graph once, reads its output or the approval pause, scores it and moves on. The gate passes only when every metric meets the suite threshold.

```mermaid
stateDiagram-v2
  state "Load JSON suites and hash version" as Load
  state "Build run context and spec" as Ctx
  state "Invoke template graph" as Invoke
  state "Paused at approval gate" as Paused
  state "Read graph output" as Output
  state "Score five metrics" as Score
  state "Aggregate and apply gate" as Gate
  [*] --> Load : load_suites
  Load --> Ctx : each case in suite
  Ctx --> Invoke : pending approvals stub installed
  Invoke --> Paused : next state not empty
  Invoke --> Output : graph finished
  Paused --> Score : output set to approval required
  Output --> Score : output or empty default
  Score --> Ctx : more cases
  Score --> Gate : no cases left
  Gate --> [*] : gate_passed true or false
```
