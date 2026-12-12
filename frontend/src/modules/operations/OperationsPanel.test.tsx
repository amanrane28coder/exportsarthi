// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import OperationsPanel, {
  CsvPreviewTable,
  EmailIngest,
  EventsInbox,
  OperationsSummary,
} from './OperationsPanel'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('OperationsSummary', () => {
  it('shows critical path, slack and provenance', () => {
    render(<OperationsSummary criticalPath={['procurement','production']} milestones={[
      { external_id:'procurement', record_type:'procurement', name:'Buy fabric', earliest_finish:'2026-01-08', slack_days:2, status:'feasible', provenance:'USER_INPUT' },
    ]} />)
    expect(screen.getByText(/procurement → production/)).toBeTruthy()
    expect(screen.getByText('Buy fabric')).toBeTruthy()
    expect(screen.getByText('USER_INPUT')).toBeTruthy()
  })
})

describe('live events + csv preview', () => {
  it('shows pending event evidence before/after and badges', () => {
    render(<EventsInbox onConfirm={()=>{}} onReject={()=>{}} events={[{id:'1',record_external_id:'procurement',record_type:'procurement',event_type:'supplier_delay',shift_days:4,old_values:{planned_start:'2026-01-05'},new_values:{},source:'supplier email',provenance:'USER_INPUT',evidence:'delayed 4 days',status:'PENDING',received_at:'2026-01-05T00:00:00Z'}]} />)
    expect(screen.getByText(/Live events inbox \(1 pending\)/)).toBeTruthy()
    expect(screen.getByText(/delayed 4 days/)).toBeTruthy()
    expect(screen.getByText(/Confirm event/)).toBeTruthy()
  })
  it('shows csv preview actions', () => {
    render(<CsvPreviewTable preview={{valid:true,create_count:1,errors:[],rows:[{external_id:'p1',record_type:'procurement',name:'Buy fabric',action:'create',provenance:'USER_INPUT',source:'csv'}]}} />)
    expect(screen.getByText(/1 to create/)).toBeTruthy()
    expect(screen.getByText('create')).toBeTruthy()
  })
})

describe('automatic email ingestion', () => {
  it('requires an explicit Analyze action after choosing the email file', async () => {
    const onAnalyze = vi.fn().mockResolvedValue(true)
    render(<EmailIngest onAnalyze={onAnalyze} result="Analyzed: procurement_update" />)
    expect(screen.getByText(/Automatic update from email/)).toBeTruthy()
    const analyzeButton = screen.getByRole('button', { name: 'Analyze email' })
    expect(analyzeButton.hasAttribute('disabled')).toBe(true)
    fireEvent.change(screen.getByLabelText('supplier/buyer email file'), {
      target: { files: [new File(['update'], 'update.eml', { type: 'message/rfc822' })] },
    })
    expect(onAnalyze).not.toHaveBeenCalled()
    fireEvent.click(analyzeButton)
    await screen.findByText(/Analyzed: procurement_update/)
    expect(onAnalyze).toHaveBeenCalledWith(expect.objectContaining({ name: 'update.eml' }))
  })
})

describe('Operations API errors', () => {
  it('shows backend validation detail for CSV preview failures', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      const status = url.includes('/import-csv/preview') ? 422 : 200
      const body = url.includes('/operations/graph')
        ? { nodes: [], edges: [] }
        : url.includes('/operations/events')
          ? { items: [] }
          : status === 422
            ? { detail: { error: 'operations_invalid', message: 'Unknown prerequisite: missing' } }
            : {}
      return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json' },
      })
    }))
    const user = userEvent.setup()
    render(<OperationsPanel shipmentId="shipment-1" />)

    await user.type(
      screen.getByPlaceholderText(/external_id,record_type,name/),
      'external_id,record_type,name\np1,production,Sew',
    )
    await user.click(screen.getByRole('button', { name: 'Preview CSV' }))

    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toContain('Unknown prerequisite: missing')
  })
})
