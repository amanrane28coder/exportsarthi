import { useEffect, useRef } from 'react'
import { DEMO_CASES } from '../demo/cases'
import type { DemoCaseId, DemoDocumentFixture } from '../demo/demo-types'
import { ArrowRightIcon, CloseIcon } from './Icons'

export function DemoCaseCards({
  selectedCaseId,
  onSelectCase,
  compact = false,
}: {
  selectedCaseId?: DemoCaseId | null
  onSelectCase: (caseId: DemoCaseId) => void
  compact?: boolean
}) {
  return (
    <div className={`demo-case-grid ${compact ? 'is-compact' : ''}`} aria-label="Explore Realistic Export Scenarios">
      {DEMO_CASES.map((study) => {
        const isSelected = selectedCaseId === study.id
        return (
          <article
            key={study.id}
            className={`demo-case-card ${isSelected ? 'is-selected' : ''}`}
          >
            <div className="demo-case-top">
              <span className="demo-case-num tabular-nums">CASE {study.caseNumber} · {study.id}</span>
              <span className="status-chip status-chip-proposed">{study.industry}</span>
            </div>
            <h3>{study.exporterName}</h3>
            <p className="demo-case-route">
              {study.exporterLocation.split(',')[0]} → {study.destinationLabel}
            </p>
            {!compact && <p className="demo-case-summary">{study.challengeSummary}</p>}
            <div className="demo-case-tags">
              {study.tags.map((tag) => (
                <span key={tag} className="demo-tag">{tag}</span>
              ))}
            </div>
            <div className="demo-case-foot">
              <span className="tabular-nums demo-case-meta">
                {study.obligations.length} obligations · {study.documents.length} docs
              </span>
              <button
                type="button"
                className={isSelected ? 'secondary' : 'demo-open-btn'}
                onClick={() => onSelectCase(study.id)}
              >
                {isSelected ? 'Selected' : 'Open Case'}
                {!isSelected && <ArrowRightIcon size={14} />}
              </button>
            </div>
          </article>
        )
      })}
    </div>
  )
}

export function DocumentPreviewModal({
  document,
  onClose,
}: {
  document: DemoDocumentFixture | null
  onClose: () => void
}) {
  const closeRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!document) return
    closeRef.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [document, onClose])

  if (!document) return null

  return (
    <div
      className="drawer-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div
        className="doc-modal"
        role="dialog"
        aria-modal="true"
        aria-label={`Document preview: ${document.filename}`}
      >
        <div className="drawer-header">
          <div>
            <p className="eyebrow">{document.synthetic_notice}</p>
            <h2>{document.title}</h2>
            <small className="muted">
              {document.filename} · Issuer: {document.issuer}
              {document.issued_date ? ` · Issued ${document.issued_date}` : ''}
            </small>
          </div>
          <button
            ref={closeRef}
            type="button"
            className="drawer-close"
            aria-label="Close document preview"
            onClick={onClose}
          >
            <CloseIcon size={18} />
          </button>
        </div>

        {document.missing_evidence && (
          <div className="notice" role="status">
            <strong>Missing Documentary Evidence</strong>
            <span>This record represents an expected document that has not been supplied yet.</span>
          </div>
        )}

        <div className="doc-preview-lines">
          {document.preview_lines.map((line, index) => (
            <p key={index}>{line}</p>
          ))}
        </div>

        {document.public_path && (
          <div className="doc-modal-actions">
            <a
              href={document.public_path}
              target="_blank"
              rel="noreferrer"
              className="secondary doc-download-link"
            >
              Open raw fixture file ({document.filename}) ↗
            </a>
          </div>
        )}
      </div>
    </div>
  )
}
