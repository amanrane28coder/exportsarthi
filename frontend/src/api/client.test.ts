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

  it('posts source-grounded fulfilment evidence and dated evaluation to contract 0.2.0', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({
        id: 'obl-1',
        obligation_type: 'quantity',
        requirement: '5,000 pieces',
        severity: 'block',
        confirmation_status: 'confirmed',
        fulfilment_status: 'satisfied',
      }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        id: 'ev-1',
        shipment_id: 'ship-1',
        evaluated_at: '2026-12-12T00:00:00Z',
        verdict: 'ready_with_warnings',
        blockers: [],
        warnings: [],
        unverifiable_items: [],
      }), { status: 200, headers: { 'Content-Type': 'application/json' } }))

    vi.stubGlobal('fetch', fetchMock)

    await api.reviewFulfilment('ship-1', 'obl-1', {
      status: 'satisfied',
      evidence_document_id: 'doc-1',
      quoted_text: '5,000 pieces',
      start_character: 12,
      end_character: 24,
      reviewer_note: 'Matches the verified packing list',
    })
    await api.evaluateShipment('ship-1', '2026-12-12', 'filing')

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      expect.stringContaining('/shipments/ship-1/obligations/obl-1/fulfilment-review'),
      expect.objectContaining({ method: 'POST' }),
    )
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      expect.stringContaining('/shipments/ship-1/evaluate'),
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('exposes all remaining 0.2.0 workspace module paths', async () => {
    const fetchMock = vi.fn().mockImplementation(async () =>
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await api.listAmendments('ship-1')
    await api.listExposures('ship-1')
    await api.getImpactGraph('ship-1')
    await api.listAuditEvents('ship-1')
    await api.replayTithi('ship-1', '2026-12-12', '2027-01-01')

    expect(fetchMock).toHaveBeenCalledTimes(5)
    expect(fetchMock.mock.calls[0][0]).toContain('/shipments/ship-1/amendments')
    expect(fetchMock.mock.calls[1][0]).toContain('/shipments/ship-1/exposures')
    expect(fetchMock.mock.calls[2][0]).toContain('/shipments/ship-1/impact-graph')
    expect(fetchMock.mock.calls[3][0]).toContain('/shipments/ship-1/audit-events')
    expect(fetchMock.mock.calls[4][0]).toContain('/shipments/ship-1/tithi/replay')
  })

  it('uploads and extracts documents and resolves amendment candidates', async () => {
    const fetchMock = vi.fn().mockImplementation(async (_url: string, init?: RequestInit) =>
      new Response(JSON.stringify(init?.method === 'POST' ? { id: 'result-1' } : { items: [] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await api.uploadDocument('ship-1', new File(['Buyer: Al Noor'], 'po.txt', { type: 'text/plain' }), 'purchase_order')
    await api.extractDocument('ship-1', 'doc-1')
    await api.resolveAmendment('ship-1', 'amd-1', 'needs_review', 'Authority unclear')

    expect(fetchMock.mock.calls[0][0]).toContain('/shipments/ship-1/documents')
    expect(fetchMock.mock.calls[0][1]).toMatchObject({ method: 'POST' })
    expect(fetchMock.mock.calls[1][0]).toContain('/documents/doc-1/extract')
    expect(fetchMock.mock.calls[2][0]).toContain('/amendments/amd-1/resolve')
  })

  it('reports both persistence health states and submits feasibility and exposure inputs', async () => {
    const fetchMock = vi.fn().mockImplementation(async () =>
      new Response(JSON.stringify({
        status: 'ok',
        service: 'exportsarthi',
        version: '0.2.0',
        database: 'connected',
        storage: 'not_configured',
      }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const health = await api.health()
    await api.setFeasibilityPlan('ship-1', {
      planning_date: '2026-12-01',
      deadline: '2026-12-20',
      tasks: [{
        id: 'packing',
        name: 'Pack shipment',
        duration_days: 2,
        provenance: 'USER_INPUT',
        depends_on: [],
      }],
    })
    await api.createPenaltyExposure('ship-1', {
      obligation_id: 'obl-1',
      delay_days: 3,
    })

    expect(fetchMock.mock.calls[0][0]).toContain('/health')
    expect(health.storage).toBe('not_configured')
    expect(fetchMock.mock.calls[1][1]).toMatchObject({
      method: 'PUT',
      body: JSON.stringify({
        planning_date: '2026-12-01',
        deadline: '2026-12-20',
        tasks: [{
          id: 'packing',
          name: 'Pack shipment',
          duration_days: 2,
          provenance: 'USER_INPUT',
          depends_on: [],
        }],
      }),
    })
    expect(fetchMock.mock.calls[2][1]).toMatchObject({
      method: 'POST',
      body: JSON.stringify({ obligation_id: 'obl-1', delay_days: 3 }),
    })
  })

  it('uses the 0.2.0 regulatory review and incentive calculation routes', async () => {
    const fetchMock = vi.fn().mockImplementation(async () =>
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await api.listRegulatorySources()
    await api.listRegulatoryRules()
    await api.listRegulatoryRuleVersions('rule/1')
    await api.reviewRegulatoryRule('rule/1', {
      decision: 'approve',
      reviewer_id: 'reviewer-1',
      source_verified: true,
      effective_from: '2026-10-01',
    })
    await api.listIncentiveSchedules()
    await api.reviewIncentiveSchedule('schedule-1', {
      decision: 'approve',
      reviewer_id: 'reviewer-1',
      source_verified: true,
    })
    await api.calculateIncentive('ship-1', {
      scheme: 'RoDTEP',
      event_date: '2026-12-01',
      export_type: 'DTA',
      fob_value_inr: '100000',
      quantity_kg: '10',
      other_schemes: [],
    })
    await api.createPenaltyExposure('ship-1', {
      obligation_id: 'obl-1',
      delay_days: 4,
      terms: {
        penalty_type: 'daily_percentage',
        currency: 'USD',
        base: 'contract_value',
        rate_percent_per_day: '1',
        reviewer_id: 'reviewer-1',
      },
    })

    expect(fetchMock).toHaveBeenCalledTimes(8)
    expect(fetchMock.mock.calls[0][0]).toContain('/regulatory/sources')
    expect(fetchMock.mock.calls[1][0]).toContain('/regulatory/rules')
    expect(fetchMock.mock.calls[2][0]).toContain('/regulatory/rules/rule%2F1/versions')
    expect(fetchMock.mock.calls[3][1]).toMatchObject({
      method: 'POST',
      body: JSON.stringify({
        decision: 'approve',
        reviewer_id: 'reviewer-1',
        source_verified: true,
        effective_from: '2026-10-01',
      }),
    })
    expect(fetchMock.mock.calls[6][0]).toContain('/shipments/ship-1/exposures/incentives')
    expect(fetchMock.mock.calls[7][1]).toMatchObject({ method: 'POST' })
  })
})
