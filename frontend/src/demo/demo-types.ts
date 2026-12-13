import type {
  Amendment,
  Document,
  Evaluation,
  ExtractedFact,
  FeasibilityResult,
  ImpactGraph,
  Obligation,
  RuleReplay,
  Shipment,
  ShipmentWorkspace,
} from '../api/client'

export type DemoCaseId = 'ES-DEMO-001' | 'ES-DEMO-002' | 'ES-DEMO-003'

export type DemoSupplierRecord = {
  id: string
  name: string
  location: string
  lot_or_heat_ref?: string
  invoice_number: string
  quantity: number
  unit: string
  evidence_status: 'verified' | 'partial' | 'unverifiable'
  notes: string
}

export type DemoDocumentFixture = Document & {
  title: string
  issued_date?: string
  issuer: string
  synthetic_notice: 'SYNTHETIC DEMONSTRATION DATA — NOT A REAL TRADE DOCUMENT'
  public_path?: string
  missing_evidence?: boolean
  preview_lines: string[]
  linked_supplier_id?: string
}

export type DemoObligation = Obligation & {
  buyer: string
  source_document_type: string
  required_value?: string
  unit?: string
  applies_if: string
  satisfied_if: string
  effective_from: string
  related_supplier?: string
  related_document?: string
  related_milestones?: string[]
  linked_financial_exposure?: string
}

export type DemoAmendment = Amendment & {
  source_document_id: string
  source_document_label: string
  unchanged_obligations: string[]
  changed_obligation_ids: string[]
  downstream_impacts: string[]
}

export type DemoMilestone = {
  id: string
  name: string
  owner: string
  planned_start: string
  planned_end: string
  actual_date?: string | null
  duration_days: number
  earliest_start: string
  latest_start: string
  slack_days: number
  depends_on: string[]
  status: 'completed' | 'on_track' | 'at_risk' | 'blocked' | 'unverifiable'
  evidence_reference: string
  provenance: 'VERIFIED' | 'USER_INPUT' | 'TYPICAL' | 'UNVERIFIABLE'
}

export type DemoDiscrepancy = {
  id: string
  code: string
  title: string
  severity: 'block' | 'warning' | 'unverifiable'
  expected_value: string
  actual_value: string
  difference: string
  source_document: string
  affected_suppliers: string[]
  affected_obligation_ids: string[]
  implication: string
}

export type DemoSimulatedRule = {
  rule_id: string
  simulation_only: true
  disclaimer: 'SIMULATED RULE — NOT AN OFFICIAL GOVERNMENT NOTIFICATION'
  jurisdiction: string
  hs_scope: string
  destination: string
  effective_from: string
  effective_to: string | null
  notification_reference: string
  official_source: string
  verified_on: string
  applicability_status: 'SIMULATED_ACTIVE' | 'SIMULATED_INACTIVE'
  evidence_required: string[]
  shipment_impact: string
  replay_comparison: RuleReplay
}

export type DemoExposureCategory =
  | 'CONFIRMED_EXPOSURE'
  | 'PROJECTED_EXPOSURE'
  | 'CONDITIONAL_EXPOSURE'
  | 'UNPRICED_RISK'
  | 'UNVERIFIED_INCENTIVE'

export type DemoExposureItem = {
  id: string
  shipment_id: string
  obligation_id?: string
  category: DemoExposureCategory
  exposure_type: 'confirmed_exposure' | 'unpriced_risk' | 'unverified_incentive' | 'verified_incentive'
  currency: string
  amount: string | null
  max_cap_amount?: string | null
  display_label: string
  formula: string
  source_clause: string
  source_document_id: string
  verification_status: string
  calculation_provenance: string
  note: string
}

export type DemoCaseStudy = {
  id: DemoCaseId
  caseNumber: '01' | '02' | '03'
  industry: string
  title: string
  exporterName: string
  exporterLocation: string
  buyerName: string
  destinationLabel: string
  routeLabel: string
  tags: string[]
  challengeSummary: string
  hsNotice: string
  shipment: Shipment
  suppliers: DemoSupplierRecord[]
  documents: DemoDocumentFixture[]
  extracted_facts: ExtractedFact[]
  obligations: DemoObligation[]
  amendments: DemoAmendment[]
  discrepancies: DemoDiscrepancy[]
  milestones: DemoMilestone[]
  feasibility: FeasibilityResult
  tithi: {
    official_rule_status: 'UNVERIFIABLE — OFFICIAL SOURCE REVIEW REQUIRED'
    official_rule_note: string
    simulated_rule: DemoSimulatedRule
  }
  exposures: DemoExposureItem[]
  impact_graph: ImpactGraph
  evaluation: Evaluation
  expectedTotals: {
    supplierTotal: number
    supplierUnit: string
    commercialValue: number
    currency: string
    packingDeclaredUnits: number
    packingExpectedUnits: number
    primaryExposureAmount: number | null
    primaryExposureCurrency: string
  }
}

export function toShipmentWorkspace(study: DemoCaseStudy): ShipmentWorkspace {
  return {
    shipment: study.shipment,
    documents: study.documents,
    extracted_facts: study.extracted_facts,
    obligations: study.obligations,
    amendments: study.amendments,
    feasibility: study.feasibility,
    exposures: study.exposures.map((exp) => ({
      id: exp.id,
      shipment_id: exp.shipment_id,
      obligation_id: exp.obligation_id,
      exposure_type: exp.exposure_type,
      currency: exp.currency,
      amount: exp.amount,
      formula: exp.formula,
      verification_status: exp.verification_status,
      calculation_provenance: exp.calculation_provenance,
      status_reason: exp.display_label,
      notification_reference: exp.source_clause,
    })),
    impact_graph: study.impact_graph,
    evaluation: study.evaluation,
  }
}
