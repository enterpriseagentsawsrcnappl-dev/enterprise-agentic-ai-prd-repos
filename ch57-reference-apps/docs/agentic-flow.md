# Main control flow of the reference catalogue (library, not an agent)
The module is static data with no agent loop, so the diagram shows the only control flow a consumer runs: select an entry by id, then check that it exists and carries its keys. The catalogue has no transitions of its own, so the states describe how a consumer reads it.

```mermaid
stateDiagram-v2
  state "Module loaded with three records" as Loaded
  state "Select record by id" as Select
  state "Read template and eval suite keys" as Read
  [*] --> Loaded : import catalog
  Loaded --> Select : consumer asks for id
  Select --> NotFound : no matching id
  Select --> Read : id matches
  Read --> [*] : record returned for display or eval
  NotFound --> [*]
```
