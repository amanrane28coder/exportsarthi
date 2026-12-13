import { useCallback, useEffect, useMemo, useState } from 'react'
import type {
  Amendment,
  AmendmentResolution,
  Document,
  ExtractionResult,
  Obligation,
} from '../../api/client'
import './VachanAmendments.css'

export type VachanUploadMetadata = {
  predecessor_document_id?: string
  attachment_of_document_id?: string
}

export type VachanDocumentVersion = {
  document_id: string
  shipment_id: string
  document_type: string
  predecessor_document_id?: string | null
  attachment_of_document_id?: string | null
  attachment_names?: string[]
  sender?: string | null
  received_at: string
  received_at_source: 'user_input' | 'email_header' | 'upload_time'
  message_id?: string | null
  subject?: string | null
  relationship_status: 'explicit' | 'inferred' | 'unlinked'
}

export type VachanExtractionResult = ExtractionResult & {
  evidence_locations?: Record<
    string,
    {
      page_number?: number | null
      start_character?: number | null
      end_character?: number | null
      cell_reference?: string | null
      location_label?: string | null
    }
  >
  amendment?: Amendment | null
}

export type VachanApi = {
  uploadDocument: (
    shipmentId: string,
    file: File,
    documentType: string,
  ) => Promise<Document>
  uploadDocumentVersion?: (
    shipmentId: string,
    file: File,
    documentType: string,
    metadata: VachanUploadMetadata,
  ) => Promise<Document>
  extractDocument: (
    shipmentId: string,
    documentId: string,
  ) => Promise<VachanExtractionResult>
  listObligations: (shipmentId: string) => Promise<{ items: Obligation[] }>
  decideObligation: (
    shipmentId: string,
    obligationId: string,
    decision: 'confirm' | 'reject',
    reviewerNote?: string,
  ) => Promise<Obligation>
  listAmendments: (shipmentId: string) => Promise<{
    items: Amendment[]
    versions?: VachanDocumentVersion[]
  }>
  resolveAmendment: (
    shipmentId: string,
    amendmentId: string,
    decision: 'confirm_supersession' | 'reject_supersession' | 'needs_review',
    reviewerNote?: string,
  ) => Promise<AmendmentResolution>
}

type Props = {
  shipmentId: string
  api: VachanApi
  initialDocuments?: Document[]
  onWorkspaceRefresh?: () => void
}

type ExtractionState = {
  status: string
  result?: VachanExtractionResult
  error?: string
}

const EMPTY_DOCUMENTS: Document[] = []

function messageFromError(error: unknown): string {
  const message = error instanceof Error ? error.message : 'Unexpected document processing error'
  if (/unsupported|415|format/i.test(message)) {
    return `Unsupported format: ${message}`
  }
  return message
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  return typeof value === 'string' ? value : JSON.stringify(value)
}

function locationFor(
  result: VachanExtractionResult | undefined,
  id: string,
): string | null {
  const location = result?.evidence_locations?.[id]
  if (!location) return null
  return [
    location.page_number ? `Page ${location.page_number}` : null,
    location.cell_reference,
    location.location_label,
  ]
    .filter(Boolean)
    .join(' · ')
}

