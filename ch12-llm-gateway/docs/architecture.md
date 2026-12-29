# Architecture of the LLM gateway and offline model

This diagram shows LLMGateway in `agentic/llm/gateway.py` and how it routes a call by data classification to either the Azure OpenAI chat deployment or the offline model. The offline model in `agentic/llm/offline.py` is a local stand-in that answers by extraction, not by a language model. Usage and budget state are carried in the RunContext from the agent SDK contracts, and failures surface as AppError with a stable code.

```mermaid
flowchart LR
  Caller["Platform service caller (outside this chapter)"] --> GW["LLMGateway in gateway.py"]
  GW --> Cfg["Settings from agentic-core config"]
  GW --> Ctx["RunContext from agent_sdk contracts"]
  GW --> Route{"route by classification"}
  Route -- "azure_openai and cloud eligible" --> Az["AzureChatOpenAI client"]
  Route -- "otherwise or restricted" --> Off["OfflineChatModel local stand-in"]
  Az --> Cloud["Azure OpenAI chat deployment"]
  GW -. "fallback after retries" .-> Off
  GW --> Err["AppError 503 MODEL_PROVIDER_UNAVAILABLE"]
  GW --> Obs["span and logger from agentic-core observability"]
```
