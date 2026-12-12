export type HealthResponse = {
  status: 'ok' | 'degraded'
  service: string
  version: string
  database?: 'connected' | 'unavailable' | 'not_configured'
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
    request<{ items: Array<{ id: string; buyer_name?: string }> }>('/shipments'),
  getWorkspace: (shipmentId: string) =>
    request<unknown>(`/shipments/${encodeURIComponent(shipmentId)}/workspace`),
}
