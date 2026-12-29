# Main control flow of the ToolGateway invoke (library, not an agent)

ToolGateway is a library component, not an agent, so this diagram shows the states one tool call passes through rather than a reasoning loop. A call is rejected before any record is written when the tool is unknown or the arguments fail schema or size checks. Every other call ends in one of four outcomes, and each of those outcomes is recorded and audited.

```mermaid
stateDiagram-v2
  [*] --> Lookup
  Lookup --> Rejected : unknown tool 404
  Lookup --> Denied : tool disabled
  Lookup --> ValidateArgs : tool enabled
  ValidateArgs --> Rejected : schema or size error 400 or 413
  ValidateArgs --> PolicyCheck : arguments valid
  PolicyCheck --> ApprovalRequired : only approval_required reason
  PolicyCheck --> Denied : deny
  PolicyCheck --> Execute : allow
  Execute --> Failed : timeout or exception or invalid output
  Execute --> Succeeded : output validated
  ApprovalRequired --> Recorded : tool_invocations and audit
  Denied --> Recorded : tool_invocations and audit
  Failed --> Recorded : tool_invocations and audit
  Succeeded --> Recorded : tool_invocations and audit
  Recorded --> [*]
  Rejected --> [*] : AppError raised
```
