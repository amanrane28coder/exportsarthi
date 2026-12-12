// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './client'

afterEach(() => {
  vi.restoreAllMocks()
})

describe('ExportSarthi API client', () => {
  it('uses the committed shipment, workspace and Vachan decision paths', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({
        id: 'ship-1',
        buyer_name: 'Al Noor Trading LLC',
        product_description: 'Cotton T-shirts',
        destination_country: 'UAE',
        created_at: '2026-12-12T00:00:00Z',
        updated_at: '2026-12-12T00:00:00Z',
      }), { status: 201, headers: { 'Content-Type': 'application/json' } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        items: [{ id: 'obl-1', obligation_type: 'quantity', requirement: '5,000 pieces',
          severity: 'block', confirmation_status: 'proposed', fulfilment_status: 'unverifiable' }],
      }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        id: 'obl-1',
        obligation_type: 'quantity',
        requirement: '5,000 pieces',
        severity: 'block',
        confirmation_status: 'confirmed',
        fulfilment_status: 'unverifiable',
      }), { status: 200, headers: { 'Content-Type': 'application/json' } }))

    vi.stubGlobal('fetch', fetchMock)

    await api.createShipment({
      buyer_name: 'Al Noor Trading LLC',
      product_description: 'Cotton T-shirts',
      destination_country: 'UAE',
    })
    await api.listObligations('ship-1')
    await api.decideObligation('ship-1', 'obl-1', 'confirm', 'Reviewed against PO')

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      expect.stringContaining('/shipments'),
      expect.objectContaining({ method: 'POST' }),
    )
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      expect.stringContaining('/shipments/ship-1/obligations'),
      expect.any(Object),
    )
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      expect.stringContaining('/shipments/ship-1/obligations/obl-1/decision'),
      expect.objectContaining({ method: 'PATCH' }),
    )
  })
})
