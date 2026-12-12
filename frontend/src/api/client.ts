export type HealthResponse = {
  status: 'ok' | 'degraded'
  service: string
  version: string
  database?: 'connected' | 'unavailable' | 'not_configured'
  storage?: 'connected' | 'unavailable' | 'not_configured'
}

export type ShipmentCreate = {
  shipment_reference?: string
  buyer_name: string
  seller_name?: string
  product_description: string
  hs_code?: string
  destination_country: string
  port_of_loading?: string
  incoterm?: string
  currency?: string
  quantity?: string
  quantity_unit?: string
  contract_value?: string
  expected_delivery_date?: string
  latest_shipment_date?: string
  payment_terms?: string
}

export type Shipment = ShipmentCreate & {
  id: string
  created_at: string
  updated_at: string
}

export type SourceReference = {
  document_id: string
  page_number?: number
  start_character?: number
  end_character?: number
  quoted_text: string
  normalized_bbox?: number[]
  cell_reference?: string
  location_label?: string
}

export type ExtractedFact = {
  id: string
  field_name: string
  proposed_value?: unknown
  normalized_value?: unknown
  confidence?: number
  verification_status: string
  source?: SourceReference
}

export type Obligation = {
  id: string
  obligation_type: string
  requirement: string
  severity: 'block' | 'warning' | 'info'
  confirmation_status: 'proposed' | 'confirmed' | 'rejected' | 'superseded' | 'needs_review'
  fulfilment_status: 'satisfied' | 'unsatisfied' | 'unverifiable'
  evidence_required?: string[]
  source?: SourceReference
}

export type FulfilmentReviewRequest = {
  status: 'satisfied' | 'unsatisfied'
  evidence_document_id: string
  quoted_text: string
  start_character?: number
  end_character?: number
  reviewer_note?: string
}

export type Evaluation = {
  id: string
  shipment_id: string
  evaluated_at: string
  evaluation_date?: string | null
  event_type?: string | null
  verdict: 'ready_to_file' | 'not_ready' | 'ready_with_warnings' | 'needs_review'
  blockers: Array<Record<string, unknown>>
  warnings: Array<Record<string, unknown>>
  unverifiable_items: Array<Record<string, unknown>>
  recommended_actions?: Array<Record<string, unknown>>
}

export type ShipmentWorkspace = {
  shipment: Shipment
  documents: Document[]
  extracted_facts?: ExtractedFact[]
  obligations: Obligation[]
  amendments: Amendment[]
  feasibility?: FeasibilityResult
  exposures: Exposure[]
  impact_graph: ImpactGraph
  evaluation: Evaluation
}

export type Amendment = {
  id: string
  received_at: string
  resolution_status: 'proposed' | 'confirmed' | 'rejected' | 'needs_review'
  changed_fields?: Array<Record<string, unknown>>
  candidate_supersession?: string
  confirmed_supersession?: string
}

export type Exposure = {
  id: string
  exposure_type: 'confirmed_exposure' | 'unpriced_risk' | 'unverified_incentive' | 'verified_incentive'
  currency: string | null
  amount: string | null
  formula: string
  verification_status: string
  calculation_provenance?: string
}

export type ImpactGraph = {
  nodes: Array<{
    id: string
    type: string
    label: string
    status: string
    metadata?: Record<string, unknown>
  }>
  edges: Array<{ id: string; source: string; target: string; relationship: string }>
}

export type FeasibilityTask = {
  id: string
  name: string
  duration_days?: number
  provenance: 'VERIFIED' | 'TYPICAL' | 'USER_INPUT' | 'UNVERIFIABLE'
  depends_on: string[]
}

export type FeasibilityPlanInput = {
  planning_date: string
  deadline: string
  tasks: FeasibilityTask[]
}

export type FeasibilityResult = {
  status: 'feasible' | 'at_risk' | 'infeasible' | 'unverifiable'
  milestones: Array<Record<string, unknown>>
  dependencies: Array<Record<string, unknown>>
  critical_path?: string[]
  assumptions?: string[]
}

export type RuleReplay = {
  from_date: string
  to_date: string
  event_type?: string
  changes: Array<Record<string, unknown>>
  evaluation_before?: Evaluation
  evaluation_after?: Evaluation
}

export type PenaltyExposureRequest = {
  obligation_id: string
  delay_days?: number
}

export type ExtractionResult = {
  document_id: string
  status: 'extracted' | 'needs_review' | 'unsupported_format' | 'failed'
  facts: ExtractedFact[]
  candidate_obligations?: Obligation[]
  warnings?: string[]
}

export type AmendmentResolution = {
  amendment: Amendment
  affected_obligation_ids: string[]
  reevaluation_required: boolean
  impacted_node_ids?: string[]
  impact_graph?: ImpactGraph | null
}

