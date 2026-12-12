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
