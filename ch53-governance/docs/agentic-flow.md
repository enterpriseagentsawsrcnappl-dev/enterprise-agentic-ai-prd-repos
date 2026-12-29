# Main control flow of the audit log (library, not an agent)
AuditLog is a library class with no agent loop, so the diagram shows the control flow of its list and export_csv methods. Both read the same table, clamp their inputs, and stop at either a page with an optional next cursor or a CSV string. The write path has no branches and is shown as a single transition.

```mermaid
stateDiagram-v2
  state "Clamp limit" as Clamp
  state "Decode keyset cursor" as Cursor
  state "Query newest first" as Query
  state "Trim page and set next cursor" as Page
  state "Query up to 5000 rows" as ExportQuery
  state "Write CSV header and rows" as Csv
  [*] --> Clamp : list
  Clamp --> Cursor : cursor supplied
  Clamp --> Query : no cursor
  Cursor --> Query : created_at and id bound
  Query --> Page : rows fetched with limit plus one
  Page --> [*] : items and next_cursor
  [*] --> ExportQuery : export_csv
  ExportQuery --> Csv : rows fetched
  Csv --> [*] : CSV text returned
```
