import { useState } from 'react'
import heroDesktop from './assets/maritime-hero.webp'
import heroMobile from './assets/maritime-hero-mobile.webp'
import portDesktop from './assets/maritime-port.webp'
import portMobile from './assets/maritime-port-mobile.webp'
import {
  ArrowRightIcon,
  ArrowUpRightIcon,
  BrandMark,
  CalendarClockIcon,
  CheckCircleIcon,
  FileCheckIcon,
  GitBranchIcon,
  NetworkIcon,
  ScaleIcon,
  ShieldAlertIcon,
  ShipIcon,
} from './components/Icons'
import { SiteHeader } from './components/SiteHeader'
import { DemoCaseCards } from './components/DemoCaseSelector'
import type { DemoCaseId } from './demo/demo-types'
import './LandingPage.css'

type LandingPageProps = {
  onOpenWorkspace: () => void
  onOpenDemo?: (caseId?: DemoCaseId) => void
}

type CapabilityItem = {
  id: string
  number: string
  name: string
  subtitle: string
  summary: string
  howItWorks: string[]
  previewLabel: string
  previewBadge: string
  previewBadgeTone: 'amber' | 'teal' | 'red' | 'slate'
  previewRows: Array<{ label: string; value: string; meta: string }>
}

const CAPABILITIES: CapabilityItem[] = [
  {
    id: 'vachan',
    number: '01',
    name: 'Vachan',
    subtitle: 'Buyer Obligation Compiler',
    summary:
      'Turns purchase orders, buyer emails, and packing specifications into dated, testable obligations linked to exact source quotations.',
    howItWorks: [
      'AI proposes candidate facts and clauses from uploaded PDF, DOCX, XLSX, CSV, EML, or TXT files.',
      'Deterministic quote resolution verifies exact substrings and character offsets against extracted source text.',
      'Proposals remain PROPOSED and UNVERIFIABLE until a reviewer confirms them and links fulfilment evidence.',
    ],
    previewLabel: 'Vachan Clause Ledger · Illustrative',
    previewBadge: 'NEEDS REVIEW',
    previewBadgeTone: 'amber',
    previewRows: [
      {
        label: 'Documentary requirement',
        value: 'Provide Certificate of Origin and export-grade seaworthy cartons',
        meta: 'PO p.1 · chars 142–214 · PROPOSED',
      },
      {
        label: 'Shipment restriction',
        value: 'Partial shipment not permitted without written buyer addendum',
        meta: 'Buyer Email · CONFIRMED · Evidence pending',
      },
    ],
  },
  {
    id: 'amendments',
    number: '02',
    name: 'Amendment Intelligence',
    subtitle: 'Version Chronology & Precedence',
    summary:
      'Preserves every PO, email revision, and attachment in chronological order so conflicting instructions never silently overwrite contract terms.',
    howItWorks: [
      'Records sender, message ID, email timestamp, and predecessor document links.',
      'Detects candidate field changes and proposes supersession only when a single confirmed obligation matches.',
      'Ambiguous authority or overlapping revisions stay in NEEDS REVIEW for human decision.',
    ],
    previewLabel: 'Revision Chain · Illustrative',
    previewBadge: 'AMBIGUOUS',
    previewBadgeTone: 'amber',
    previewRows: [
      {
        label: 'Quantity change detected',
        value: '5,000 pcs (PO v1) → 5,200 pcs (Email addendum)',
        meta: 'Email header timestamp · Supersession awaits review',
      },
      {
        label: 'Downstream trigger',
        value: 'Confirming supersession re-evaluates packing, exposure, and graph nodes',
        meta: 'Targeted re-evaluation on confirm',
      },
    ],
  },
  {
    id: 'feasibility',
    number: '03',
    name: 'Promise-to-Physical Feasibility',
    subtitle: 'Backward Scheduling & Critical Path',
    summary:
      'Maps supplier procurement, production, inspection, packing, and port cut-offs against explicit shipment deadlines.',
    howItWorks: [
      'Validates task dependency graphs and rejects cycles or missing prerequisite tasks.',
      'Computes earliest start, latest start, critical path, and slack days backward from user deadlines.',
      'Labels every duration VERIFIED, TYPICAL, USER_INPUT, or UNVERIFIABLE without inventing carrier schedules.',
    ],
    previewLabel: 'Critical Path & Slack · Illustrative',
    previewBadge: 'AT RISK',
    previewBadgeTone: 'red',
    previewRows: [
      {
        label: 'Critical path',
        value: 'Fabric procurement → Dyeing & stitching → Inspection → Port gate-in',
        meta: '0 days slack · TYPICAL planning assumption',
      },
      {
        label: 'Supplier delay event',
        value: '+2 day procurement slip shifts port gate-in past cut-off',
        meta: 'Requires human confirmation in Live Events Inbox',
      },
    ],
  },
  {
    id: 'tithi',
    number: '04',
    name: 'Tithi',
    subtitle: 'Effective-Dated Statutory Replay',
    summary:
      'Evaluates regulatory rules against an explicit event date and replays shipments when notifications or effective dates change.',
    howItWorks: [
      'Stores notification reference, primary source URL, HS/destination scope, and verification date.',
      'Restricts regulatory sources to verified official hosts and blocks unapproved or stale drafts from activating.',
      'Replays two explicit event dates side-by-side to explain which rules became active or expired.',
    ],
    previewLabel: 'Dated Rule Replay · Illustrative',
    previewBadge: 'REPLAY READY',
    previewBadgeTone: 'teal',
    previewRows: [
      {
        label: 'Event date comparison',
        value: 'Compare filing date vs shipment date under versioned DGFT / CBIC notices',
        meta: 'Source-cited · Unverified rules stay flagged',
      },
      {
        label: 'Precedence discipline',
        value: 'Approved successor suppresses prior rule only from successor effective_from',
        meta: 'Historical audit preserved',
      },
    ],
  },
  {
    id: 'exposure',
    number: '05',
    name: 'Money-at-Risk',
    subtitle: 'Decimal-Safe Financial Exposure Ledger',
    summary:
      'Separates confirmed contractual penalties from unpriced risks and verified export incentives, showing every currency and formula.',
    howItWorks: [
      'Uses Python Decimal arithmetic with explicit calculation base, grace period, and cap terms.',
      'Marks incomplete or unverified penalty clauses as UNPRICED_RISK instead of fabricating numbers.',
      'Checks incentive eligibility only against human-verified schedules without assuming scheme stacking.',
    ],
    previewLabel: 'Exposure Ledger · Illustrative',
    previewBadge: 'DECIMAL SAFE',
    previewBadgeTone: 'slate',
    previewRows: [
      {
        label: 'Confirmed exposure',
        value: 'Priced only when currency, rate, base, and delay terms are confirmed',
        meta: 'Formula & source clause attached',
      },
      {
        label: 'Unpriced risk',
        value: 'Ambiguous penalty or missing contract base stays UNPRICED_RISK',
        meta: 'Never extrapolated into synthetic totals',
      },
    ],
  },
  {
    id: 'impact',
    number: '06',
    name: 'Shipment Impact Graph',
    subtitle: 'Real Dependency Traversal',
    summary:
      'Connects documents, buyer obligations, amendments, milestones, statutory rules, and financial consequences in one bounded graph.',
    howItWorks: [
      'Constructs nodes and edges directly from canonical shipment records.',
      'Validates acyclic graph integrity and bounds impact traversal deterministically.',
      'Highlights downstream obligations, milestones, and exposure impacted when an amendment or delay is confirmed.',
    ],
    previewLabel: 'Dependency Graph · Illustrative',
    previewBadge: 'CONNECTED',
    previewBadgeTone: 'teal',
    previewRows: [
      {
        label: 'Upstream trigger',
        value: 'Buyer email revision or supplier delay event confirmed',
        meta: 'Traverses linked obligations & milestones',
      },
      {
        label: 'Downstream nodes',
        value: 'Packing cut-off → Documentary LC deadline → Financial exposure → Readiness',
        meta: 'Powered by canonical backend graph',
      },
    ],
  },
]

