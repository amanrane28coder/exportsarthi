// @vitest-environment jsdom

import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Obligation, StatutoryRule } from '../../api/client'
import RegulatoryFinancePanel from './RegulatoryFinancePanel'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const rule: StatutoryRule = {
  id: 'rule-test',
  rule_family_id: 'rule-family',
  version_number: 1,
  rule_name: 'Export test certificate',
  jurisdiction: 'India',
  hs_code_scope: ['0306'],
  destination_scope: ['UAE'],
  publication_date: '2026-09-10',
  effective_from: null,
  effective_to: '2026-12-31',
  source_url: 'https://content.dgft.gov.in/notification.pdf',
  notification_reference: 'DGFT test notification',
  verified_on: '2026-09-10',
  requirement: 'Provide the source-backed test certificate.',
  conditions: ['Applies to HS 0306'],
  source_excerpt: 'Test source excerpt.',
  evidence_required: ['test_certificate'],
  severity: 'warning',
  source_status: 'unverified',
  review_status: 'proposed',
}

const obligation: Obligation = {
  id: 'obligation-1',
  obligation_type: 'penalty',
  requirement: 'Late delivery penalty is subject to buyer review.',
  severity: 'warning',
  confirmation_status: 'confirmed',
  fulfilment_status: 'unverifiable',
}

function renderPanel(obligations: Obligation[] = [], mode: 'all' | 'tithi' | 'exposure' = 'all') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <RegulatoryFinancePanel
        shipmentId="shipment-1"
        obligations={obligations}
        exposures={[]}
        shipmentCurrency="USD"
        mode={mode}
      />
    </QueryClientProvider>,
  )
}

describe('regulatory and finance workflows', () => {
  it('keeps the Tithi view separate from Money-at-Risk', () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ items: [] }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })))
    renderPanel([], 'tithi')

    expect(screen.getByRole('heading', { name: 'Compare statutory obligations by event date' })).toBeTruthy()
    expect(screen.queryByRole('heading', { name: 'Review explicit clause terms' })).toBeNull()
  })

  it('keeps Money-at-Risk separate from the Tithi view', () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ items: [] }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })))
    renderPanel([], 'exposure')

    expect(screen.getByRole('heading', { name: 'Review explicit clause terms' })).toBeTruthy()
    expect(screen.queryByRole('heading', { name: 'Compare statutory obligations by event date' })).toBeNull()
  })

  it('does not offer a delivery-date obligation as a penalty clause', () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ items: [] }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })))
    renderPanel([{
      ...obligation,
      obligation_type: 'timing',
      requirement: 'Deliver the goods by 10 June.',
    }], 'exposure')

    const clauseSelect = screen.getByLabelText('Confirmed buyer clause')
    expect(clauseSelect.querySelectorAll('option')).toHaveLength(1)
    expect(screen.getByText(/A delivery date alone is not a priced penalty/)).toBeTruthy()
  })

  it('only submits a rule approval after source verification and an effective date are provided', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      const body = url.endsWith('/regulatory/sources')
        ? { items: [{ id: 'dgft', authority: 'DGFT', base_url: 'https://www.dgft.gov.in/', official_hosts: ['dgft.gov.in'], source_types: ['notifications'] }] }
        : url.endsWith('/regulatory/rules')
          ? { items: [rule] }
          : url.endsWith('/regulatory/incentive-schedules')
            ? { items: [] }
            : { rule, affected_shipments: [], truncated: false, reevaluation_required: false }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })
    vi.stubGlobal('fetch', fetchMock)
    const user = userEvent.setup()
    renderPanel()

    await screen.findByText('Export test certificate')
    await user.type(screen.getByLabelText('Reviewer identity'), 'reviewer-1')
    await user.clear(screen.getByLabelText('Effective from'))
    await user.type(screen.getByLabelText('Effective from'), '2026-10-01')
    const approve = screen.getByRole('button', { name: 'Approve rule' })
    expect(approve.hasAttribute('disabled')).toBe(true)

    await user.click(screen.getByRole('checkbox', { name: /verified this rule against the primary source/i }))
    await user.click(approve)

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/regulatory/rules/rule-test/review'),
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          decision: 'approve',
          reviewer_id: 'reviewer-1',
          source_verified: true,
          effective_from: '2026-10-01',
          conditions: ['Applies to HS 0306'],
        }),
      }),
    ))
  })

  it('sends reviewed buyer penalty terms to the backend without calculating an amount in React', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      const body = url.endsWith('/regulatory/sources')
        ? { items: [] }
        : url.endsWith('/regulatory/rules')
          ? { items: [] }
          : url.endsWith('/regulatory/incentive-schedules')
            ? { items: [] }
            : {
                id: 'exposure-1',
                shipment_id: 'shipment-1',
                obligation_id: 'obligation-1',
                exposure_type: 'confirmed_exposure',
                currency: 'USD',
                amount: '100.00',
                formula: 'Decimal arithmetic: reviewed formula',
                verification_status: 'reviewed_terms',
              }
      return new Response(JSON.stringify(body), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      })
    })
    vi.stubGlobal('fetch', fetchMock)
    const user = userEvent.setup()
    renderPanel([obligation])

    await user.type(screen.getByLabelText('Reviewer identity'), 'reviewer-1')
    await user.selectOptions(screen.getByLabelText('Confirmed buyer clause'), 'obligation-1')
    await user.type(screen.getByLabelText('Rate (% per day)'), '1')
    await user.type(screen.getByLabelText('Delay days'), '4')
    await user.type(screen.getByLabelText('Maximum percentage of selected base (optional)'), '10')
    await user.click(screen.getByRole('button', { name: 'Calculate from reviewed terms' }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/shipments/shipment-1/exposures'),
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          obligation_id: 'obligation-1',
          delay_days: 4,
          terms: {
            penalty_type: 'daily_percentage',
            currency: 'USD',
            reviewer_id: 'reviewer-1',
            grace_period_days: 0,
            cap_percent_of_base: '10',
            base: 'contract_value',
            rate_percent_per_day: '1',
          },
        }),
      }),
    ))
  })
})
