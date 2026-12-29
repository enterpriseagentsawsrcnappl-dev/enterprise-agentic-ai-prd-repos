# Request flow of one workflow request with an approval pause

This chapter has no HTTP routes, so the sequence starts at a host call that invokes the workflow graph with a message and a thread id. The graph runs classify and lookup through the ToolGateway, then plans an action. If the action is side-effecting, the approval gate creates a pending approval and the graph pauses, and a later host call decides the approval and resumes the graph. The response carries the summary, the action status and the approval record.

```mermaid
sequenceDiagram
  participant Host as "Host API (outside this chapter)"
  participant WG as "workflow graph"
  participant TG as "ToolGateway"
  participant AP as "ApprovalService"
  participant LLM as "LLMGateway"
  Host->>WG: invoke with message and thread_id run_id
  WG->>TG: invoke tickets.search with approved false
  TG-->>WG: ToolOutcome with tickets
  WG->>WG: plan action from intent
  alt no action needed
    WG->>LLM: summarize facts
  else side-effecting action
    WG->>AP: get_or_create by gate_key
    alt approval still pending
      AP-->>WG: pending row created
      WG-->>Host: graph paused with interrupt and waiting_approval
      Host->>AP: decide approve or reject
      Host->>WG: resume with decision
    end
    WG->>TG: invoke action tool with approved true when approved
    TG-->>WG: ToolOutcome or rejected result
    WG->>LLM: summarize facts
  end
  WG->>WG: remember_episode and build output
  WG-->>Host: answer, citations, action, approval
```
