export type HealthResponse = {
  status: 'ok' | 'degraded'
  service: string
  version: string
  database?: 'connected' | 'unavailable' | 'not_configured'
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

export type Obligation = {
  id: string
  obligation_type: string
  requirement: string
  severity: 'block' | 'warning' | 'info'
  confirmation_status: 'proposed' | 'confirmed' | 'rejected' | 'superseded' | 'needs_review'
  fulfilment_status: 'satisfied' | 'unsatisfied' | 'unverifiable'
  evidence_required?: string[]
  source?: {
    document_id: string
    quoted_text: string
  }
}

export type ShipmentWorkspace = {
  shipment: Shipment
  documents: unknown[]
  obligations: Obligation[]
  amendments: unknown[]
  feasibility: unknown
  exposures: unknown[]
  impact_graph: { nodes: unknown[]; edges: unknown[] }
  evaluation: {
    verdict: 'ready_to_file' | 'not_ready' | 'ready_with_warnings' | 'needs_review'
    evaluated_at: string
    blockers: unknown[]
    warnings: unknown[]
    unverifiable_items: unknown[]
  }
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
}
