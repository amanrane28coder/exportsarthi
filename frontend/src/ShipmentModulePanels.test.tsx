// @vitest-environment jsdom

import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import {
  AmendmentPanel,
  FeasibilityPanel,
  TithiPanel,
} from './ShipmentModulePanels'

describe('shipment module workflows', () => {
  it('sends an explicit human amendment resolution and note', () => {
    const onResolve = vi.fn()
    render(
      <AmendmentPanel
        amendments={[{
          id: 'amendment-1',
          received_at: '2026-12-12T10:00:00Z',
          resolution_status: 'proposed',
          candidate_supersession: 'obligation-1',
        }]}
        onResolve={onResolve}
        pending={false}
      />,
    )

    fireEvent.change(screen.getByRole('textbox', { name: 'Reviewer note' }), {
      target: { value: 'Authority verified by reviewer' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Confirm supersession' }))

    expect(onResolve).toHaveBeenCalledWith(
      'amendment-1',
      'confirm_supersession',
      'Authority verified by reviewer',
    )
  })

  it('rejects reversed Tithi date ranges before calling the API', () => {
    const onReplay = vi.fn()
    render(<TithiPanel onReplay={onReplay} pending={false} />)

    fireEvent.change(screen.getByLabelText('Event date from'), { target: { value: '2026-12-20' } })
    fireEvent.change(screen.getByLabelText('Event date to'), { target: { value: '2026-12-10' } })
    fireEvent.click(screen.getByRole('button', { name: 'Replay rules' }))

    expect(screen.getByRole('alert').textContent).toMatch(/chronological order/i)
    expect(onReplay).not.toHaveBeenCalled()
  })

  it('submits a user-provided schedule with task dependency fields intact', () => {
    const onSave = vi.fn()
    render(<FeasibilityPanel onSave={onSave} pending={false} />)

    fireEvent.change(screen.getByLabelText('Planning date'), { target: { value: '2026-12-01' } })
    fireEvent.change(screen.getByLabelText('Shipment deadline'), { target: { value: '2026-12-20' } })
    fireEvent.change(screen.getByLabelText('Task ID'), { target: { value: 'packing' } })
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Pack shipment' } })
    fireEvent.change(screen.getByLabelText('Duration (days)'), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add task' }))
    fireEvent.change(screen.getAllByLabelText('Task ID')[1], { target: { value: 'dispatch' } })
    fireEvent.change(screen.getAllByLabelText('Name')[1], { target: { value: 'Dispatch cargo' } })
    fireEvent.change(screen.getAllByLabelText('Duration (days)')[1], { target: { value: '1' } })
    fireEvent.change(screen.getAllByLabelText(/Depends on task IDs/)[1], { target: { value: 'packing' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save and schedule' }))

    expect(onSave).toHaveBeenCalledWith({
      planning_date: '2026-12-01',
      deadline: '2026-12-20',
      tasks: [{
        id: 'packing',
        name: 'Pack shipment',
        duration_days: 2,
        provenance: 'USER_INPUT',
        depends_on: [],
      }, {
        id: 'dispatch',
        name: 'Dispatch cargo',
        duration_days: 1,
        provenance: 'USER_INPUT',
        depends_on: ['packing'],
      }],
    })
  })
})