export type Document = {
  id: string
  document_type: string
  filename: string
  processing_status: 'uploaded' | 'queued' | 'processing' | 'extracted' | 'needs_review' | 'failed'
  uploaded_at?: string
  source_reference_count?: number
}

const baseUrl =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ??
  'http://localhost:8000/api/v1'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: {
      Accept: 'application/json',
      ...init?.headers,
    },
  })

  if (!response.ok) {
    const body = await response.text()
    throw new Error(body || `Request failed (${response.status})`)
  }

  return response.json() as Promise<T>
}

export const api = {
  health: () => request<HealthResponse>('/health'),
  listShipments: () =>
    request<{ items: Shipment[] }>('/shipments'),
  createShipment: (payload: ShipmentCreate) =>
    request<Shipment>('/shipments', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getWorkspace: (shipmentId: string) =>
    request<ShipmentWorkspace>(`/shipments/${encodeURIComponent(shipmentId)}/workspace`),
  listObligations: (shipmentId: string) =>
    request<{ items: Obligation[] }>(
      `/shipments/${encodeURIComponent(shipmentId)}/obligations`,
    ),
  decideObligation: (
    shipmentId: string,
    obligationId: string,
    decision: 'confirm' | 'reject',
    reviewerNote?: string,
  ) =>
    request<Obligation>(
      `/shipments/${encodeURIComponent(shipmentId)}/obligations/${encodeURIComponent(obligationId)}/decision`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision,
          reviewer_note: reviewerNote,
        }),
      },
    ),
  reviewFulfilment: (
    shipmentId: string,
    obligationId: string,
    payload: FulfilmentReviewRequest,
  ) =>
    request<Obligation>(
      `/shipments/${encodeURIComponent(shipmentId)}/obligations/${encodeURIComponent(obligationId)}/fulfilment-review`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),
  evaluateShipment: (
    shipmentId: string,
    evaluationDate?: string,
    eventType?: string,
  ) =>
    request<Evaluation>(
      `/shipments/${encodeURIComponent(shipmentId)}/evaluate`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          evaluation_date: evaluationDate,
          event_type: eventType,
        }),
      },
    ),
  listAmendments: (shipmentId: string) =>
    request<{ items: Amendment[] }>(
      `/shipments/${encodeURIComponent(shipmentId)}/amendments`,
    ),
  getFeasibility: (shipmentId: string) =>
    request<FeasibilityResult>(
      `/shipments/${encodeURIComponent(shipmentId)}/feasibility`,
    ),
  setFeasibilityPlan: (shipmentId: string, payload: FeasibilityPlanInput) =>
    request<FeasibilityResult>(
      `/shipments/${encodeURIComponent(shipmentId)}/feasibility`,
      {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),
  replayTithi: (
    shipmentId: string,
    eventDateFrom: string,
    eventDateTo: string,
    eventType?: string,
  ) =>
    request<RuleReplay>(
      `/shipments/${encodeURIComponent(shipmentId)}/tithi/replay`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          event_date_from: eventDateFrom,
          event_date_to: eventDateTo,
          event_type: eventType || undefined,
        }),
      },
    ),
  listExposures: (shipmentId: string) =>
    request<{ items: Exposure[] }>(
      `/shipments/${encodeURIComponent(shipmentId)}/exposures`,
    ),
  createPenaltyExposure: (shipmentId: string, payload: PenaltyExposureRequest) =>
    request<Exposure>(
      `/shipments/${encodeURIComponent(shipmentId)}/exposures`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),
  getImpactGraph: (shipmentId: string) =>
    request<ImpactGraph>(
      `/shipments/${encodeURIComponent(shipmentId)}/impact-graph`,
    ),
  listAuditEvents: (shipmentId: string) =>
    request<{ items: Array<{ id: string; event_type: string; timestamp: string }> }>(
      `/shipments/${encodeURIComponent(shipmentId)}/audit-events`,
    ),
  uploadDocument: (
    shipmentId: string,
    file: File,
    documentType: string,
  ) => {
    const form = new FormData()
    form.set('file', file)
    form.set('document_type', documentType)
    return request<Document>(
      `/shipments/${encodeURIComponent(shipmentId)}/documents`,
      {
        method: 'POST',
        body: form,
      },
    )
  },
  extractDocument: (shipmentId: string, documentId: string) =>
    request<ExtractionResult>(
      `/shipments/${encodeURIComponent(shipmentId)}/documents/${encodeURIComponent(documentId)}/extract`,
      { method: 'POST' },
    ),
  resolveAmendment: (
    shipmentId: string,
    amendmentId: string,
    decision: 'confirm_supersession' | 'reject_supersession' | 'needs_review',
    reviewerNote?: string,
  ) =>
    request<AmendmentResolution>(
      `/shipments/${encodeURIComponent(shipmentId)}/amendments/${encodeURIComponent(amendmentId)}/resolve`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision,
          reviewer_note: reviewerNote,
        }),
      },
    ),
}
