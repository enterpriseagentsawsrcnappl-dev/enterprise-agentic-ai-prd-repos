# Reference application catalogue architecture
The chapter is a static catalogue: REFERENCE_APPS is a list of three app records, each naming a template, a threat model, an architecture summary, an eval suite and a runbook. The eval suite names match the JSON datasets in evals/datasets, and the template names match the agent templates in the evaluation chapter. The platform API that reads the catalogue is not in this repo.

```mermaid
flowchart TD
  Catalog["REFERENCE_APPS in agentic/reference/catalog.py"] --> Apps["three app records research workflow knowledge"]
  Apps --> Template["template name research workflow or knowledge"]
  Apps --> Suite["eval_suite name"]
  Apps --> Runbook["runbook steps as text"]
  Suite --> Datasets[("evals/datasets JSON files")]
  Template --> Templates["agent templates in chapter 42 TEMPLATES"]
  Datasets --> Harness["golden-set harness in chapter 42"]
  Templates --> Harness
  Apps --> Platform["platform API reading the catalogue outside this repo"]
```
