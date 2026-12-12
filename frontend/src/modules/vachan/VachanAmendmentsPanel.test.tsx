// @vitest-environment jsdom

import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type {
  Amendment,
  AmendmentResolution,
  Document,
  Obligation,
} from '../../api/client'
import {
  VachanAmendmentsPanel,
  type VachanApi,
  type VachanDocumentVersion,
  type VachanExtractionResult,
} from './VachanAmendmentsPanel'

afterEach(cleanup)

const document: Document = {
  id: 'document-1',
  document_type: 'purchase_order',
  filename: 'po-v1.txt',
  processing_status: 'uploaded',
}

const obligation: Obligation = {
  id: 'obligation-1',
  obligation_type: 'documentary',
  requirement: 'Provide a Certificate of Origin.',
  severity: 'block',
  confirmation_status: 'proposed',
  fulfilment_status: 'unverifiable',
  source: {
    document_id: document.id,
    quoted_text: 'Certificate of Origin is required.',
  },
}

const amendment: Amendment = {
  id: 'amendment-1',
  received_at: '2026-06-10T10:00:00Z',
  resolution_status: 'proposed',
  candidate_supersession: obligation.id,
  changed_fields: [
    { field_name: 'quantity', old_value: '500 cartons', new_value: '600 cartons' },
  ],
}

const version: VachanDocumentVersion = {
  document_id: 'document-2',
  shipment_id: 'shipment-1',
  document_type: 'buyer_email',
  predecessor_document_id: document.id,
  attachment_of_document_id: 'email-document',
  attachment_names: ['po-v2.xlsx'],
  sender: 'buyer@example.invalid',
  received_at: '2026-06-10T10:00:00Z',
  received_at_source: 'email_header',
  message_id: '<revision@example.invalid>',
  subject: 'PO revision',
  relationship_status: 'explicit',
}

function makeApi(overrides: Partial<VachanApi> = {}): VachanApi {
  return {
    uploadDocument: vi.fn().mockResolvedValue(document),
    extractDocument: vi.fn().mockResolvedValue({
      document_id: document.id,
      status: 'needs_review',
      facts: [{
        id: 'fact-1',
        field_name: 'quantity',
        proposed_value: '500 cartons',
        confidence: 0.9,
        verification_status: 'proposed',
        source: {
          document_id: document.id,
          quoted_text: 'Quantity: 500 cartons',
        },
      }],
      candidate_obligations: [obligation],
      warnings: [],
      evidence_locations: {
        'fact-1': {
          page_number: 1,
          cell_reference: 'PO!B2',
          location_label: 'Worksheet PO',
        },
      },
    } satisfies VachanExtractionResult),
    listObligations: vi.fn().mockResolvedValue({ items: [obligation] }),
    decideObligation: vi.fn().mockResolvedValue({
      ...obligation,
      confirmation_status: 'confirmed',
    }),
    listAmendments: vi.fn().mockResolvedValue({
      items: [amendment],
      versions: [version],
    }),
    resolveAmendment: vi.fn().mockResolvedValue({
      amendment: { ...amendment, resolution_status: 'rejected' },
      affected_obligation_ids: [],
      reevaluation_required: false,
    } satisfies AmendmentResolution),
    ...overrides,
  }
}

describe('Vachan and Amendment Intelligence module', () => {
  it('uploads independently, then extracts and supports human obligation review', async () => {
    const user = userEvent.setup()
    const api = makeApi()
    render(
      <VachanAmendmentsPanel
        shipmentId="shipment-1"
        api={api}
        initialDocuments={[]}
      />,
    )

    await user.upload(
      screen.getByLabelText('Original document'),
      new File(['Quantity: 500 cartons'], 'po-v1.txt', { type: 'text/plain' }),
    )
    await user.click(screen.getByRole('button', { name: 'Upload document' }))

    await waitFor(() => {
      expect(api.uploadDocument).toHaveBeenCalledWith(
        'shipment-1',
        expect.any(File),
        'purchase_order',
      )
    })
    expect(api.extractDocument).not.toHaveBeenCalled()
    await user.click(await screen.findByRole('button', { name: 'Extract document' }))
    await waitFor(() => {
      expect(api.extractDocument).toHaveBeenCalledWith('shipment-1', document.id)
    })
    expect(await screen.findByText(/quantity: 500 cartons/i, { selector: 'strong' })).toBeTruthy()
    expect(screen.getByText('Page 1 · PO!B2 · Worksheet PO')).toBeTruthy()
    expect(screen.getByText(/proposed · not a confirmed buyer obligation/i)).toBeTruthy()

    await user.click(screen.getByRole('button', { name: 'Confirm obligation' }))
    await waitFor(() => {
      expect(api.decideObligation).toHaveBeenCalledWith(
        'shipment-1',
        obligation.id,
        'confirm',
        undefined,
      )
    })
  })

  it('shows field-level old/new amendment values and records human rejection', async () => {
    const user = userEvent.setup()
    const api = makeApi()
    render(
      <VachanAmendmentsPanel shipmentId="shipment-1" api={api} />,
    )

    expect(await screen.findByText('Sender: buyer@example.invalid')).toBeTruthy()
    expect(screen.getByText('Email attachment of: email-document')).toBeTruthy()
    expect(screen.getByText('Attachments listed in email: po-v2.xlsx')).toBeTruthy()
    expect(await screen.findByText('Old: 500 cartons')).toBeTruthy()
    expect(screen.getByText('New: 600 cartons')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Reject supersession' }))

    expect(api.resolveAmendment).toHaveBeenCalledWith(
      'shipment-1',
      amendment.id,
      'reject_supersession',
      undefined,
    )
  })

  it('explains unsupported file errors instead of showing an opaque failure', async () => {
    const user = userEvent.setup()
    const api = makeApi({
      uploadDocument: vi.fn().mockRejectedValue(new Error('415 Unsupported file type')),
    })
    render(
      <VachanAmendmentsPanel shipmentId="shipment-1" api={api} />,
    )

    await user.upload(
      screen.getByLabelText('Original document'),
      new File(['legacy'], 'old.pdf', { type: 'application/pdf' }),
    )
    await user.click(screen.getByRole('button', { name: 'Upload document' }))

    expect((await screen.findByRole('alert')).textContent).toMatch(/unsupported format/i)
  })
})