const WORKFLOW_STEPS = [
  {
    step: '01',
    title: 'Buyer Orders + Supplier Documents',
    detail: 'Purchase orders, email revisions, invoices, packing lists, and certificates enter one immutable document vault.',
  },
  {
    step: '02',
    title: 'ExportSarthi Evidence Intelligence',
    detail: 'Parsers and optional AI adapters propose candidate facts and obligations, anchored to page, cell, or character spans.',
  },
  {
    step: '03',
    title: 'Deterministic Reconciliation & Readiness',
    detail: 'Reviewers resolve ambiguity; the Python engine computes blockers, slack, dated rules, and decimal exposure.',
  },
  {
    step: '04',
    title: 'Verified Shipment Information',
    detail: 'One canonical shipment verdict answers whether the consignment is ready to file and ranks what is missing.',
  },
  {
    step: '05',
    title: 'Existing Export Management Workflow',
    detail: 'Your team carries verified, discrepancy-free shipment data into XportPRO filing and customs execution.',
  },
]

function capabilityIcon(id: string) {
  switch (id) {
    case 'vachan':
      return <FileCheckIcon size={18} />
    case 'amendments':
      return <GitBranchIcon size={18} />
    case 'feasibility':
      return <CalendarClockIcon size={18} />
    case 'tithi':
      return <ScaleIcon size={18} />
    case 'exposure':
      return <ShieldAlertIcon size={18} />
    default:
      return <NetworkIcon size={18} />
  }
}

