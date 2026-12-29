# Agent run lifecycle in the platform runtime

This state diagram shows the run states that `AgentRuntime` writes to `agent_runs`, taken from its module docstring and `_execute`. A run that reaches an approval gate is parked in `waiting_approval` and resumed from its LangGraph checkpoint when a human decides. Cancellation and budget limits end the run in a terminal state without a retry.

```mermaid
stateDiagram-v2
  [*] --> queued : POST runs
  queued --> running : worker starts _execute
  running --> waiting_approval : gate interrupt for side-effect action
  waiting_approval --> running : approval decision calls resume
  running --> succeeded : graph returns output
  running --> failed : AppError or BUDGET_EXCEEDED or RUN_CRASHED
  running --> cancelled : cancel_requested seen by check_cancel
  succeeded --> [*]
  failed --> [*]
  cancelled --> [*]
```
