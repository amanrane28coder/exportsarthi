import { useEffect, useRef, useState } from 'react'
import type { Document, FulfilmentReviewRequest, Obligation } from '../api/client'
import { CloseIcon } from './Icons'

type ObligationDrawerProps = {
  obligation: Obligation | null
  documents: Document[]
  onClose: () => void
  onDecide: (obligationId: string, decision: 'confirm' | 'reject') => void
  onReviewFulfilment: (obligationId: string, payload: FulfilmentReviewRequest) => void
  decidePending?: boolean
  reviewPending?: boolean
}

type ObligationDrawerInnerProps = Omit<ObligationDrawerProps, 'obligation'> & {
  obligation: Obligation
}

function ObligationDrawerInner({
  obligation,
  documents,
  onClose,
  onDecide,
  onReviewFulfilment,
  decidePending = false,
  reviewPending = false,
}: ObligationDrawerInnerProps) {
  const closeRef = useRef<HTMLButtonElement>(null)
  const [fulfilmentStatus, setFulfilmentStatus] = useState<'satisfied' | 'unsatisfied'>(
    obligation.fulfilment_status === 'unsatisfied' ? 'unsatisfied' : 'satisfied',
  )
  const [evidenceDocumentId, setEvidenceDocumentId] = useState(
    obligation.source?.document_id ?? documents[0]?.id ?? '',
  )
  const [quotedText, setQuotedText] = useState(obligation.source?.quoted_text ?? '')
  const [reviewerNote, setReviewerNote] = useState('')

  useEffect(() => {
    closeRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  const sourceDoc = documents.find((doc) => doc.id === obligation.source?.document_id)

  return (
    <div
      className="drawer-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <aside
        className="drawer-panel"
        role="dialog"
        aria-modal="true"
        aria-label={`Obligation detail: ${obligation.requirement}`}
      >
        <div className="drawer-header">
          <div>
            <p className="eyebrow">{obligation.obligation_type.replaceAll('_', ' ')}</p>
            <h2>{obligation.requirement}</h2>
          </div>
          <button
            ref={closeRef}
            type="button"
            className="drawer-close"
            aria-label="Close obligation detail"
            onClick={onClose}
          >
            <CloseIcon size={18} />
          </button>
        </div>

        <div className="pill-row">
          <span className={`pill pill-severity-${obligation.severity}`}>{obligation.severity}</span>
          <span className="pill">Confirmation: {obligation.confirmation_status.replaceAll('_', ' ')}</span>
          <span className={`pill pill-fulfilment-${obligation.fulfilment_status}`}>
            Fulfilment: {obligation.fulfilment_status}
          </span>
        </div>

        <section className="drawer-section">
          <h3>Source evidence & quotation</h3>
          <p className="muted">
            {sourceDoc
              ? `${sourceDoc.filename} (${sourceDoc.document_type})`
              : obligation.source?.document_id || 'Document reference not yet linked'}
            {obligation.source?.page_number ? ` · Page ${obligation.source.page_number}` : ''}
            {obligation.source?.start_character !== undefined && obligation.source?.end_character !== undefined
              ? ` · chars ${obligation.source.start_character}-${obligation.source.end_character}`
              : ''}
          </p>
          {obligation.source?.quoted_text ? (
            <blockquote className="drawer-quote">“{obligation.source.quoted_text}”</blockquote>
          ) : (
            <p className="muted">No verified source quotation attached. Item remains UNVERIFIABLE until linked.</p>
          )}
        </section>

        {obligation.evidence_required?.length ? (
          <section className="drawer-section">
            <h3>Required evidence</h3>
            <ul className="compact-list">
              {obligation.evidence_required.map((reqItem) => (
                <li key={reqItem}>{reqItem}</li>
              ))}
            </ul>
          </section>
        ) : null}

        <section className="drawer-section">
          <h3>Confirmation decision</h3>
          <p className="muted">
            Only confirmed buyer obligations affect contractual readiness decisions. Reject ungrounded AI proposals.
          </p>
          <div className="drawer-actions">
            <button
              type="button"
              disabled={decidePending}
              onClick={() => onDecide(obligation.id, 'confirm')}
            >
              {decidePending ? 'Saving…' : 'Confirm requirement'}
            </button>
            <button
              type="button"
              className="secondary"
              disabled={decidePending}
              onClick={() => onDecide(obligation.id, 'reject')}
            >
              Reject proposal
            </button>
          </div>
        </section>

        <section className="drawer-section">
          <h3>Fulfilment evidence review</h3>
          <form
            className="drawer-form"
            onSubmit={(event) => {
              event.preventDefault()
              if (!evidenceDocumentId || !quotedText.trim()) return
              onReviewFulfilment(obligation.id, {
                status: fulfilmentStatus,
                evidence_document_id: evidenceDocumentId,
                quoted_text: quotedText.trim(),
                reviewer_note: reviewerNote.trim() || undefined,
              })
            }}
          >
            <label>
              Fulfilment verdict
              <select
                value={fulfilmentStatus}
                onChange={(event) => setFulfilmentStatus(event.target.value as 'satisfied' | 'unsatisfied')}
              >
                <option value="satisfied">Satisfied (evidence verified)</option>
                <option value="unsatisfied">Unsatisfied (gap remains)</option>
              </select>
            </label>
            <label>
              Supporting document
              <select
                value={evidenceDocumentId}
                onChange={(event) => setEvidenceDocumentId(event.target.value)}
                required
              >
                <option value="">Select shipment document</option>
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.filename} ({doc.document_type})
                  </option>
                ))}
              </select>
            </label>
            <label>
              Exact supporting quotation
              <textarea
                rows={3}
                value={quotedText}
                onChange={(event) => setQuotedText(event.target.value)}
                placeholder="Paste exact phrase from verified document..."
                required
              />
            </label>
            <label>
              Reviewer note (optional)
              <input
                type="text"
                value={reviewerNote}
                onChange={(event) => setReviewerNote(event.target.value)}
                placeholder="e.g. Verified against signed packing sheet"
              />
            </label>
            <button
              type="submit"
              className="secondary"
              disabled={reviewPending || !evidenceDocumentId || !quotedText.trim()}
            >
              {reviewPending ? 'Submitting review…' : 'Save fulfilment review'}
            </button>
          </form>
        </section>
      </aside>
    </div>
  )
}

export function ObligationDrawer({ obligation, ...rest }: ObligationDrawerProps) {
  if (!obligation) return null
  return <ObligationDrawerInner key={obligation.id} obligation={obligation} {...rest} />
}