function LandingPage({ onOpenWorkspace, onOpenDemo }: LandingPageProps) {
  const [activeCapId, setActiveCapId] = useState<string>('vachan')
  const activeCap = CAPABILITIES.find((item) => item.id === activeCapId) ?? CAPABILITIES[0]
  const launchDemo = (caseId: DemoCaseId = 'ES-DEMO-001') => {
    if (onOpenDemo) onOpenDemo(caseId)
    else onOpenWorkspace()
  }

  return (
    <div className="es-landing" id="top">
      <a className="es-skip-link" href="#main-content">
        Skip to content
      </a>

      {/* Section 1: Navigation */}
      <SiteHeader onOpenWorkspace={onOpenWorkspace} onOpenDemo={() => launchDemo('ES-DEMO-001')} />

      <main id="main-content">
        {/* Section 2: Signature Cinematic Maritime Hero */}
        <section className="es-hero" aria-labelledby="hero-heading">
          <picture className="es-hero-media" aria-hidden="true">
            <source media="(max-width: 767px)" srcSet={heroMobile} type="image/webp" />
            <img
              src={heroDesktop}
              alt=""
              width={1344}
              height={756}
              decoding="async"
              fetchPriority="high"
            />
          </picture>
          <div className="es-hero-scrim" aria-hidden="true" />

          <div className="es-container es-hero-grid">
            <div className="es-hero-copy">
              <p className="es-eyebrow">EXPORT FULFILMENT INTELLIGENCE</p>
              <h1 id="hero-heading">
                Every Shipment Has a Journey. Make Sure Every Detail Is Ready.
              </h1>
              <p className="es-hero-sub">
                Connect buyer orders, invoices, supplier evidence and shipment requirements.
                Resolve discrepancies and identify fulfilment risks before your cargo reaches
                the port.
              </p>

              <p className="es-hero-question">
                <strong>Core pre-flight check:</strong> Is this shipment ready to file, and if not, what is missing?
              </p>

              <div className="es-hero-actions">
                <button
                  type="button"
                  className="es-btn es-btn-amber es-btn-lg"
                  onClick={onOpenWorkspace}
                >
                  Launch Pre-Flight
                  <ArrowRightIcon size={16} />
                </button>
                <a href="#platform" className="es-btn es-btn-outline-light es-btn-lg">
                  Explore the Platform
                </a>
              </div>

              <ul className="es-hero-trust" aria-label="Platform foundations">
                <li>
                  <CheckCircleIcon size={15} />
                  <span>Evidence-backed verification</span>
                </li>
                <li>
                  <CheckCircleIcon size={15} />
                  <span>Deterministic readiness checks</span>
                </li>
                <li>
                  <CheckCircleIcon size={15} />
                  <span>Connected shipment intelligence</span>
                </li>
              </ul>
            </div>

            <aside
              className="es-hero-readout"
              aria-label="Illustrative shipment pre-flight summary"
            >
              <div className="es-readout-top">
                <span className="es-readout-kicker">SHIPMENT PREFLIGHT</span>
                <span className="es-pill es-pill-warning">NEEDS REVIEW</span>
              </div>
              <p className="es-readout-route">AL NOOR DEMO SCENARIO · UAE</p>
              <dl className="es-readout-metrics">
                <div>
                  <dt>Obligation gate</dt>
                  <dd className="tabular-nums">Source-linked review</dd>
                </div>
                <div>
                  <dt>Missing evidence</dt>
                  <dd className="tabular-nums">Flagged unverifiable</dd>
                </div>
                <div>
                  <dt>Decision engine</dt>
                  <dd className="tabular-nums">Deterministic Python</dd>
                </div>
              </dl>
              <p className="es-readout-footnote">
                Illustrative demo structure · Live verdicts load in the workspace
              </p>
            </aside>
          </div>
        </section>

        {/* Section 3: Workflow Introduction */}
        <section className="es-section es-workflow" id="platform" aria-labelledby="workflow-heading">
          <div className="es-container">
            <div className="es-section-head es-section-head-split">
              <div>
                <p className="es-kicker">PRE-FLIGHT ARCHITECTURE</p>
                <h2 id="workflow-heading">Your Export Journey. Verified Before Filing.</h2>
              </div>
              <p className="es-section-intro">
                XportPRO manages export documentation and filing execution. ExportSarthi sits
                directly ahead of filing as the evidence-backed pre-flight layer—catching
                contradictions between buyer terms, supplier timelines, and dated rules before
                cargo moves.
              </p>
            </div>

            <ol className="es-pipeline" aria-label="ExportSarthi verification pipeline">
              {WORKFLOW_STEPS.map((item, idx) => (
                <li key={item.step} className="es-pipeline-step">
                  <div className="es-pipeline-head">
                    <span className="es-step-badge tabular-nums">{item.step}</span>
                    {idx < WORKFLOW_STEPS.length - 1 && (
                      <span className="es-pipeline-connector" aria-hidden="true">
                        <ArrowRightIcon size={14} />
                      </span>
                    )}
                  </div>
                  <h3>{item.title}</h3>
                  <p>{item.detail}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Section 4: Why ExportSarthi (Asymmetric Editorial Showcase) */}
        <section
          className="es-section es-section-tint"
          id="solutions"
          aria-labelledby="why-heading"
        >
          <div className="es-container">
            <div className="es-section-head">
              <p className="es-kicker">WHY EXPORTSARTHI</p>
              <h2 id="why-heading">Built for operations teams who cannot afford a silent mismatch.</h2>
              <p className="es-section-intro">
                Spreadsheets and static checklists hide what changed between email revisions and
                factory schedules. ExportSarthi keeps every check anchored to primary records.
              </p>
            </div>

            <div className="es-why-bento">
              {/* 1. Document Intelligence (Wide 7-col) */}
              <article className="es-why-card es-why-wide">
                <div className="es-why-copy">
                  <span className="es-why-index">01 · DOCUMENT INTELLIGENCE</span>
                  <h3>Every extracted fact carries its exact document coordinate.</h3>
                  <p>
                    Upload purchase orders, buyer emails, DOCX specs, or XLSX packing sheets.
                    Proposed extractions keep page numbers, spreadsheet cells, and verified
                    character offsets—never ungrounded summaries.
                  </p>
                </div>
                <div className="es-mini-surface" aria-label="Illustrative document citation preview">
                  <div className="es-mini-bar">
                    <span>PO_ALNOOR_REV2.PDF</span>
                    <span className="es-pill es-pill-warning">PROPOSED</span>
                  </div>
                  <blockquote className="es-mini-quote">
                    “Delivery Incoterm: FOB Nhava Sheva. Export-grade 5-ply cartons required.”
                  </blockquote>
                  <div className="es-mini-meta">
                    <span>Page 1 · chars 10–78</span>
                    <span>Human confirmation required</span>
                  </div>
                </div>
              </article>

              {/* 2. Three-Way Reconciliation (5-col) */}
              <article className="es-why-card es-why-narrow">
                <div className="es-why-copy">
                  <span className="es-why-index">02 · THREE-WAY RECONCILIATION</span>
                  <h3>Compare PO, invoice, and packing evidence before bank presentation.</h3>
                  <p>
                    Surface quantity, Incoterm, and documentary discrepancies across buyer orders
                    and supplier paperwork while cargo can still be corrected.
                  </p>
                </div>
                <div className="es-mini-table" aria-label="Illustrative reconciliation preview">
                  <div className="es-mini-row es-mini-row-head">
                    <span>Field</span>
                    <span>PO</span>
                    <span>Status</span>
                  </div>
                  <div className="es-mini-row">
                    <span>Incoterm</span>
                    <span>FOB</span>
                    <span className="es-text-ready">Aligned</span>
                  </div>
                  <div className="es-mini-row">
                    <span>Quantity</span>
                    <span>5,200 pcs</span>
                    <span className="es-text-blocked">Review</span>
                  </div>
                </div>
              </article>

              {/* 3. Buyer Obligation Verification (5-col) */}
              <article className="es-why-card es-why-narrow">
                <div className="es-why-copy">
                  <span className="es-why-index">03 · BUYER OBLIGATION VERIFICATION</span>
                  <h3>Applies-if is never confused with satisfied-if.</h3>
                  <p>
                    Missing evidence never turns green. Confirmed obligations stay UNVERIFIABLE
                    until a reviewer links a supporting document and exact quotation.
                  </p>
                </div>
                <div className="es-mini-surface">
                  <div className="es-mini-bar">
                    <span>CERTIFICATE OF ORIGIN</span>
                    <span className="es-pill es-pill-unverifiable">UNVERIFIABLE</span>
                  </div>
                  <p className="es-mini-note">
                    Confirmed requirement · Awaiting linked certificate quotation and offset check.
                  </p>
                </div>
              </article>

              {/* 4. Physical Shipment Feasibility (Wide 7-col) */}
              <article className="es-why-card es-why-wide">
                <div className="es-why-copy">
                  <span className="es-why-index">04 · PHYSICAL SHIPMENT FEASIBILITY</span>
                  <h3>Connect buyer promises directly to factory and port cut-offs.</h3>
                  <p>
                    Model procurement, production, testing, packing, and transport dependencies.
                    See critical path, slack days, and which assumption is USER_INPUT versus
                    TYPICAL before promising a vessel date.
                  </p>
                </div>
                <div className="es-mini-schedule" aria-label="Illustrative schedule critical path">
                  <div className="es-sched-track">
                    <span className="es-sched-tag">Procurement</span>
                    <div className="es-sched-bar"><span style={{ width: '28%' }} /></div>
                    <small className="tabular-nums">Slack 0d</small>
                  </div>
                  <div className="es-sched-track">
                    <span className="es-sched-tag">Production</span>
                    <div className="es-sched-bar"><span style={{ width: '64%' }} /></div>
                    <small className="tabular-nums">Critical</small>
                  </div>
                  <div className="es-sched-track">
                    <span className="es-sched-tag">Port cut-off</span>
                    <div className="es-sched-bar is-alert"><span style={{ width: '92%' }} /></div>
                    <small className="tabular-nums es-text-blocked">At risk</small>
                  </div>
                </div>
              </article>
            </div>
          </div>
        </section>

        {/* Section 5: Six Intelligence Capabilities */}
        <section
          className="es-section es-capabilities"
          id="capabilities"
          aria-labelledby="capabilities-heading"
        >
          <div className="es-container">
            <div className="es-section-head es-section-head-split">
              <div>
                <p className="es-kicker">SIX CONNECTED MODULES</p>
                <h2 id="capabilities-heading">One canonical shipment. Six deterministic lenses.</h2>
              </div>
              <p className="es-section-intro">
                Every module reads and writes the same shipment record so an amendment, supplier
                delay, or statutory date shift updates readiness across the entire consignment.
              </p>
            </div>

            <div className="es-cap-explorer">
              <div className="es-cap-tabs" role="tablist" aria-label="ExportSarthi intelligence modules">
                {CAPABILITIES.map((cap) => {
                  const selected = cap.id === activeCap.id
                  return (
                    <button
                      key={cap.id}
                      id={`tab-${cap.id}`}
                      type="button"
                      role="tab"
                      aria-selected={selected}
                      aria-controls={`panel-${cap.id}`}
                      className={`es-cap-tab ${selected ? 'is-active' : ''}`}
                      onClick={() => setActiveCapId(cap.id)}
                    >
                      <span className="es-cap-tab-num tabular-nums">{cap.number}</span>
                      <span className="es-cap-tab-icon">{capabilityIcon(cap.id)}</span>
                      <span className="es-cap-tab-text">
                        <strong>{cap.name}</strong>
                        <small>{cap.subtitle}</small>
                      </span>
                    </button>
                  )
                })}
              </div>

              <div
                id={`panel-${activeCap.id}`}
                role="tabpanel"
                aria-labelledby={`tab-${activeCap.id}`}
                className="es-cap-stage"
              >
                <div className="es-cap-story">
                  <div className="es-cap-title-row">
                    <span className="es-cap-badge tabular-nums">Module {activeCap.number}</span>
                    <span className="es-cap-sub">{activeCap.subtitle}</span>
                  </div>
                  <h3>{activeCap.name}</h3>
                  <p className="es-cap-summary">{activeCap.summary}</p>
                  <ul className="es-cap-bullets">
                    {activeCap.howItWorks.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                  <div className="es-cap-cta">
                    <button
                      type="button"
                      className="es-btn es-btn-teal"
                      onClick={onOpenWorkspace}
                    >
                      Open {activeCap.name} in Workspace
                      <ArrowUpRightIcon size={15} />
                    </button>
                  </div>
                </div>

                <div className="es-cap-preview" aria-label={`${activeCap.name} illustrative preview`}>
                  <div className="es-cap-preview-head">
                    <span>{activeCap.previewLabel}</span>
                    <span className={`es-pill es-pill-${activeCap.previewBadgeTone}`}>
                      {activeCap.previewBadge}
                    </span>
                  </div>
                  <div className="es-cap-preview-body">
                    {activeCap.previewRows.map((row) => (
                      <div key={row.label} className="es-cap-preview-row">
                        <span className="es-cap-row-label">{row.label}</span>
                        <strong>{row.value}</strong>
                        <small>{row.meta}</small>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Section 6: Benefits & Engineering Principles */}
        <section className="es-section es-section-dark" aria-labelledby="benefits-heading">
          <div className="es-container">
            <div className="es-section-head es-section-head-split">
              <div>
                <p className="es-kicker es-kicker-amber">OPERATIONAL PRINCIPLES</p>
                <h2 id="benefits-heading">AI proposes. Evidence verifies. Deterministic code decides.</h2>
              </div>
              <p className="es-section-intro es-intro-light">
                Built so export managers and compliance reviewers stay in authority over every
                contractual obligation, statutory date, and rupee or dollar at risk.
              </p>
            </div>

            <div className="es-benefits-grid">
              <article className="es-benefit-item">
                <h3>Zero silent optimism</h3>
                <p>
                  Unknown documents, missing quotations, and unverified statutory rules remain
                  visibly flagged as UNVERIFIABLE rather than defaulting to ready.
                </p>
              </article>
              <article className="es-benefit-item">
                <h3>Immutable source trail</h3>
                <p>
                  Original uploaded files are preserved read-only. Human confirmations and
                  fulfilment reviews append audited decision records.
                </p>
              </article>
              <article className="es-benefit-item">
                <h3>Deterministic without an AI key</h3>
                <p>
                  Structured parsers, quote resolution, schedule DAG math, Tithi replay, and
                  Decimal exposure checks operate cleanly even when AI_PROVIDER=none.
                </p>
              </article>
              <article className="es-benefit-item">
                <h3>Honest financial separation</h3>
                <p>
                  Confirmed contractual penalties, unpriced risks, and verified incentive schedules
                  are reported in separate buckets with explicit formulas.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* Section 7: Actual Interactive Workspace Preview */}
        <section
          className="es-section es-workspace-showcase"
          id="workspace"
          aria-labelledby="workspace-heading"
        >
          <div className="es-container es-workspace-split">
            <div className="es-workspace-copy">
              <p className="es-kicker">OPERATIONAL WORKSPACE</p>
              <h2 id="workspace-heading">
                Calm, high-density control for the shipment in front of you.
              </h2>
              <p>
                Create a shipment or inspect seeded walkthrough scenarios—from simulated garment
                consignments to published LC court-case timelines and public tender schedules—all
                powered by the authoritative FastAPI backend.
              </p>
              <ul className="es-check-list">
                <li>
                  <CheckCircleIcon size={16} />
                  <span>One shipment selector across obligations, amendments, ops, Tithi, and graph</span>
                </li>
                <li>
                  <CheckCircleIcon size={16} />
                  <span>Independent API, PostgreSQL, and private Storage health indicators</span>
                </li>
                <li>
                  <CheckCircleIcon size={16} />
                  <span>Explicit loading, empty, unsupported-format, and offline states</span>
                </li>
              </ul>
              <div className="es-workspace-actions">
                <button
                  type="button"
                  className="es-btn es-btn-teal es-btn-lg"
                  onClick={onOpenWorkspace}
                >
                  Open Shipment Workspace
                  <ArrowRightIcon size={16} />
                </button>
                <button
                  type="button"
                  className="es-btn es-btn-outline-dark es-btn-lg"
                  onClick={() => launchDemo('ES-DEMO-001')}
                >
                  Explore Demo Cases
                </button>
              </div>
            </div>

            <div className="es-workspace-frame" aria-label="Illustrative workspace preview">
              <div className="es-frame-chrome">
                <div className="es-frame-dots" aria-hidden="true">
                  <span /><span /><span />
                </div>
                <span className="es-frame-title">EXPORTSARTHI · SHIPMENT WORKSPACE</span>
                <span className="es-pill es-pill-slate">ILLUSTRATIVE</span>
              </div>
              <div className="es-frame-body">
                <div className="es-frame-rail" aria-hidden="true">
                  <span className="es-rail-dot is-active" />
                  <span className="es-rail-dot" />
                  <span className="es-rail-dot" />
                  <span className="es-rail-dot" />
                  <span className="es-rail-dot" />
                </div>
                <div className="es-frame-canvas">
                  <div className="es-frame-spine">
                    <div>
                      <span className="es-frame-eyebrow">READINESS SPINE</span>
                      <strong>Is this shipment ready to file?</strong>
                    </div>
                    <span className="es-pill es-pill-warning">NEEDS REVIEW</span>
                  </div>
                  <div className="es-frame-kpis">
                    <div>
                      <small>VACHAN</small>
                      <span>Source-quoted clauses</span>
                    </div>
                    <div>
                      <small>FEASIBILITY</small>
                      <span>Critical path &amp; slack</span>
                    </div>
                    <div>
                      <small>EXPOSURE</small>
                      <span>Decimal-safe ledger</span>
                    </div>
                  </div>
                  <div className="es-frame-rows">
                    <div className="es-frame-row">
                      <span className="es-dot es-dot-amber" />
                      <span>Purchase order extracted · human confirmation pending</span>
                      <small>Vachan</small>
                    </div>
                    <div className="es-frame-row">
                      <span className="es-dot es-dot-teal" />
                      <span>Backend evaluation refreshes automatically on decision</span>
                      <small>Engine</small>
                    </div>
                  </div>
                </div>
              </div>
              <p className="es-frame-caption">
                Illustrative interface only · not live shipment data
              </p>
            </div>
          </div>

          <div className="es-container es-scenarios-block">
            <div className="es-scenarios-head">
              <div>
                <p className="es-kicker">SYNTHETIC DEMO SCENARIOS · ISOLATED FROM LIVE SUPABASE</p>
                <h3>Explore Realistic Export Scenarios</h3>
              </div>
              <p className="es-section-intro">
                Inspect three interconnected Indian MSME export case studies across apparel,
                engineering components, and spices—complete with synthetic documents, obligations,
                amendments, feasibility timelines, Tithi replay, exposure, and impact graphs.
              </p>
            </div>
            <DemoCaseCards onSelectCase={(caseId) => launchDemo(caseId)} />
          </div>
        </section>

        {/* Section 8: Credibility & Architecture Verification */}
        <section
          className="es-section es-section-tint"
          id="resources"
          aria-labelledby="credibility-heading"
        >
          <div className="es-container">
            <div className="es-section-head">
              <p className="es-kicker">VERIFIED SYSTEM ARCHITECTURE</p>
              <h2 id="credibility-heading">Engineered for auditability, not marketing claims.</h2>
            </div>

            <div className="es-metrics-row">
              <div className="es-metric-card">
                <strong className="tabular-nums">6 Modules</strong>
                <span>Canonical workspace</span>
                <p>Vachan, Amendments, Feasibility, Tithi, Money-at-Risk, and Impact Graph share one shipment evaluation.</p>
              </div>
              <div className="es-metric-card">
                <strong className="tabular-nums">OpenAPI 3.1</strong>
                <span>Authoritative FastAPI contract</span>
                <p>Frontend renders backend decisions without duplicating legal rules or penalty math in the browser.</p>
              </div>
              <div className="es-metric-card">
                <strong className="tabular-nums">Decimal-Safe</strong>
                <span>Reproducible exposure math</span>
                <p>Every financial line retains currency, base, formula, and source reference—or abstains as UNPRICED_RISK.</p>
              </div>
              <div className="es-metric-card">
                <strong className="tabular-nums">Private Vault</strong>
                <span>Immutable document storage</span>
                <p>Originals live in private server-managed storage with append-only review audit events.</p>
              </div>
            </div>
          </div>
        </section>

        {/* Section 9: Final Port CTA */}
        <section className="es-closing-cta" aria-labelledby="closing-heading">
          <picture className="es-closing-media" aria-hidden="true">
            <source media="(max-width: 767px)" srcSet={portMobile} type="image/webp" />
            <img
              src={portDesktop}
              alt=""
              width={1344}
              height={756}
              loading="lazy"
              decoding="async"
            />
          </picture>
          <div className="es-closing-scrim" aria-hidden="true" />
          <div className="es-container es-closing-inner">
            <p className="es-eyebrow">PRE-FLIGHT VERIFICATION</p>
            <h2 id="closing-heading">
              Know What&apos;s Missing Before It Becomes a Shipment Problem.
            </h2>
            <p>
              Review buyer obligations, document revisions, schedule slack, dated rules, and
              financial exposure from one calm workspace.
            </p>
            <div className="es-closing-actions">
              <button
                type="button"
                className="es-btn es-btn-amber es-btn-lg"
                onClick={onOpenWorkspace}
              >
                Launch Pre-Flight Workspace
                <ArrowRightIcon size={16} />
              </button>
            </div>
          </div>
        </section>
      </main>

      {/* Section 10: Deep Marine Footer */}
      <footer className="es-footer">
        <div className="es-container es-footer-grid">
          <div className="es-footer-brand">
            <a className="es-brand" href="#top" aria-label="ExportSarthi back to top">
              <BrandMark size={32} />
              <span className="es-brand-text">
                <strong>ExportSarthi</strong>
                <small>Export Fulfilment Intelligence</small>
              </span>
            </a>
            <p className="es-footer-desc">
              Evidence-backed pre-flight decision layer for international trade operations, built
              around XportPRO Problem Statement 2.
            </p>
          </div>

          <div className="es-footer-col">
            <h3>Platform</h3>
            <ul>
              <li><a href="#platform">Verification Pipeline</a></li>
              <li><a href="#solutions">Why ExportSarthi</a></li>
              <li><a href="#capabilities">Six Intelligence Modules</a></li>
              <li><a href="#workspace">Operational Workspace</a></li>
            </ul>
          </div>

          <div className="es-footer-col">
            <h3>Team Void</h3>
            <ul>
              <li>Aman Rane</li>
              <li>Harsh Gosavi</li>
              <li>Omkar Musale</li>
            </ul>
          </div>

          <div className="es-footer-col">
            <h3>Decision Support Notice</h3>
            <p className="es-footer-disclaimer">
              ExportSarthi is a decision-support pre-flight workspace. All final verdicts, dated
              rule evaluations, and financial calculations are produced deterministically by the
              connected backend. Missing or unverified evidence is never treated as green.
            </p>
          </div>
        </div>

        <div className="es-container es-footer-bottom">
          <span>
            <ShipIcon size={14} /> ExportSarthi · Team Void · Working-branch baseline
          </span>
          <a href="#top">Back to top ↑</a>
        </div>
      </footer>
    </div>
  )
}

export default LandingPage
