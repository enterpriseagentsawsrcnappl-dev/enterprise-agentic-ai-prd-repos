# Main control flow of the LLM gateway invoke (library, not an agent)

This module is a gateway, not an agent, so it has no reasoning loop. Its control flow is one invoke call: guard checks, a bounded retry loop over the chosen model, an optional offline fallback for cloud-eligible classifications, and usage accounting before the text is returned. Budget errors are re-raised at once and are never retried.

```mermaid
flowchart TD
  Start["invoke called"] --> Guards{"cancelled or over token budget?"}
  Guards -- "cancelled" --> Cancel["raise RunCancelled"]
  Guards -- "over budget" --> Budget["raise BudgetExceeded"]
  Guards -- "ok" --> Route["route classification to model"]
  Route --> Attempt["attempt model.invoke, up to 3 times"]
  Attempt --> Result{"provider returned?"}
  Result -- "yes" --> Record["add usage and emit model.call.completed"]
  Result -- "BudgetExceeded" --> Budget
  Result -- "other error" --> Backoff["log warning and sleep"]
  Backoff --> More{"attempts left?"}
  More -- "yes" --> Attempt
  More -- "no" --> Eligible{"cloud eligible and not offline model?"}
  Eligible -- "yes" --> Fallback["offline fallback, fallback_used true"]
  Eligible -- "no" --> Unavailable["raise AppError 503"]
  Fallback --> Record
  Record --> Return["return text"]
```
