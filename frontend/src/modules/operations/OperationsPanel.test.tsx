// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { OperationsSummary } from './OperationsPanel'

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

import { CsvPreviewTable, EventsInbox } from './OperationsPanel'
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

import { EmailIngest } from './OperationsPanel'
describe('automatic email ingestion', () => {
  it('offers .eml/.txt upload with no manual typing', () => {
    render(<EmailIngest onFile={()=>{}} result="Extracted automatically: procurement_delay" />)
    expect(screen.getByText(/Automatic update from email/)).toBeTruthy()
    expect(screen.getByText(/No typing/)).toBeTruthy()
    expect(screen.getByText(/Extracted automatically/)).toBeTruthy()
  })
})
