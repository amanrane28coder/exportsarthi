import { lazy, Suspense, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import {
  api,
  type Evaluation,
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
import LandingPage from './LandingPage'
import {
  BrandMark,
  CalendarClockIcon,
  FileCheckIcon,
  GitBranchIcon,
  LayoutGridIcon,
  NetworkIcon,
  ScaleIcon,
  ShieldAlertIcon,
} from './components/Icons'

const vachanApi = createVachanModuleApi()

const ImpactGraphPanel = lazy(() => import('./ImpactGraphPanel'))
const OperationsPanel = lazy(() => import('./modules/operations/OperationsPanel'))
const VachanAmendmentsPanel = lazy(() =>
  import('./modules/vachan/VachanAmendmentsPanel').then((m) => ({
    default: m.VachanAmendmentsPanel,
  })),
)

type WorkspaceSection =
  | 'overview'
  | 'vachan'
  | 'amendments'
  | 'feasibility'
  | 'tithi'
  | 'exposure'
  | 'impact'
  | 'all'

const modules: Array<{ id: Exclude<WorkspaceSection, 'overview' | 'all'>; label: string; subtitle: string }> = [
  { id: 'vachan', label: 'Vachan', subtitle: 'Buyer obligations' },
  { id: 'amendments', label: 'Amendments', subtitle: 'Version chronology' },
  { id: 'feasibility', label: 'Feasibility', subtitle: 'Schedule & ops' },
  { id: 'tithi', label: 'Tithi', subtitle: 'Dated rules' },
  { id: 'exposure', label: 'Exposure', subtitle: 'Money-at-Risk' },
  { id: 'impact', label: 'Impact Graph', subtitle: 'Dependencies' },
]

function moduleIcon(id: string) {
  switch (id) {
    case 'vachan':
      return <FileCheckIcon size={16} />
    case 'amendments':
      return <GitBranchIcon size={16} />
    case 'feasibility':
      return <CalendarClockIcon size={16} />
    case 'tithi':
      return <ScaleIcon size={16} />
    case 'exposure':
      return <ShieldAlertIcon size={16} />
    default:
      return <NetworkIcon size={16} />
  }
}

function verdictTone(verdict?: Evaluation['verdict']) {
  switch (verdict) {
    case 'ready_to_file':
      return 'ready'
    case 'not_ready':
      return 'blocked'
    case 'ready_with_warnings':
      return 'warning'
    default:
      return 'unverifiable'
  }
}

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
  const [expanded, setExpanded] = useState(false)
  const [status, setStatus] = useState<FulfilmentReviewRequest['status']>('satisfied')
  const [documentId, setDocumentId] = useState('')
  const [quotedText, setQuotedText] = useState('')
  const [startCharacter, setStartCharacter] = useState('')
  const [endCharacter, setEndCharacter] = useState('')
  const [reviewerNote, setReviewerNote] = useState('')

  if (!expanded) {
    return (
      <div className="obligation-review-toggle">
        <button
          type="button"
          className="secondary"
          onClick={() => setExpanded(true)}
        >
          Link fulfilment evidence
        </button>
      </div>
    )
  }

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
      <div className="review-form-head">
        <strong>Record fulfilment evidence</strong>
        <button
          type="button"
          className="text-button"
          onClick={() => setExpanded(false)}
        >
          Collapse
        </button>
      </div>
      <select
        aria-label="Fulfilment status"
        value={status}
        onChange={(event) => setStatus(event.target.value as FulfilmentReviewRequest['status'])}
      >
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
  // undefined = auto-select first shipment when loaded; '' = explicitly deselected; string = selected ID
  const [selectedShipmentState, setSelectedShipmentState] = useState<string | null | undefined>(undefined)
  const [activeSection, setActiveSection] = useState<WorkspaceSection>('overview')
  const [obligationFilter, setObligationFilter] = useState<'all' | 'proposed' | 'confirmed'>('all')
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

  const selectedShipmentId =
    selectedShipmentState === undefined
      ? (shipments.data?.items[0]?.id ?? null)
      : (selectedShipmentState || null)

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
      setSelectedShipmentState(shipment.id)
      setNavNotice('')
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
    mutationFn: () =>
      api.uploadDocument(
        selectedShipmentId as string,
        selectedFile as File,
        documentType,
      ),
    onSuccess: () => {
      setSelectedFile(null)
      queryClient.invalidateQueries({ queryKey: ['workspace', selectedShipmentId] })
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

  const selectedShipment = shipments.data?.items.find(
    (shipment) => shipment.id === selectedShipmentId,
  )

  const filteredObligations = (obligations.data?.items ?? []).filter((obligation) =>
    obligationFilter === 'all' ? true : obligation.confirmation_status === obligationFilter,
  )

  const openModuleSection = (target: WorkspaceSection, elementId?: string) => {
    if (!selectedShipmentId && target !== 'overview') {
      setNavNotice('Create or open a shipment first — module panels load per shipment.')
      document.getElementById('shipment-bar')?.scrollIntoView({ behavior: 'smooth' })
      return
    }
    setNavNotice('')
    setActiveSection(target)
    if (elementId) {
      window.requestAnimationFrame(() => {
        document.getElementById(elementId)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      })
    }
  }

  const evaluation = workspace.data?.evaluation
  const verdict = evaluation?.verdict
  const showOverviewCore = activeSection === 'overview' || activeSection === 'all'
  const showVachanModule = activeSection === 'vachan' || activeSection === 'amendments' || activeSection === 'all'
  const showFeasibilityModule = activeSection === 'feasibility' || activeSection === 'all'
  const showTithiExposureModule = activeSection === 'tithi' || activeSection === 'exposure' || activeSection === 'all'
  const showImpactModule = activeSection === 'impact' || activeSection === 'all'

  return (
    <div className="app-shell workspace-shell">
      <aside className="sidebar" aria-label="Shipment workspace navigation">
        <div className="brand">
          <div className="brand-row">
            <BrandMark size={28} />
            <div>
              <strong>ExportSarthi</strong>
              <span>Fulfilment intelligence</span>
            </div>
          </div>
        </div>

        <nav>
          <button
            type="button"
            className={`nav-link ${activeSection === 'overview' ? 'active' : ''}`}
            onClick={() => openModuleSection('overview', 'overview')}
          >
            <LayoutGridIcon size={16} />
            <span>Overview</span>
          </button>

          {selectedShipmentId && (
            <button
              type="button"
              className="nav-link"
              onClick={() => openModuleSection('overview', 'documents')}
            >
              <FileCheckIcon size={16} />
              <span>Documents</span>
              {workspace.data?.documents.length ? (
                <em className="nav-count tabular-nums">{workspace.data.documents.length}</em>
              ) : null}
            </button>
          )}

          <div className="sidebar-divider" aria-hidden="true">Modules</div>

          {modules.map((module) => (
            <button
              key={module.id}
              type="button"
              className={`nav-link ${activeSection === module.id ? 'active' : ''}`}
              onClick={() => openModuleSection(module.id, module.id)}
            >
              {moduleIcon(module.id)}
              <span>{module.label}</span>
            </button>
          ))}

          <div className="sidebar-divider" aria-hidden="true">Audit</div>

          <button
            type="button"
            className={`nav-link ${activeSection === 'all' ? 'active' : ''}`}
            onClick={() => openModuleSection('all', 'final')}
          >
            <ShieldAlertIcon size={16} />
            <span>Final readiness</span>
          </button>
        </nav>

        <div className="sidebar-footer">
          <small>Decision Authority</small>
          <p>Deterministic Python backend · Unknowns remain UNVERIFIABLE</p>
        </div>
      </aside>

      <main className="workspace-main">
        <header className="topbar">
          <div className="topbar-left">
            <div className="topbar-breadcrumbs" aria-label="Breadcrumb">
              <button className="workspace-back" type="button" onClick={onHome}>
                <span aria-hidden="true">←</span> ExportSarthi home
              </button>
              <span aria-hidden="true" className="crumb-sep">/</span>
              <span>Shipment workspace</span>
              {selectedShipment && (
                <>
                  <span aria-hidden="true" className="crumb-sep">/</span>
                  <strong className="crumb-current">
                    {selectedShipment.shipment_reference ?? selectedShipment.buyer_name}
                  </strong>
                </>
              )}
            </div>
            <p className="eyebrow">Pre-flight operations control</p>
            <h1>ExportSarthi</h1>
          </div>

          <div className="topbar-right">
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
            <section className="health-details" aria-label="Backend service health" aria-live="polite">
              <span>API: {health.isLoading ? 'checking' : health.isError ? 'unavailable' : health.data?.status ?? 'unknown'}</span>
              <span>Database: {health.data?.database ?? 'not reported'}</span>
              <span>Storage: {health.data?.storage ?? 'not reported'}</span>
              {health.data?.version && <span>Contract: {health.data.version}</span>}
            </section>
          </div>
        </header>

        <section className="shipment-bar" id="shipment-bar" aria-label="Selected shipment">
          <div className="shipment-context-group">
            <div className="shipment-context-summary">
              <p className="eyebrow">Shipment context</p>
              <strong>
                {selectedShipment
                  ? `${selectedShipment.buyer_name ?? 'Buyer'} · ${selectedShipment.shipment_reference ?? selectedShipment.id}`
                  : 'No shipment selected'}
              </strong>
              {selectedShipment && (
                <p className="shipment-meta-line">
                  {selectedShipment.product_description} → {selectedShipment.destination_country}
                  {selectedShipment.incoterm ? ` · ${selectedShipment.incoterm}` : ''}
                  {selectedShipment.currency && selectedShipment.contract_value
                    ? ` · ${selectedShipment.currency} ${selectedShipment.contract_value}`
                    : ''}
                </p>
              )}
            </div>

            {shipments.data?.items.length ? (
              <div className="shipment-list">
                <label htmlFor="shipment-select">Open shipment</label>
                <select
                  id="shipment-select"
                  value={selectedShipmentId ?? ''}
                  onChange={(event) => setSelectedShipmentState(event.target.value)}
                >
                  <option value="">Select a shipment</option>
                  {shipments.data.items.map((shipment) => (
                    <option value={shipment.id} key={shipment.id}>
                      {shipment.buyer_name || shipment.shipment_reference || shipment.id}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}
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

        <section className={`readiness readiness-${verdictTone(verdict)}`} id="overview">
          <div className="readiness-main">
            <p className="eyebrow">Readiness spine</p>
            <h2>Is this shipment ready to file?</h2>
            <p className="muted">
              {selectedShipment
                ? 'Aggregating confirmed buyer obligations, amendment precedence, schedule slack, dated statutory rules and decimal-safe financial exposure.'
                : 'No shipment is selected. Create or open a shipment above to aggregate backend blockers, warnings and unverifiable evidence across all six modules.'}
            </p>
            {evaluation?.recommended_actions?.length ? (
              <div className="readiness-actions-preview">
                <strong>Top ranked actions</strong>
                <ul>
                  {evaluation.recommended_actions.slice(0, 3).map((action, index) => (
                    <li key={`top-action-${index}`}>
                      {Object.values(action).map(String).join(' · ')}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>

          <div className="readiness-state">
            <span className={`verdict-badge verdict-${verdictTone(verdict)}`}>
              {evaluation
                ? evaluation.verdict.replaceAll('_', ' ').toUpperCase()
                : selectedShipment
                  ? 'EVALUATING'
                  : 'NEEDS SHIPMENT'}
            </span>
            <strong className="tabular-nums">
              {evaluation
                ? `${evaluation.blockers.length} blockers · ${evaluation.unverifiable_items.length} unverifiable`
                : 'Not evaluated'}
            </strong>
            {evaluation && (
              <small className="muted tabular-nums">
                {evaluation.warnings.length} warning(s) · {new Date(evaluation.evaluated_at).toLocaleString()}
              </small>
            )}
            {selectedShipmentId && (
              <div className="evaluation-action">
                <input
                  aria-label="Evaluation date"
                  type="date"
                  value={evaluationDate}
                  onChange={(event) => setEvaluationDate(event.target.value)}
                />
                <button
                  type="button"
                  onClick={() => evaluateShipment.mutate()}
                  disabled={evaluateShipment.isPending}
                >
                  {evaluateShipment.isPending ? 'Evaluating…' : 'Run evaluation'}
                </button>
              </div>
            )}
          </div>
        </section>

        {/* Workspace View Switcher */}
        <div className="workspace-view-tabs" role="tablist" aria-label="Workspace module views">
          <button
            type="button"
            role="tab"
            aria-selected={activeSection === 'overview'}
            className={`workspace-tab ${activeSection === 'overview' ? 'is-active' : ''}`}
            onClick={() => openModuleSection('overview')}
          >
            Command Overview
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSection === 'vachan' || activeSection === 'amendments'}
            className={`workspace-tab ${activeSection === 'vachan' || activeSection === 'amendments' ? 'is-active' : ''}`}
            onClick={() => openModuleSection('vachan')}
          >
            Vachan &amp; Amendments
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSection === 'feasibility'}
            className={`workspace-tab ${activeSection === 'feasibility' ? 'is-active' : ''}`}
            onClick={() => openModuleSection('feasibility')}
          >
            Feasibility &amp; Ops
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSection === 'tithi' || activeSection === 'exposure'}
            className={`workspace-tab ${activeSection === 'tithi' || activeSection === 'exposure' ? 'is-active' : ''}`}
            onClick={() => openModuleSection('tithi')}
          >
            Tithi &amp; Exposure
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSection === 'impact'}
            className={`workspace-tab ${activeSection === 'impact' ? 'is-active' : ''}`}
            onClick={() => openModuleSection('impact')}
          >
            Impact Graph
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSection === 'all'}
            className={`workspace-tab ${activeSection === 'all' ? 'is-active' : ''}`}
            onClick={() => openModuleSection('all')}
          >
            All Modules
          </button>
        </div>

        {navNotice && !selectedShipmentId && (
          <div className="notice" role="status">
            <strong>Pick a shipment</strong>
            <span>{navNotice}</span>
          </div>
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
          <div className="notice" role="alert">
            <strong>Shipment was not created</strong>
            <span>{createShipment.error.message}</span>
          </div>
        )}
        {selectedShipmentId && workspace.isLoading && (
          <p className="muted" role="status">Loading shipment workspace…</p>
        )}
        {selectedShipmentId && workspace.isError && (
          <div className="notice" role="alert">
            <strong>Workspace unavailable</strong>
            <span>{workspace.error.message}</span>
          </div>
        )}

        {/* Six-Module KPI Strip */}
        {showOverviewCore && (
        <section className="module-grid" aria-label="Connected modules">
          {modules.map((module, index) => (
            <article
              className="module-card"
              id={`summary-${module.id}`}
              key={module.id}
              role="button"
              tabIndex={0}
              title={selectedShipmentId ? `Open ${module.label} panel` : 'Create or open a shipment first'}
              onClick={() => openModuleSection(module.id, module.id)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  openModuleSection(module.id, module.id)
                }
              }}
            >
              <span className="module-index tabular-nums">{String(index + 1).padStart(2, '0')}</span>
              <div>
                <p className="eyebrow">{module.subtitle}</p>
                <h3><span>{module.label}</span></h3>
                <p className="tabular-nums">
                  {!workspace.data
                    ? 'Waiting for a selected shipment and backend workspace payload.'
                    : module.id === 'vachan'
                      ? `${workspace.data.obligations.length} obligation(s)`
                      : module.id === 'amendments'
                        ? `${workspace.data.amendments.length} amendment(s)`
                        : module.id === 'feasibility'
                          ? `${typeof workspace.data.feasibility === 'object' && workspace.data.feasibility && 'status' in workspace.data.feasibility
                              ? String(workspace.data.feasibility.status).replaceAll('_', ' ')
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
        )}

        {/* Overview Core: Obligations + Documents */}
        {selectedShipmentId && showOverviewCore && (
          <div className="overview-columns">
            <section className="vachan-panel" id="vachan">
              <div className="section-heading">
                <div>
                  <p className="eyebrow">Vachan — Buyer obligations</p>
                  <h2>Buyer requirements awaiting evidence review</h2>
                </div>
                <div className="filter-pills" role="group" aria-label="Filter obligations">
                  {(['all', 'proposed', 'confirmed'] as const).map((filterKey) => (
                    <button
                      key={filterKey}
                      type="button"
                      className={`filter-pill ${obligationFilter === filterKey ? 'is-active' : ''}`}
                      onClick={() => setObligationFilter(filterKey)}
                    >
                      {filterKey}
                    </button>
                  ))}
                </div>
              </div>
              {obligations.isLoading && <span className="muted">Loading obligations…</span>}
              {obligations.isError && (
                <div className="notice" role="alert">
                  <strong>Obligations unavailable</strong>
                  <span>{obligations.error.message}</span>
                </div>
              )}
              {decideObligation.isError && <p className="inline-error" role="alert">{decideObligation.error.message}</p>}
              {reviewFulfilment.isError && <p className="inline-error" role="alert">{reviewFulfilment.error.message}</p>}
              {filteredObligations.length ? (
                <div className="obligation-list">
                  {filteredObligations.map((obligation) => (
                    <article className={`obligation severity-${obligation.severity}`} key={obligation.id}>
                      <div className="obligation-body">
                        <div className="obligation-meta-top">
                          <span className="eyebrow">{obligation.obligation_type}</span>
                          <span className={`status-chip status-chip-${obligation.confirmation_status}`}>
                            {obligation.confirmation_status}
                          </span>
                          <span className={`status-chip status-chip-${obligation.fulfilment_status}`}>
                            {obligation.fulfilment_status}
                          </span>
                        </div>
                        <h3>{obligation.requirement}</h3>
                        {obligation.source?.quoted_text && (
                          <blockquote>“{obligation.source.quoted_text}”</blockquote>
                        )}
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
                <p className="muted">No obligations match this filter for the selected shipment.</p>
              ) : null}
            </section>

            <section className="detail-panel" id="documents">
              <div className="section-heading">
                <div>
                  <p className="eyebrow">Evidence and documents</p>
                  <h2>Shipment documents</h2>
                </div>
                {workspace.data?.documents.length ? (
                  <span className="count-badge tabular-nums">{workspace.data.documents.length} document(s)</span>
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
                  {uploadDocument.isPending ? 'Uploading document…' : 'Upload document'}
                </button>
              </form>
              <p className="muted helper-line">
                Supported extraction formats: TXT, CSV, EML, PDF, DOCX, XLSX (legacy .xls is stored without extraction).
              </p>
              {workspace.data?.documents.length ? (
                <div className="document-list">
                  {workspace.data.documents.map((document) => (
                    <article className="document-row" key={document.id}>
                      <div className="document-row-title">
                        <strong>{document.filename}</strong>
                        <small>{document.document_type.replaceAll('_', ' ')}</small>
                      </div>
                      <span className="status-chip status-chip-neutral">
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
                          ? 'Extracting…'
                          : 'Extract facts'}
                      </button>
                    </article>
                  ))}
                </div>
              ) : (
                <p className="muted">No documents have been uploaded.</p>
              )}
              {uploadDocument.isError && <p className="inline-error" role="alert">{uploadDocument.error.message}</p>}
              {extractDocument.isError && extractDocument.variables?.shipmentId === selectedShipmentId && (
                <p className="inline-error" role="alert">{extractDocument.error.message}</p>
              )}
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
                    <ul className="fact-list">
                      {extractDocument.data.facts.map((fact) => {
                        const location = formatSourceLocation(fact.source)
                        return (
                          <li key={fact.id}>
                            <div className="fact-head">
                              <strong>{fact.field_name}</strong>: {JSON.stringify(fact.proposed_value ?? fact.normalized_value ?? null)}
                              {fact.normalized_value !== undefined && fact.normalized_value !== null && fact.normalized_value !== fact.proposed_value
                                ? ` (normalized: ${JSON.stringify(fact.normalized_value)})`
                                : ''}
                            </div>
                            <div className="fact-meta">
                              {fact.verification_status}
                              {fact.confidence !== undefined ? ` · ${Math.round(fact.confidence * 100)}%` : ''}
                              {location ? ` · ${location}` : ''}
                            </div>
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
                  <ul className="fact-list">
                    {workspace.data.extracted_facts.map((fact) => {
                      const location = formatSourceLocation(fact.source)
                      return (
                        <li key={fact.id}>
                          <div className="fact-head">
                            <strong>{fact.field_name}</strong>: {JSON.stringify(fact.proposed_value ?? fact.normalized_value ?? null)}
                          </div>
                          <div className="fact-meta">
                            {fact.verification_status}
                            {location ? ` · ${location}` : ''}
                          </div>
                          {fact.source?.quoted_text ? <blockquote>{fact.source.quoted_text}</blockquote> : null}
                        </li>
                      )
                    })}
                  </ul>
                </div>
              ) : null}
            </section>
          </div>
        )}

        {/* Dedicated Module Views */}
        {selectedShipmentId && workspace.data && (
          <section className="module-workspace-stage" aria-label="Shipment module workflows">
            {showVachanModule && (
              <div className="module-stack">
                <AmendmentPanel
                  amendments={workspace.data.amendments}
                  onResolve={(amendmentId, decision, note) =>
                    resolveAmendment.mutate({ amendmentId, decision, note })
                  }
                  pending={resolveAmendment.isPending}
                  error={resolveAmendment.error}
                />
                <Suspense fallback={<p className="muted" role="status">Loading Vachan amendments…</p>}>
                  <VachanAmendmentsPanel
                    key={selectedShipmentId}
                    shipmentId={selectedShipmentId}
                    api={vachanApi}
                    initialDocuments={workspace.data.documents}
                    onWorkspaceRefresh={() => {
                      void queryClient.invalidateQueries({ queryKey: ['workspace', selectedShipmentId] })
                      void queryClient.invalidateQueries({ queryKey: ['obligations', selectedShipmentId] })
                    }}
                  />
                </Suspense>
              </div>
            )}

            {showFeasibilityModule && (
              <div className="module-stack">
                <FeasibilityPanel
                  result={workspace.data.feasibility}
                  onSave={(plan) => saveFeasibility.mutate(plan)}
                  pending={saveFeasibility.isPending}
                  error={saveFeasibility.error}
                />
                <Suspense fallback={<p className="muted" role="status">Loading operational intelligence…</p>}>
                  <OperationsPanel key={selectedShipmentId} shipmentId={selectedShipmentId} />
                </Suspense>
              </div>
            )}

            {showTithiExposureModule && (
              <RegulatoryFinancePanel
                key={selectedShipmentId}
                shipmentId={selectedShipmentId}
                exposures={workspace.data.exposures}
                obligations={workspace.data.obligations}
                shipmentCurrency={workspace.data.shipment.currency}
                mode={activeSection === 'tithi' || activeSection === 'exposure' ? activeSection : 'all'}
              />
            )}

            {showImpactModule && (
              <Suspense fallback={<p className="muted" role="status">Loading interactive shipment graph…</p>}>
                <ImpactGraphPanel graph={workspace.data.impact_graph} />
              </Suspense>
            )}
          </section>
        )}

        <section className="final-panel" id="final">
          <div className="final-panel-head">
            <div>
              <p className="eyebrow">Final readiness</p>
              <h2>{evaluation ? evaluation.verdict.replaceAll('_', ' ') : 'Awaiting evaluation'}</h2>
            </div>
            {evaluation && (
              <span className={`verdict-badge verdict-${verdictTone(evaluation.verdict)}`}>
                {evaluation.verdict.replaceAll('_', ' ').toUpperCase()}
              </span>
            )}
          </div>
          {evaluation ? (
            <>
              <p className="tabular-nums">
                {evaluation.blockers.length} blocker(s) · {evaluation.warnings.length} warning(s) · {evaluation.unverifiable_items.length} unverifiable item(s)
              </p>
              <EvaluationDetails evaluation={evaluation} />
            </>
          ) : (
            <p className="muted">Create or open a shipment to run the canonical evaluation.</p>
          )}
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
    if (typeof window !== 'undefined' && !navigator.userAgent.includes('jsdom')) {
      window.scrollTo({ top: 0 })
    }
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
