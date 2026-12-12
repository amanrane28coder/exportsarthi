# Shipment Lifecycle

> ExportSarthi, Working-branch baseline `5ce1113`. AI proposes. Evidence verifies. Deterministic computation decides. Unknown = UNVERIFIABLE, never fake READY.


```mermaid
stateDiagram-v2
  [*] --> Created
  Created --> DocumentsUploaded
  DocumentsUploaded --> ObligationsProposed
  ObligationsProposed --> Confirmed: human confirms
  ObligationsProposed --> Rejected: human rejects
  Confirmed --> Amended: buyer amendment confirmed
  Amended --> Confirmed
  Confirmed --> FeasibilityChecked
  FeasibilityChecked --> AtRisk: delay event confirmed
  AtRisk --> FeasibilityChecked: replan
  FeasibilityChecked --> ReadyToFile
  FeasibilityChecked --> NeedsReview: unverifiable
  ReadyToFile --> [*]
```
Demo shipments: Al Noor (simulated), S.S. Mills (published court case), GeM tender (public tender). Labels mandatory, none is a customer.
