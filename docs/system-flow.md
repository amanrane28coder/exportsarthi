# System Flow

> ExportSarthi, Working-branch baseline `5ce1113`. AI proposes. Evidence verifies. Deterministic computation decides. Unknown = UNVERIFIABLE, never fake READY.


```mermaid
flowchart TD
  A[Create shipment] --> B[Upload PO / invoice / packing / email]
  B --> C[Vachan extraction with evidence quote]
  C --> D{Human confirm?}
  D -- No --> C
  D -- Yes --> E[Obligations + amendments]
  E --> F[Feasibility + Impact Graph]
  F --> G[Tithi rules as-of date]
  G --> H[Money-at-risk]
  H --> I{Ready to file?}
  I -- READY --> J[Corrected docs / handoff]
  I -- NOT READY --> K[Ranked fixes]
  I -- NEEDS REVIEW --> L[Unverifiable items listed]
  K --> B
```