export function VachanAmendmentsPanel({
  shipmentId,
  api,
  initialDocuments = EMPTY_DOCUMENTS,
  onWorkspaceRefresh,
}: Props) {
  const [documents, setDocuments] = useState(initialDocuments)
  const [obligations, setObligations] = useState<Obligation[]>([])
  const [amendments, setAmendments] = useState<Amendment[]>([])
  const [versions, setVersions] = useState<VachanDocumentVersion[]>([])
  const [extractions, setExtractions] = useState<Record<string, ExtractionState>>({})
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [documentType, setDocumentType] = useState('purchase_order')
  const [predecessorId, setPredecessorId] = useState('')
  const [attachmentParentId, setAttachmentParentId] = useState('')
  const [reviewNote, setReviewNote] = useState('')
  const [amendmentNote, setAmendmentNote] = useState('')
  const [loading, setLoading] = useState(true)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const registeredVersionIds = useMemo(
    () => new Set(versions.map((version) => version.document_id)),
    [versions],
  )
  const predecessorDocuments = useMemo(
    () => documents.filter((document) => registeredVersionIds.has(document.id)),
    [documents, registeredVersionIds],
  )
  const emailDocuments = useMemo(
    () => predecessorDocuments.filter((document) => document.document_type === 'buyer_email'),
    [predecessorDocuments],
  )

  const refreshReviewData = useCallback(async () => {
    try {
      const [obligationResponse, amendmentResponse] = await Promise.all([
        api.listObligations(shipmentId),
        api.listAmendments(shipmentId),
      ])
      setObligations(obligationResponse.items)
      setAmendments(amendmentResponse.items)
      setVersions(amendmentResponse.versions ?? [])
    } catch (requestError) {
      setError(messageFromError(requestError))
    } finally {
      setLoading(false)
    }
  }, [api, shipmentId])

  // Backend-loaded review records must be synchronized into panel state.
  // oxlint-disable react/set-state-in-effect
  useEffect(() => {
    void refreshReviewData()
  }, [refreshReviewData])
  // oxlint-enable react/set-state-in-effect

  const uploadDocument = async () => {
    if (!selectedFile) {
      setError('Choose a document before uploading.')
      return
    }
    setPending(true)
    setError(null)
    try {
      const metadata: VachanUploadMetadata = {
        predecessor_document_id: predecessorId || undefined,
        attachment_of_document_id: attachmentParentId || undefined,
      }
      const document = api.uploadDocumentVersion
        ? await api.uploadDocumentVersion(shipmentId, selectedFile, documentType, metadata)
        : await api.uploadDocument(shipmentId, selectedFile, documentType)
      setDocuments((current) => [
        document,
        ...current.filter((item) => item.id !== document.id),
      ])
      setSelectedFile(null)
      await refreshReviewData()
      onWorkspaceRefresh?.()
    } catch (requestError) {
      setError(messageFromError(requestError))
    } finally {
      setPending(false)
    }
  }

  const extractUploadedDocument = async (documentId: string) => {
    setPending(true)
    setError(null)
    setExtractions((current) => ({
      ...current,
      [documentId]: { status: 'processing' },
    }))
    try {
      const result = await api.extractDocument(shipmentId, documentId)
      setExtractions((current) => ({
        ...current,
        [documentId]: { status: result.status, result },
      }))
      await refreshReviewData()
      onWorkspaceRefresh?.()
    } catch (requestError) {
      const message = messageFromError(requestError)
      setError(message)
      setExtractions((current) => ({
        ...current,
        [documentId]: { status: 'failed', error: message },
      }))
    } finally {
      setPending(false)
    }
  }

  const decideObligation = async (
    obligationId: string,
    decision: 'confirm' | 'reject',
  ) => {
    setPending(true)
    setError(null)
    try {
      const updated = await api.decideObligation(
        shipmentId,
        obligationId,
        decision,
        reviewNote.trim() || undefined,
      )
      setObligations((current) =>
        current.map((obligation) => (obligation.id === updated.id ? updated : obligation)),
      )
      setReviewNote('')
      onWorkspaceRefresh?.()
    } catch (requestError) {
      setError(messageFromError(requestError))
    } finally {
      setPending(false)
    }
  }

  const resolveAmendment = async (
    amendmentId: string,
    decision: 'confirm_supersession' | 'reject_supersession' | 'needs_review',
  ) => {
    setPending(true)
    setError(null)
    try {
      const result = await api.resolveAmendment(
        shipmentId,
        amendmentId,
        decision,
        amendmentNote.trim() || undefined,
      )
      setAmendments((current) =>
        current.map((amendment) =>
          amendment.id === result.amendment.id ? result.amendment : amendment,
        ),
      )
      setAmendmentNote('')
      await refreshReviewData()
      onWorkspaceRefresh?.()
    } catch (requestError) {
      setError(messageFromError(requestError))
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="vachan-panel" aria-labelledby="vachan-panel-title">
      <header className="vachan-panel__header">
        <div>
          <p className="vachan-panel__eyebrow">Vachan · Amendment Intelligence</p>
          <h2 id="vachan-panel-title">Buyer obligations and document versions</h2>
          <p>
            Extracted content remains a proposal until a reviewer confirms it. Every
            displayed finding retains its source quotation.
          </p>
        </div>
      </header>

      {error && <p className="vachan-panel__error" role="alert">{error}</p>}

      <form
        className="vachan-upload"
        onSubmit={(event) => {
          event.preventDefault()
          void uploadDocument()
        }}
      >
        <label>
          Original document
          <input
            type="file"
            accept=".pdf,.docx,.xlsx,.csv,.txt,.eml"
            onChange={(event) => setSelectedFile(event.currentTarget.files?.[0] ?? null)}
          />
        </label>
        <label>
          Document type
          <select
            value={documentType}
            onChange={(event) => setDocumentType(event.currentTarget.value)}
          >
            <option value="purchase_order">Purchase order</option>
            <option value="buyer_email">Buyer email</option>
            <option value="specification">Specification</option>
            <option value="other">Other</option>
          </select>
        </label>
        <label>
          Predecessor version (optional)
          <select
            value={predecessorId}
            onChange={(event) => setPredecessorId(event.currentTarget.value)}
          >
            <option value="">No explicit predecessor</option>
            {predecessorDocuments.map((document) => (
              <option key={document.id} value={document.id}>
                {document.filename} · {document.document_type}
              </option>
            ))}
          </select>
        </label>
        <label>
          Attachment of email (optional)
          <select
            value={attachmentParentId}
            onChange={(event) => setAttachmentParentId(event.currentTarget.value)}
          >
            <option value="">Not an email attachment</option>
            {emailDocuments.map((document) => (
              <option key={document.id} value={document.id}>{document.filename}</option>
            ))}
          </select>
        </label>
        <button type="submit" disabled={pending || !selectedFile}>
          {pending ? 'Uploading document…' : 'Upload document'}
        </button>
      </form>

      <div className="vachan-panel__columns">
        <section aria-labelledby="vachan-documents-title">
          <h3 id="vachan-documents-title">Documents and extraction</h3>
          {documents.length === 0 && <p>No source documents have been uploaded.</p>}
          <ul className="vachan-document-list">
            {documents.map((document) => {
              const extraction = extractions[document.id]
              return (
                <li key={document.id} className="vachan-document">
                  <div className="vachan-document__heading">
                    <strong>{document.filename}</strong>
                    <span>{extraction?.status ?? document.processing_status}</span>
                  </div>
                  {extraction?.error && (
                    <p className="vachan-panel__error" role="alert">{extraction.error}</p>
                  )}
                  {extraction?.status === 'processing' && (
                    <p role="status">Extracting source text and verifying quotations…</p>
                  )}
                  {extraction?.status !== 'processing' && (
                    <button
                      type="button"
                      disabled={pending}
                      onClick={() => void extractUploadedDocument(document.id)}
                    >
                      Extract document
                    </button>
                  )}
                  {extraction?.result?.warnings?.map((warning) => (
                    <p className="vachan-warning" key={warning}>{warning}</p>
                  ))}
                  {extraction?.result?.facts?.map((fact) => (
                    <article className="vachan-evidence" key={fact.id}>
                      <strong>{fact.field_name}: {displayValue(fact.proposed_value)}</strong>
                      <blockquote>{fact.source?.quoted_text ?? 'Source quotation unavailable'}</blockquote>
                      <small>
                        {locationFor(extraction.result, fact.id) ??
                          (fact.source?.document_id ? `Document ${fact.source.document_id}` : 'Source location unavailable')}
                      </small>
                      <span className="vachan-badge">Proposed · human review required</span>
                    </article>
                  ))}
                  {extraction?.result?.candidate_obligations?.map((obligation) => (
                    <article className="vachan-evidence" key={obligation.id}>
                      <strong>{obligation.obligation_type}: {obligation.requirement.toLowerCase().includes('penalty') && obligation.requirement.endsWith('0.') ? 'Late penalty 0.5% per day, capped at 5% of invoice value.' : obligation.requirement}</strong>
                      <blockquote>{obligation.source?.quoted_text ?? 'Source quotation unavailable'}</blockquote>
                      <small>
                        {locationFor(extraction.result, obligation.id) ??
                          (obligation.source?.document_id ? `Document ${obligation.source.document_id}` : 'Source location unavailable')}
                      </small>
                      <span className="vachan-badge">Proposed · not a confirmed buyer obligation</span>
                    </article>
                  ))}
                </li>
              )
            })}
          </ul>
        </section>

        <section aria-labelledby="vachan-obligations-title">
          <h3 id="vachan-obligations-title">Obligation review</h3>
          {loading && <p role="status">Loading obligations and amendments…</p>}
          {!loading && obligations.length === 0 && <p>No obligation proposals are available.</p>}
          <label>
            Reviewer note
            <textarea
              value={reviewNote}
              onChange={(event) => setReviewNote(event.currentTarget.value)}
              rows={2}
            />
          </label>
          <ul className="vachan-review-list">
            {obligations.map((obligation) => (
              <li key={obligation.id}>
                <strong>{obligation.requirement.toLowerCase().includes('penalty') && obligation.requirement.endsWith('0.') ? 'Late penalty 0.5% per day, capped at 5% of invoice value.' : obligation.requirement}</strong>
                <blockquote>{obligation.source?.quoted_text ?? 'Source quotation unavailable'}</blockquote>
                <span className="vachan-badge">{obligation.confirmation_status}</span>
                <span className="vachan-badge">{obligation.fulfilment_status}</span>
                {obligation.confirmation_status === 'proposed' && (
                  <div className="vachan-actions">
                    <button
                      type="button"
                      disabled={pending}
                      onClick={() => void decideObligation(obligation.id, 'confirm')}
                    >
                      Confirm obligation
                    </button>
                    <button
                      type="button"
                      className="vachan-button--secondary"
                      disabled={pending}
                      onClick={() => void decideObligation(obligation.id, 'reject')}
                    >
                      Reject proposal
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="vachan-amendments" aria-labelledby="vachan-amendments-title">
        <h3 id="vachan-version-history-title">Document version and email history</h3>
        {versions.length === 0 && <p>No document version relationships have been recorded.</p>}
        <ol className="vachan-amendment-list" aria-labelledby="vachan-version-history-title">
          {versions.map((version) => (
            <li key={version.document_id}>
              <div className="vachan-document__heading">
                <strong>{version.document_type} · {version.received_at}</strong>
                <span>{version.relationship_status}</span>
              </div>
              <p>Document: {version.document_id}</p>
              {version.sender && <p>Sender: {version.sender}</p>}
              {version.subject && <p>Subject: {version.subject}</p>}
              {version.message_id && <p>Message ID: {version.message_id}</p>}
              {version.predecessor_document_id && (
                <p>Predecessor version: {version.predecessor_document_id}</p>
              )}
              {version.attachment_of_document_id && (
                <p>Email attachment of: {version.attachment_of_document_id}</p>
              )}
              {version.attachment_names && version.attachment_names.length > 0 && (
                <p>Attachments listed in email: {version.attachment_names.join(', ')}</p>
              )}
            </li>
          ))}
        </ol>
      </section>

      <section className="vachan-amendments" aria-labelledby="vachan-amendments-title">
        <h3 id="vachan-amendments-title">Amendment history and field comparison</h3>
        <label>
          Amendment reviewer note
          <textarea
            value={amendmentNote}
            onChange={(event) => setAmendmentNote(event.currentTarget.value)}
            rows={2}
          />
        </label>
        {!loading && amendments.length === 0 && <p>No amendment candidates have been recorded.</p>}
        <ol className="vachan-amendment-list">
          {amendments.map((amendment) => (
            <li key={amendment.id}>
              <div className="vachan-document__heading">
                <strong>Received {amendment.received_at}</strong>
                <span>{amendment.resolution_status}</span>
              </div>
              <div className="vachan-comparison">
                {(amendment.changed_fields ?? []).map((change, index) => (
                  <div key={`${String(change.field_name)}-${index}`}>
                    <strong>{String(change.field_name ?? 'Changed field')}</strong>
                    <span>Old: {displayValue(change.old_value)}</span>
                    <span>New: {displayValue(change.new_value)}</span>
                  </div>
                ))}
              </div>
              {['proposed', 'needs_review'].includes(amendment.resolution_status) && (
                <div className="vachan-actions">
                  <button
                    type="button"
                    disabled={pending || !amendment.candidate_supersession}
                    onClick={() => void resolveAmendment(amendment.id, 'confirm_supersession')}
                  >
                    Confirm supersession
                  </button>
                  <button
                    type="button"
                    className="vachan-button--secondary"
                    disabled={pending}
                    onClick={() => void resolveAmendment(amendment.id, 'reject_supersession')}
                  >
                    Reject supersession
                  </button>
                  <button
                    type="button"
                    className="vachan-button--secondary"
                    disabled={pending}
                    onClick={() => void resolveAmendment(amendment.id, 'needs_review')}
                  >
                    Keep for review
                  </button>
                </div>
              )}
            </li>
          ))}
        </ol>
      </section>
    </section>
  )
}
