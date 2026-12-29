# Main control flow of the connector lifecycle in ConnectorService (library, not an agent)

ConnectorService is a library component, not an agent, so this diagram shows its status lifecycle rather than an agent loop. A connector becomes enabled only after a successful test, and sync is allowed only while it is enabled. A failed test moves the connector to error, and a later successful test returns it to configured.

```mermaid
stateDiagram-v2
  [*] --> configured : create after egress check
  configured --> configured : test ok
  configured --> error : test fails
  configured --> enabled : set_enabled true after ok test
  enabled --> enabled : test ok or sync
  enabled --> error : test fails
  enabled --> disabled : set_enabled false
  disabled --> enabled : set_enabled true after ok test
  error --> configured : test ok
```
