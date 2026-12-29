# Agent loop of the hub runtime and the knowledge template (LangGraph)

The run moves through a status machine held by AgentRuntime, and the knowledge template is a fixed LangGraph chain of five nodes inside the running state. The research template adds plan and synthesize nodes, and the Strands path skips the graph and uses its own tool loop. The waiting_approval status is set only by a workflow gate, which chapter 20 provides.

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running : worker runs _execute
  state running {
    [*] --> recall
    recall --> retrieve
    retrieve --> answer
    answer --> verify
    verify --> remember
    remember --> [*]
  }
  running --> waiting_approval : gate interrupt in workflow template
  waiting_approval --> running : resume with decision
  running --> succeeded : graph returns output
  running --> failed : AppError or BudgetExceeded or worker crash
  running --> cancelled : RunCancelled
  succeeded --> [*]
  failed --> [*]
  cancelled --> [*]
```
