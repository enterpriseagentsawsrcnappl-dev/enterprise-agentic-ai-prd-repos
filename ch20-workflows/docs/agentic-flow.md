# Agent loop of the workflow graph with its approval gate (LangGraph)

The workflow agent is a fixed LangGraph chain of six nodes. Routing after plan and after the gate depends on whether an action exists, and the gate can interrupt the graph until a human decides. A rejected or expired approval reaches execute but makes no tool call, and the graph then summarizes.

```mermaid
stateDiagram-v2
  [*] --> classify
  classify --> lookup
  lookup --> plan
  plan --> approval_gate : action present
  plan --> summarize : no action
  approval_gate --> Paused : pending row and interrupt
  Paused --> approval_gate : resumed after decision
  approval_gate --> execute : action present
  approval_gate --> summarize : no action
  execute --> summarize : approved runs tool or rejected result
  summarize --> [*]
```
