CREATE TABLE IF NOT EXISTS migrations (
  id TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shipments (
  id TEXT PRIMARY KEY,
  shipment_reference TEXT NOT NULL UNIQUE,
  canonical_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY,
  shipment_id TEXT NOT NULL,
  document_type TEXT NOT NULL,
  filename TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  storage_reference TEXT,
  original_text TEXT,
  processing_status TEXT NOT NULL,
  uploaded_at TEXT NOT NULL,
  FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS extracted_facts (
  id TEXT PRIMARY KEY,
  shipment_id TEXT NOT NULL,
  document_id TEXT,
  fact_json TEXT NOT NULL,
  FOREIGN KEY (shipment_id) REFERENCES shipments(id),
  FOREIGN KEY (document_id) REFERENCES documents(id)
);

CREATE TABLE IF NOT EXISTS obligations (
  id TEXT PRIMARY KEY,
  shipment_id TEXT NOT NULL,
  obligation_json TEXT NOT NULL,
  FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS amendments (
  id TEXT PRIMARY KEY,
  shipment_id TEXT NOT NULL,
  amendment_json TEXT NOT NULL,
  FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS statutory_rules (
  id TEXT PRIMARY KEY,
  rule_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dependencies (
  id TEXT PRIMARY KEY,
  shipment_id TEXT NOT NULL,
  dependency_json TEXT NOT NULL,
  FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS financial_exposures (
  id TEXT PRIMARY KEY,
  shipment_id TEXT NOT NULL,
  exposure_json TEXT NOT NULL,
  FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS evaluations (
  id TEXT PRIMARY KEY,
  shipment_id TEXT NOT NULL,
  evaluated_at TEXT NOT NULL,
  evaluation_json TEXT NOT NULL,
  FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS audit_events (
  id TEXT PRIMARY KEY,
  shipment_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  previous_value TEXT,
  new_value TEXT,
  actor TEXT NOT NULL,
  timestamp TEXT NOT NULL,
  evidence_reference TEXT,
  FOREIGN KEY (shipment_id) REFERENCES shipments(id)
);
