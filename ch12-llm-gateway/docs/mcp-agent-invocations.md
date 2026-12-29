# MCP agent invocations in the LLM gateway (none in this chapter, closest path shown)

This chapter has no MCP client and no tool call, so the closest invocation path is a model call. A caller passes a RunContext, messages, a purpose and a classification to LLMGateway.invoke, and the classification decides whether the call can reach the cloud provider. No approval check exists on this path; the only gate is the classification routing rule.

```mermaid
sequenceDiagram
  participant Agent as "Agent loop (outside this chapter)"
  participant GW as "LLMGateway.invoke"
  participant Route as "route classification"
  participant Model as "Model chosen"
  Agent->>GW: invoke(ctx, messages, purpose, classification)
  GW->>Route: route(classification)
  alt classification in public internal confidential and azure_openai
    Route-->>GW: AzureChatOpenAI and deployment name
  else restricted or other provider
    Route-->>GW: OfflineChatModel local stand-in
  end
  GW->>Model: invoke(messages)
  Model-->>GW: text
  GW-->>Agent: text
```
