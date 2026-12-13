// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { api } from './api/client'
import App from './App'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('ExportSarthi workspace', () => {
  it('introduces the product and opens the connected shipment workspace', async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    )

    expect(
      screen.getByRole('heading', {
        name: /every shipment has a journey\. make sure every detail is ready\./i,
      }),
    ).toBeTruthy()
    expect(screen.getByText(/illustrative interface only/i)).toBeTruthy()

    await user.click(screen.getByRole('tab', { name: /04.*tithi/i }))
    expect(screen.getByRole('button', { name: /open tithi in workspace/i })).toBeTruthy()

    await user.click(screen.getAllByRole('button', { name: /launch pre-flight/i })[1])

    expect(screen.getByRole('heading', { name: /exportSarthi/i })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Is this shipment ready to file?' })).toBeTruthy()
    expect(screen.getByRole('textbox', { name: 'Buyer name' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Create shipment' })).toBeTruthy()

    for (const name of [
      'Vachan',
      'Amendments',
      'Feasibility',
      'Tithi',
      'Exposure',
      'Impact Graph',
    ]) {
      expect(screen.getAllByText(name, { selector: 'span' }).length).toBeGreaterThan(0)
    }

    await user.click(screen.getByRole('button', { name: /exportsarthi home/i }))
    expect(
      screen.getByRole('heading', {
        name: /every shipment has a journey\. make sure every detail is ready\./i,
      }),
    ).toBeTruthy()
  })

  it('displays database and private-storage health independently in the workspace', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      const body = url.includes('/health')
        ? {
          status: 'degraded',
          service: 'exportsarthi',
          version: '0.2.0',
          database: 'connected',
          storage: 'not_configured',
        }
        : { items: [] }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }))
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })

    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    )

    await userEvent.setup().click(screen.getAllByRole('button', { name: /launch pre-flight/i })[1])
    await waitFor(() => {
      expect(screen.getByText('Database: connected')).toBeTruthy()
      expect(screen.getByText('Storage: not_configured')).toBeTruthy()
    })
  })

  it('renders extracted facts, source references, candidate obligations, and extraction warnings', async () => {
    const user = userEvent.setup()
    const shipment = {
      id: 'ship-1',
      buyer_name: 'Al Noor Trading LLC',
      product_description: 'Cotton T-shirts',
      destination_country: 'UAE',
      created_at: '2026-12-12T00:00:00Z',
      updated_at: '2026-12-12T00:00:00Z',
    }
    const workspacePayload = {
      shipment,
      documents: [{
        id: 'doc-1',
        document_type: 'purchase_order',
        filename: 'po.pdf',
        processing_status: 'uploaded' as const,
      }],
      extracted_facts: [],
      obligations: [],
      amendments: [],
      exposures: [],
      impact_graph: { nodes: [], edges: [] },
      evaluation: {
        id: 'eval-1',
        shipment_id: 'ship-1',
        evaluated_at: '2026-12-12T00:00:00Z',
        verdict: 'needs_review',
        blockers: [],
        warnings: [],
        unverifiable_items: [],
      },
    }
    const extractionPayload = {
      document_id: 'doc-1',
      status: 'needs_review' as const,
      facts: [{
        id: 'fact-1',
        field_name: 'incoterm',
        proposed_value: 'FOB',
        confidence: 0.92,
        verification_status: 'proposed',
        source: {
          document_id: 'doc-1',
          page_number: 1,
          start_character: 10,
          end_character: 23,
          quoted_text: 'Incoterm: FOB',
        },
      }],
      candidate_obligations: [{
        id: 'obl-1',
        obligation_type: 'packaging',
        requirement: 'Use export-grade cartons.',
        severity: 'block' as const,
        confirmation_status: 'proposed' as const,
        fulfilment_status: 'unverifiable' as const,
        source: {
          document_id: 'doc-1',
          page_number: 1,
          quoted_text: 'Use export-grade cartons.',
        },
      }],
      warnings: ['Rejected ungrounded fact hs_code_candidate: quotation absent.'],
    }
    const uploadDocumentSpy = vi.spyOn(api, 'uploadDocument')
      .mockResolvedValue(workspacePayload.documents[0])
    const extractDocumentSpy = vi.spyOn(api, 'extractDocument')
      .mockResolvedValue(extractionPayload)

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const body = url.includes('/health')
        ? { status: 'ok', service: 'exportsarthi', version: '0.2.0', database: 'connected', storage: 'connected' }
        : url.endsWith('/shipments')
          ? { items: [shipment] }
          : url.includes('/workspace')
            ? workspacePayload
              : url.endsWith('/documents') && init?.method === 'POST'
            ? workspacePayload.documents[0]
            : url.includes('/obligations')
              ? { items: [] }
              : url.includes('/extract') && init?.method === 'POST'
                ? extractionPayload
                : {}
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })
    vi.stubGlobal('fetch', fetchMock)

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })

    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    )

    await user.click(screen.getAllByRole('button', { name: /launch pre-flight/i })[1])
    const select = await screen.findByRole('combobox', { name: 'Open shipment' })
    fireEvent.change(select, { target: { value: 'ship-1' } })

    await user.upload(
      await screen.findByLabelText('Document file'),
      new File(['Incoterm: FOB'], 'po.pdf', { type: 'application/pdf' }),
    )
    const uploadButton = screen.getByRole('button', { name: 'Upload document' })
    await waitFor(() => expect((uploadButton as HTMLButtonElement).disabled).toBe(false))
    fireEvent.submit(uploadButton.closest('form') as HTMLFormElement)
    await waitFor(() => expect(uploadDocumentSpy).toHaveBeenCalledWith(
      'ship-1',
      expect.any(File),
      'purchase_order',
    ))
    expect(extractDocumentSpy).not.toHaveBeenCalled()

    const extractBtn = await screen.findByRole('button', { name: 'Extract facts' })
    await user.click(extractBtn)

    await waitFor(() => {
      expect(extractDocumentSpy).toHaveBeenCalledWith('ship-1', 'doc-1')
      expect(screen.getByText('Extraction result · needs_review')).toBeTruthy()
      expect(screen.getByText(/Rejected ungrounded fact hs_code_candidate/)).toBeTruthy()
      expect(screen.getByText(/Page 1 · chars 10-23/)).toBeTruthy()
      expect(screen.getByText(/Use export-grade cartons\./)).toBeTruthy()
    })
  })

  it('supports obligation search, ObligationDrawer inspection, and live confirmation', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/api/v1/health')) {
        return new Response(
          JSON.stringify({ status: 'ok', database: 'connected', storage: 'not_configured', ai_provider: 'none' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/shipments')) {
        return new Response(
          JSON.stringify({
            items: [{ id: 'ship-2', buyer_name: 'Nordic buyer', product_description: 'Cotton tees', destination_country: 'Germany', status: 'in_review' }],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/shipments/ship-2/obligations')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 'ob-201',
                obligation_type: 'packaging',
                requirement: 'Cartons must show buyer PO number',
                severity: 'block',
                confirmation_status: 'proposed',
                fulfilment_status: 'unverifiable',
                evidence_required: ['Carton marking photo'],
                source: { document_id: 'doc-201', page_number: 1, quoted_text: 'Cartons must carry buyer PO.' },
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/shipments/ship-2/obligations/ob-201/decision') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            id: 'ob-201',
            obligation_type: 'packaging',
            requirement: 'Cartons must show buyer PO number',
            severity: 'block',
            confirmation_status: 'confirmed',
            fulfilment_status: 'unverifiable',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/v1/shipments/ship-2/workspace')) {
        return new Response(
          JSON.stringify({
            shipment: { id: 'ship-2', buyer_name: 'Nordic buyer', product_description: 'Cotton tees', destination_country: 'Germany', status: 'in_review' },
            documents: [{ id: 'doc-201', filename: 'po-201.pdf', document_type: 'purchase_order', upload_status: 'uploaded' }],
            extracted_facts: [],
            obligations: [],
            amendments: [],
            exposures: [],
            impact_graph: { nodes: [], edges: [] },
            evaluation: { id: 'ev-2', shipment_id: 'ship-2', evaluated_at: '2026-04-12T10:00:00Z', verdict: 'not_ready', blockers: [], warnings: [], unverifiable_items: [], recommended_actions: [] },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })
    })
    vi.stubGlobal('fetch', fetchMock)

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    )

    await user.click(screen.getAllByRole('button', { name: /launch pre-flight/i })[1])
    await screen.findByText(/Active shipment/i)

    const searchInput = await screen.findByRole('searchbox', { name: /search obligations/i })
    await user.type(searchInput, 'Cartons must show')

    await user.click(await screen.findByRole('button', { name: /inspect source/i }))
    expect(screen.getByRole('dialog', { name: /obligation detail/i })).toBeTruthy()
    expect(screen.getAllByText(/Cartons must carry buyer PO\./).length).toBeGreaterThanOrEqual(2)

    await user.click(screen.getByRole('button', { name: /confirm requirement/i }))
    await waitFor(() => {
      expect(screen.getByText(/Obligation confirmed\. Shipment evaluation refreshed\./i)).toBeTruthy()
    })
  })

  it('switches across all three isolated synthetic demo cases with zero network writes and supports document preview and simulated Tithi replay', async () => {
    const fetchMock = vi.fn(() => {
      throw new Error('Unexpected fetch call during isolated Demo Mode')
    })
    vi.stubGlobal('fetch', fetchMock)

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    )

    // Launch isolated Demo Mode from header button
    await user.click(screen.getByRole('button', { name: 'View Demo' }))
    expect(await screen.findByText(/DEMO MODE · SYNTHETIC DATA/i)).toBeTruthy()

    // Case 01: Meridian Apparel Works
    expect(screen.getByText(/Desert Crest Retail FZCO · ES-DEMO-001/i)).toBeTruthy()
    expect(screen.getAllByText(/QUANTITY MISMATCH/i).length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText(/USD 218\.40/i).length).toBeGreaterThanOrEqual(1)

    // Open a synthetic document preview modal
    await user.click(screen.getAllByRole('button', { name: /preview/i })[0])
    expect(await screen.findByRole('dialog', { name: /document preview/i })).toBeTruthy()
    expect(screen.getAllByText(/SYNTHETIC DEMONSTRATION DATA/i).length).toBeGreaterThanOrEqual(1)
    await user.click(screen.getByRole('button', { name: /close document preview/i }))

    // Switch to Case 02: Western Precision Components (Engineering -> Germany)
    const demoSelect = screen.getByRole('combobox', { name: /open demo shipment/i })
    await user.selectOptions(demoSelect, 'ES-DEMO-002')
    expect(await screen.findByText(/Alpine Motion Systems GmbH · ES-DEMO-002/i)).toBeTruthy()
    expect(screen.getAllByText(/MISSING DOCUMENTARY EVIDENCE/i).length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText(/EUR 300/i).length).toBeGreaterThanOrEqual(1)

    // Switch to Case 03: Saffron Coast Spices (Spices -> UAE)
    await user.selectOptions(demoSelect, 'ES-DEMO-003')
    expect(await screen.findByText(/Desert Harvest Trading LLC · ES-DEMO-003/i)).toBeTruthy()
    expect(screen.getAllByText(/USD 960/i).length).toBeGreaterThanOrEqual(1)

    // Navigate to Tithi module and check official unverifiable notice + simulated replay toggle
    await user.click(screen.getByRole('tab', { name: /Tithi/i }))
    expect(await screen.findByText(/UNVERIFIABLE — OFFICIAL SOURCE REVIEW REQUIRED/i)).toBeTruthy()
    expect(screen.getAllByText(/DEMO-SIM-RULE-003/i).length).toBeGreaterThanOrEqual(1)

    // Reset Demo returns isolated state confirmation
    await user.click(screen.getByRole('button', { name: /reset demo/i }))
    expect(await screen.findByText(/Demo workspace reset to pristine synthetic fixtures\./i)).toBeTruthy()
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
