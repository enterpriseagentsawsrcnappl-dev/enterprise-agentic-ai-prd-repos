# Catalogue lookup request flow
This repo has no API routes, so the diagram follows the closest path: a consumer looks up one app by id, reads its template and eval suite, and then loads the matching golden dataset. The catalogue itself is plain data with no side effects. The platform API that would wrap this lookup is outside this repo.

```mermaid
sequenceDiagram
  participant C as "Consumer such as platform API"
  participant K as "REFERENCE_APPS list"
  participant D as "evals/datasets JSON"
  C->>K: find app where id equals requested id
  K-->>C: record with template threat_model architecture eval_suite runbook
  C->>D: open file named after eval_suite
  D-->>C: suite name template description gate and cases
  C-->>C: check suite template matches app template
```
