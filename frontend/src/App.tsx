import { lazy, Suspense, useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import {
  api,
  type FeasibilityPlanInput,
  type FulfilmentReviewRequest,
  type ShipmentCreate,
  type SourceReference,
} from './api/client'
import {
  AmendmentPanel,
  EvaluationDetails,
  FeasibilityPanel,
} from './ShipmentModulePanels'
import RegulatoryFinancePanel from './modules/regulatory-finance/RegulatoryFinancePanel'
import { createVachanModuleApi } from './modules/vachan/api'

const vachanApi = createVachanModuleApi()
import LandingPage from './LandingPage'

const ImpactGraphPanel = lazy(() => import('./ImpactGraphPanel'))
const OperationsPanel = lazy(() => import('./modules/operations/OperationsPanel'))
const VachanAmendmentsPanel = lazy(() =>
  import('./modules/vachan/VachanAmendmentsPanel').then((m) => ({ default: m.VachanAmendmentsPanel })),
)

const modules = [
  { id: 'vachan', label: 'Vachan' },
  { id: 'amendments', label: 'Amendments' },
  { id: 'feasibility', label: 'Feasibility' },
  { id: 'tithi', label: 'Tithi' },
  { id: 'exposure', label: 'Exposure' },
  { id: 'impact', label: 'Impact Graph' },
]

function formatSourceLocation(source?: SourceReference) {
  if (!source) return null
  const parts: string[] = []
  if (source.page_number !== undefined) parts.push(`Page ${source.page_number}`)
  if (source.cell_reference) parts.push(`Cell ${source.cell_reference}`)
  if (source.start_character !== undefined && source.end_character !== undefined) {
    parts.push(`chars ${source.start_character}-${source.end_character}`)
  }
  return parts.length ? parts.join(' · ') : null
}

function FulfilmentReviewForm({
  onReview,
  pending,
}: {
  onReview: (payload: FulfilmentReviewRequest) => void
  pending: boolean
}) {
  const [status, setStatus] = useState<FulfilmentReviewRequest['status']>('satisfied')
  const [documentId, setDocumentId] = useState('')
  const [quotedText, setQuotedText] = useState('')
  const [startCharacter, setStartCharacter] = useState('')
  const [endCharacter, setEndCharacter] = useState('')
  const [reviewerNote, setReviewerNote] = useState('')

  return (
    <form
      className="review-form"
      onSubmit={(event) => {
        event.preventDefault()
        onReview({
          status,
          evidence_document_id: documentId,
          quoted_text: quotedText,
          start_character: startCharacter === '' ? undefined : Number(startCharacter),
          end_character: endCharacter === '' ? undefined : Number(endCharacter),
          reviewer_note: reviewerNote || undefined,
        })
      }}
    >
      <select aria-label="Fulfilment status" value={status} onChange={(event) => setStatus(event.target.value as FulfilmentReviewRequest['status'])}>
        <option value="satisfied">Satisfied</option>
        <option value="unsatisfied">Unsatisfied</option>
      </select>
      <input
        aria-label="Evidence document ID"
        placeholder="Evidence document ID"
        value={documentId}
        onChange={(event) => setDocumentId(event.target.value)}
        required
      />
      <input
        aria-label="Exact evidence quotation"
        placeholder="Exact quotation"
        value={quotedText}
        onChange={(event) => setQuotedText(event.target.value)}
        required
      />
      <input
        aria-label="Start character"
        type="number"
        min="0"
        placeholder="Start character"
        value={startCharacter}
        onChange={(event) => setStartCharacter(event.target.value)}
      />
      <input
        aria-label="End character"
        type="number"
        min="0"
        placeholder="End character"
        value={endCharacter}
        onChange={(event) => setEndCharacter(event.target.value)}
      />
      <input
        aria-label="Reviewer note"
        placeholder="Reviewer note"
        value={reviewerNote}
        onChange={(event) => setReviewerNote(event.target.value)}
      />
      <button type="submit" disabled={pending}>
        {pending ? 'Saving review…' : 'Submit evidence review'}
      </button>
    </form>
  )
}

function ShipmentWorkspace({ onHome }: { onHome: () => void }) {
  const queryClient = useQueryClient()
  const [selectedShipmentId, setSelectedShipmentId] = useState<string | null>(null)
  const [evaluationDate, setEvaluationDate] = useState('')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [navNotice, setNavNotice] = useState('')
  const [documentType, setDocumentType] = useState('purchase_order')
  const { register, handleSubmit, reset } = useForm<ShipmentCreate>({
    defaultValues: {
      buyer_name: '',
      product_description: '',
      destination_country: '',
    },
  })

  const health = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    retry: false,
  })
  const shipments = useQuery({
    queryKey: ['shipments'],
    queryFn: api.listShipments,
  })
  const obligations = useQuery({
    queryKey: ['obligations', selectedShipmentId],
    queryFn: () => api.listObligations(selectedShipmentId as string),
    enabled: Boolean(selectedShipmentId),
  })
  const workspace = useQuery({
    queryKey: ['workspace', selectedShipmentId],
    queryFn: () => api.getWorkspace(selectedShipmentId as string),
    enabled: Boolean(selectedShipmentId),
  })
  const createShipment = useMutation({
    mutationFn: api.createShipment,
    onSuccess: (shipment) => {
      queryClient.invalidateQueries({ queryKey: ['shipments'] })
      setSelectedShipmentId(shipment.id)
      reset()
    },
  })
  const decideObligation = useMutation({
    mutationFn: ({ obligationId, decision }: { obligationId: string; decision: 'confirm' | 'reject' }) =>
      api.decideObligation(selectedShipmentId as string, obligationId, decision),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['obligations', selectedShipmentId] })
      queryClient.invalidateQueries({ queryKey: ['workspace', selectedShipmentId] })
    },
  })
  const reviewFulfilment = useMutation({
    mutationFn: ({ obligationId, payload }: { obligationId: string; payload: FulfilmentReviewRequest }) =>
      api.reviewFulfilment(selectedShipmentId as string, obligationId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['obligations', selectedShipmentId] })
      queryClient.invalidateQueries({ queryKey: ['workspace', selectedShipmentId] })
    },
  })
  const evaluateShipment = useMutation({
    mutationFn: () =>
      api.evaluateShipment(
        selectedShipmentId as string,
        evaluationDate || undefined,
        'filing',
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workspace', selectedShipmentId] })
    },
  })
  const uploadDocument = useMutation({
    mutationFn: async () => {
      const document = await api.uploadDocument(
        selectedShipmentId as string,
        selectedFile as File,
        documentType,
      )
      // Upload alone does nothing visible; extract immediately so a PO
      // upload shows obligations instead of silently buffering.
      return api.extractDocument(selectedShipmentId as string, document.id)
    },
    onSuccess: () => {
      setSelectedFile(null)
      queryClient.invalidateQueries({ queryKey: ['workspace', selectedShipmentId] })
      queryClient.invalidateQueries({ queryKey: ['obligations', selectedShipmentId] })
    },
  })
  const extractDocument = useMutation({
    mutationFn: ({ shipmentId, documentId }: { shipmentId: string; documentId: string }) =>
      api.extractDocument(shipmentId, documentId),
    onSuccess: (_result, variables) => {
      queryClient.invalidateQueries({ queryKey: ['workspace', variables.shipmentId] })
      queryClient.invalidateQueries({ queryKey: ['obligations', variables.shipmentId] })
    },
  })
  const resolveAmendment = useMutation({
    mutationFn: ({
      amendmentId,
      decision,
      note,
    }: {
      amendmentId: string
      decision: 'confirm_supersession' | 'reject_supersession' | 'needs_review'
      note: string
    }) => api.resolveAmendment(selectedShipmentId as string, amendmentId, decision, note || undefined),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workspace', selectedShipmentId] })
      queryClient.invalidateQueries({ queryKey: ['obligations', selectedShipmentId] })
    },
  })
  const saveFeasibility = useMutation({
    mutationFn: (plan: FeasibilityPlanInput) => api.setFeasibilityPlan(selectedShipmentId as string, plan),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workspace', selectedShipmentId] })
    },
  })
  useEffect(() => {
    if (!selectedShipmentId && shipments.data?.items.length) {
      setSelectedShipmentId(shipments.data.items[0].id)
    }
  }, [selectedShipmentId, shipments.data])
  const selectedShipment = shipments.data?.items.find(
    (shipment) => shipment.id === selectedShipmentId,
  )

  return (
    <div className="app-shell workspace-shell">
      <aside className="sidebar" aria-label="Shipment workspace navigation">
        <div className="brand">
          <strong>ExportSarthi</strong>
          <span>Fulfilment intelligence</span>
        </div>
        <nav>
          <a href="#overview" className="nav-link active">
            <span>Overview</span>
          </a>
          {selectedShipmentId && (
            <a className="nav-link" href="#documents">
              <span>Documents</span>
            </a>
          )}
          {modules.map((module) => (
            <a
              className="nav-link"
              href={`#${module.id}`}
              key={module.id}
              onClick={(event) => {
                if (!selectedShipmentId) {
                  event.preventDefault()
                  setNavNotice('Create or open a shipment first — module panels load per shipment.')
                  document.getElementById('shipment-bar')?.scrollIntoView({ behavior: 'smooth' })
                }
              }}
            >
              <span>{module.label}</span>
            </a>
          ))}
          <a className="nav-link" href="#final">
            <span>Final readiness</span>
          </a>
        </nav>
      </aside>

      <main>
        <header className="topbar">
          <div>
            <button className="workspace-back" type="button" onClick={onHome}>
              <span aria-hidden="true">←</span> ExportSarthi home
            </button>
            <p className="eyebrow">Shipment workspace</p>
            <h1>ExportSarthi</h1>
          </div>
          <div
            className={`api-status ${health.isError ? 'offline' : health.data?.status === 'degraded' ? 'degraded' : health.isSuccess ? 'connected' : 'pending'}`}
            role="status"
          >
            <span aria-hidden="true" />
            {health.isLoading
              ? 'Checking API'
              : health.isError
                ? 'API offline'
                : health.data?.status === 'degraded'
                  ? 'API degraded'
                  : 'API connected'}
          </div>
        </header>
        <section className="health-details" aria-label="Backend service health" aria-live="polite">
          <span>API: {health.isLoading ? 'checking' : health.isError ? 'unavailable' : health.data?.status ?? 'unknown'}</span>
          <span>Database: {health.data?.database ?? 'not reported'}</span>
          <span>Storage: {health.data?.storage ?? 'not reported'}</span>
          {health.data?.version && <span>Contract: {health.data.version}</span>}
        </section>

        <section className="shipment-bar" id="shipment-bar" aria-label="Selected shipment">
          <div>
            <p className="eyebrow">Shipment context</p>
            <strong>
              {selectedShipment
                ? `${selectedShipment.buyer_name ?? 'Buyer'} · ${selectedShipment.shipment_reference ?? selectedShipment.id}`
                : 'No shipment selected'}
            </strong>
          </div>
          <form
            className="shipment-form"
            onSubmit={handleSubmit((payload) => createShipment.mutate(payload))}
          >
            <input
              aria-label="Buyer name"
              placeholder="Buyer name"
              {...register('buyer_name', { required: true })}
            />
            <input
              aria-label="Product description"
              placeholder="Product description"
              {...register('product_description', { required: true })}
            />
            <input
              aria-label="Destination country"
              placeholder="Destination country"
              {...register('destination_country', { required: true })}
            />
            <button type="submit" disabled={createShipment.isPending}>
              {createShipment.isPending ? 'Creating…' : 'Create shipment'}
            </button>
          </form>
        </section>

        {shipments.data?.items.length ? (
          <section className="shipment-list" aria-label="Open shipment">
            <label htmlFor="shipment-select">Open shipment</label>
            <select
              id="shipment-select"
              value={selectedShipmentId ?? ''}
              onChange={(event) => setSelectedShipmentId(event.target.value || null)}
            >
              <option value="">Select a shipment</option>
              {shipments.data.items.map((shipment) => (
                <option value={shipment.id} key={shipment.id}>
                  {shipment.buyer_name || shipment.shipment_reference || shipment.id}
                </option>
              ))}
            </select>
          </section>
        ) : null}

        <section className="readiness" id="overview">
          <div>
            <p className="eyebrow">Readiness spine</p>
            <h2>Is this shipment ready to file?</h2>
            <p className="muted">
              {selectedShipment
                ? 'The workspace is aggregating backend blockers, warnings and unverifiable evidence.'
                : 'No shipment is selected. The workspace will aggregate backend blockers, warnings and unverifiable evidence across all six modules.'}
            </p>
          </div>
          <div className="readiness-state">
            <span>
              {workspace.data
                ? workspace.data.evaluation.verdict.replaceAll('_', ' ').toUpperCase()
                : selectedShipment
                  ? 'EVALUATING'
                  : 'NEEDS SHIPMENT'}
            </span>
            <strong>
              {workspace.data
                ? `${workspace.data.evaluation.blockers.length} blockers · ${workspace.data.evaluation.unverifiable_items.length} unverifiable`
                : 'Not evaluated'}
            </strong>
            {selectedShipmentId && (
              <div className="evaluation-action">
                <input
                  aria-label="Evaluation date"
                  type="date"
                  value={evaluationDate}
                  onChange={(event) => setEvaluationDate(event.target.value)}
                />
                <button type="button" onClick={() => evaluateShipment.mutate()} disabled={evaluateShipment.isPending}>
                  {evaluateShipment.isPending ? 'Evaluating…' : 'Run evaluation'}
                </button>
              </div>
            )}
          </div>
        </section>

        {navNotice && !selectedShipmentId && (
          <div className="notice" role="status"><strong>Pick a shipment</strong><span>{navNotice}</span></div>
        )}
        {health.isError && (
          <div className="notice" role="alert">
            <strong>Backend unavailable</strong>
            <span>
              Start FastAPI or set VITE_API_BASE_URL. No readiness verdict or
              shipment decisions are being simulated in this screen.
            </span>
          </div>
        )}
        {shipments.isLoading && <p className="muted" role="status">Loading shipments…</p>}
        {shipments.data && shipments.data.items.length === 0 && (
          <p className="muted">No shipments found. Create one to start a workspace.</p>
        )}
        {shipments.isError && (
          <div className="notice" role="alert">
            <strong>Shipments unavailable</strong>
            <span>{shipments.error.message}</span>
          </div>
        )}
        {createShipment.isError && (
          <div className="notice" role="alert"><strong>Shipment was not created</strong><span>{createShipment.error.message}</span></div>
        )}
        {selectedShipmentId && workspace.isLoading && <p className="muted" role="status">Loading shipment workspace…</p>}
        {selectedShipmentId && workspace.isError && (
          <div className="notice" role="alert"><strong>Workspace unavailable</strong><span>{workspace.error.message}</span></div>
        )}

        {selectedShipmentId && (
          <section className="vachan-panel" id="vachan">
            <div className="section-heading">
              <div>
                <p className="eyebrow">Vachan — Buyer obligations</p>
                <h2>Buyer requirements awaiting evidence review</h2>
              </div>
              {obligations.isLoading && <span className="muted">Loading obligations…</span>}
            </div>
            {obligations.isError && (
              <div className="notice" role="alert">
                <strong>Obligations unavailable</strong>
                <span>{obligations.error.message}</span>
              </div>
            )}
            {decideObligation.isError && <p className="inline-error" role="alert">{decideObligation.error.message}</p>}
            {reviewFulfilment.isError && <p className="inline-error" role="alert">{reviewFulfilment.error.message}</p>}
            {obligations.data?.items.length ? (
              <div className="obligation-list">
                {obligations.data.items.map((obligation) => (
                  <article className={`obligation severity-${obligation.severity}`} key={obligation.id}>
                    <div>
                      <p className="eyebrow">{obligation.obligation_type}</p>
                      <h3>{obligation.requirement}</h3>
                      {obligation.source?.quoted_text && (
                        <blockquote>“{obligation.source.quoted_text}”</blockquote>
                      )}
                      <p className="muted">
                        {obligation.confirmation_status} · {obligation.fulfilment_status}
                      </p>
                    </div>
                    {obligation.confirmation_status === 'proposed' && (
                      <div className="obligation-actions">
                        <button
                          type="button"
                          onClick={() => decideObligation.mutate({ obligationId: obligation.id, decision: 'confirm' })}
                        >
                          Confirm
                        </button>
                        <button
                          type="button"
                          className="secondary"
                          onClick={() => decideObligation.mutate({ obligationId: obligation.id, decision: 'reject' })}
                        >
                          Reject
                        </button>
                      </div>
                    )}
                    {obligation.confirmation_status === 'confirmed' && (
                      <FulfilmentReviewForm
                        pending={reviewFulfilment.isPending}
                        onReview={(payload) =>
                          reviewFulfilment.mutate({
                            obligationId: obligation.id,
                            payload,
                          })
                        }
                      />
                    )}
                  </article>
                ))}
              </div>
            ) : !obligations.isLoading ? (
              <p className="muted">No obligations have been created for this shipment.</p>
            ) : null}
          </section>
        )}

        {selectedShipmentId && (
          <section className="detail-panel" id="documents">
            <div className="section-heading">
              <div>
                <p className="eyebrow">Evidence and documents</p>
                <h2>Shipment documents</h2>
              </div>
              {workspace.data?.documents.length ? (
                <span className="muted">{workspace.data.documents.length} document(s)</span>
              ) : null}
            </div>
            <form
              className="upload-form"
              onSubmit={(event) => {
                event.preventDefault()
                if (selectedFile) uploadDocument.mutate()
              }}
            >
              <input
                aria-label="Document file"
                type="file"
                accept=".txt,.csv,.eml,.pdf,.docx,.xls,.xlsx"
                onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)}
                required
              />
              <select
                aria-label="Document type"
                value={documentType}
                onChange={(event) => setDocumentType(event.target.value)}
              >
                <option value="purchase_order">Purchase order</option>
                <option value="buyer_email">Buyer email</option>
                <option value="specification">Specification</option>
                <option value="invoice">Invoice</option>
                <option value="packing_list">Packing list</option>
                <option value="certificate">Certificate</option>
                <option value="shipping_instruction">Shipping instruction</option>
                <option value="other">Other</option>
              </select>
              <button type="submit" disabled={!selectedFile || uploadDocument.isPending}>
                {uploadDocument.isPending ? 'Uploading + extracting… (≤30s)' : 'Upload + extract'}
              </button>
            </form>
            <p className="muted">
              Supported extraction formats: TXT, CSV, EML, PDF, DOCX, XLSX (legacy .xls is stored without extraction).
            </p>
            {workspace.data?.documents.length ? (
              <div className="document-list">
                {workspace.data.documents.map((document) => (
                  <article className="document-row" key={document.id}>
                    <strong>{document.filename}</strong>
                    <span>{document.document_type}</span>
                    <span>
                      {document.processing_status}
                      {document.source_reference_count ? ` · ${document.source_reference_count} source ref(s)` : ''}
                    </span>
                    <button
                      type="button"
                      className="secondary"
                      disabled={extractDocument.isPending}
                      onClick={() => extractDocument.mutate({ shipmentId: selectedShipmentId as string, documentId: document.id })}
                    >
                      {extractDocument.isPending && extractDocument.variables?.documentId === document.id
                        ? 'Extracting… (≤30s)'
                        : 'Extract facts'}
                    </button>
                  </article>
                ))}
              </div>
            ) : (
              <p className="muted">No documents have been uploaded.</p>
            )}
            {uploadDocument.isError && <p className="inline-error" role="alert">{uploadDocument.error.message}</p>}
            {extractDocument.isError && extractDocument.variables?.shipmentId === selectedShipmentId && <p className="inline-error" role="alert">{extractDocument.error.message}</p>}
            {extractDocument.data && extractDocument.variables?.shipmentId === selectedShipmentId && (
              <div className="extraction-result" aria-live="polite">
                <h3>Extraction result · {extractDocument.data.status}</h3>
                {extractDocument.data.warnings?.length ? (
                  <ul className="extraction-warnings" role="status">
                    {extractDocument.data.warnings.map((warning) => (
                      <li className="inline-warning" key={warning}>{warning}</li>
                    ))}
                  </ul>
                ) : null}
                {extractDocument.data.facts.length ? (
                  <ul>
                    {extractDocument.data.facts.map((fact) => {
                      const location = formatSourceLocation(fact.source)
                      return (
                        <li key={fact.id}>
                          <strong>{fact.field_name}</strong>: {JSON.stringify(fact.proposed_value ?? fact.normalized_value ?? null)}
                          {fact.normalized_value !== undefined && fact.normalized_value !== null && fact.normalized_value !== fact.proposed_value
                            ? ` (normalized: ${JSON.stringify(fact.normalized_value)})`
                            : ''}
                          {' · '}{fact.verification_status}
                          {fact.confidence !== undefined ? ` · ${Math.round(fact.confidence * 100)}%` : ''}
                          {location ? ` · ${location}` : ''}
                          {fact.source?.quoted_text ? <blockquote>{fact.source.quoted_text}</blockquote> : null}
                        </li>
                      )
                    })}
                  </ul>
                ) : <p className="muted">No structured facts were extracted for this document.</p>}
                {extractDocument.data.candidate_obligations?.length ? (
                  <div className="candidate-obligations-summary">
                    <p>
                      Proposed <strong>{extractDocument.data.candidate_obligations.length}</strong> Vachan obligation(s) awaiting human confirmation:
                    </p>
                    <ul>
                      {extractDocument.data.candidate_obligations.map((obligation) => (
                        <li key={obligation.id}>
                          <strong>{obligation.obligation_type}</strong>: {obligation.requirement}
                          {formatSourceLocation(obligation.source) ? ` (${formatSourceLocation(obligation.source)})` : ''}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>
            )}
            {workspace.data?.extracted_facts?.length ? (
              <div className="extraction-result">
                <h3>Persisted extracted facts ({workspace.data.extracted_facts.length})</h3>
                <ul>
                  {workspace.data.extracted_facts.map((fact) => {
                    const location = formatSourceLocation(fact.source)
                    return (
                      <li key={fact.id}>
                        <strong>{fact.field_name}</strong>: {JSON.stringify(fact.proposed_value ?? fact.normalized_value ?? null)}
                        {' · '}{fact.verification_status}
                        {location ? ` · ${location}` : ''}
                        {fact.source?.quoted_text ? <blockquote>{fact.source.quoted_text}</blockquote> : null}
                      </li>
                    )
                  })}
                </ul>
              </div>
            ) : null}
          </section>
        )}

        {selectedShipmentId && workspace.data && (
          <section className="detail-grid" aria-label="Shipment module workflows">
            <AmendmentPanel
              amendments={workspace.data.amendments}
              onResolve={(amendmentId, decision, note) => resolveAmendment.mutate({ amendmentId, decision, note })}
              pending={resolveAmendment.isPending}
              error={resolveAmendment.error}
            />
            <FeasibilityPanel
              result={workspace.data.feasibility}
              onSave={(plan) => saveFeasibility.mutate(plan)}
              pending={saveFeasibility.isPending}
              error={saveFeasibility.error}
            />
            <RegulatoryFinancePanel
              shipmentId={selectedShipmentId}
              exposures={workspace.data.exposures}
              obligations={workspace.data.obligations}
            />
            <Suspense fallback={<p className="muted" role="status">Loading interactive shipment graph…</p>}>
              <ImpactGraphPanel graph={workspace.data.impact_graph} />
            </Suspense>
            <Suspense fallback={<p className="muted" role="status">Loading operational intelligence…</p>}>
              <OperationsPanel shipmentId={selectedShipmentId} />
            </Suspense>
            <Suspense fallback={<p className="muted" role="status">Loading Vachan amendments…</p>}>
              <VachanAmendmentsPanel shipmentId={selectedShipmentId} api={vachanApi} />
            </Suspense>
          </section>
        )}

        <section className="module-grid" aria-label="Connected modules">
          {modules.map((module, index) => (
            <article
            className="module-card"
            id={`summary-${module.id}`}
            key={module.id}
            role="button"
            tabIndex={0}
            title={selectedShipmentId ? `Open ${module.label} panel` : 'Create or open a shipment first'}
            onClick={() => {
              if (selectedShipmentId) document.getElementById(module.id)?.scrollIntoView({ behavior: 'smooth' })
              else {
                setNavNotice('Create or open a shipment first — module panels load per shipment.')
                document.getElementById('shipment-bar')?.scrollIntoView({ behavior: 'smooth' })
              }
            }}
          >
              <span className="module-index">{String(index + 1).padStart(2, '0')}</span>
              <div>
                <p className="eyebrow">Module</p>
                <h3>{module.label}</h3>
                <p>
                  {!workspace.data
                    ? 'Waiting for a selected shipment and backend workspace payload.'
                    : module.id === 'vachan'
                      ? `${workspace.data.obligations.length} obligation(s)`
                      : module.id === 'amendments'
                        ? `${workspace.data.amendments.length} amendment(s)`
                        : module.id === 'feasibility'
                          ? `${typeof workspace.data.feasibility === 'object' && workspace.data.feasibility && 'status' in workspace.data.feasibility
                              ? String(workspace.data.feasibility.status)
                              : 'Status unavailable'}`
                          : module.id === 'tithi'
                            ? 'Replay uses dated rule findings from the backend'
                            : module.id === 'exposure'
                              ? `${workspace.data.exposures.length} exposure item(s)`
                              : `${workspace.data.impact_graph.nodes.length} nodes · ${workspace.data.impact_graph.edges.length} edges`}
                </p>
              </div>
            </article>
          ))}
        </section>

        <section className="final-panel" id="final">
          <p className="eyebrow">Final readiness</p>
          <h2>{workspace.data ? workspace.data.evaluation.verdict.replaceAll('_', ' ') : 'Awaiting evaluation'}</h2>
          {workspace.data ? (
            <>
              <p>{workspace.data.evaluation.blockers.length} blocker(s) · {workspace.data.evaluation.warnings.length} warning(s) · {workspace.data.evaluation.unverifiable_items.length} unverifiable item(s)</p>
              <EvaluationDetails evaluation={workspace.data.evaluation} />
            </>
          ) : <p className="muted">Create or open a shipment to run the canonical evaluation.</p>}
          {evaluateShipment.isError && <p className="inline-error" role="alert">{evaluateShipment.error.message}</p>}
        </section>
      </main>
    </div>
  )
}

function App() {
  const [view, setView] = useState<'home' | 'workspace'>('home')
  const [workspaceOpened, setWorkspaceOpened] = useState(false)

  const openWorkspace = () => {
    setWorkspaceOpened(true)
    setView('workspace')
  }

  return (
    <>
      <div hidden={view !== 'home'}>
        <LandingPage onOpenWorkspace={openWorkspace} />
      </div>
      {workspaceOpened && (
        <div hidden={view !== 'workspace'}>
          <ShipmentWorkspace onHome={() => setView('home')} />
        </div>
      )}
    </>
  )
}

export default App
