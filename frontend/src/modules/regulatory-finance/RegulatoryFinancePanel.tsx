import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api/client'
import type {
  Exposure,
  IncentiveCalculationRequest,
  IncentiveSchedule,
  NotificationImportRequest,
  Obligation,
  PenaltyExposureRequest,
  PenaltyTerms,
  RuleReplay,
  StatutoryRule,
} from '../../api/client'

type Props = {
  shipmentId: string
  obligations: Obligation[]
  exposures: Exposure[]
  shipmentCurrency?: string
  shipmentHsCode?: string | null
  mode?: 'all' | 'tithi' | 'exposure'
}

const initialNotification: NotificationImportRequest = {
  id: '',
  rule_family_id: '',
  rule_name: '',
  jurisdiction: 'India',
  hs_code_scope: [],
  destination_scope: [],
  publication_date: '',
  source_url: '',
  notification_reference: '',
  verified_on: '',
  requirement: '',
  conditions: [],
  evidence_required: [],
  source_excerpt: '',
}

const schemeNames: IncentiveSchedule['scheme'][] = [
  'RoDTEP',
  'Duty Drawback',
  'RoSCTL',
  'Advance Authorisation',
  'FTA',
]

function splitList(value: string) {
  return value.split(',').map((item) => item.trim()).filter(Boolean)
}

function hasPenaltyLanguage(obligation: Obligation) {
  return /\b(?:penalt(?:y|ies)|liquidated damages|late fee|late charge|deduction)\b/i.test(
    `${obligation.requirement} ${obligation.source?.quoted_text ?? ''}`,
  )
}

function ReplayDetails({ replay }: { replay: RuleReplay }) {
  return (
    <div className="replay-result" aria-live="polite">
      <p>Comparison: <strong>{replay.from_date}</strong> → <strong>{replay.to_date}</strong></p>
      {replay.changes.length ? replay.changes.map((change) => (
        <article className="amendment-card" key={change.rule_id}>
          <strong>{change.change.replaceAll('_', ' ')}</strong>
          <p>{change.rule_id} · {change.status_before} → {change.status_after}</p>
          <p>{change.explanation?.notification_reference ?? 'Notification reference unavailable'}</p>
          {change.explanation?.source_url && (
            <a href={change.explanation.source_url} target="_blank" rel="noreferrer">
              Open primary source
            </a>
          )}
          {change.explanation?.conditions?.length ? (
            <ul>{change.explanation.conditions.map((condition) => <li key={condition}>{condition}</li>)}</ul>
          ) : null}
          {change.explanation?.changed_conditions?.map((condition, index) => (
            <p key={`${change.rule_id}-condition-${index}`}>
              Changed {String(condition.field)}: {JSON.stringify(condition.before)} → {JSON.stringify(condition.after)}
            </p>
          ))}
        </article>
      )) : <p className="muted">
        {replay.catalogue_status === 'unavailable'
          ? replay.catalogue_message
          : 'The backend reported no rule applicability changes.'}
      </p>}
      {replay.evaluation_before && <p>Evaluation before: {replay.evaluation_before.verdict.replaceAll('_', ' ')}</p>}
      {replay.evaluation_after && <p>Evaluation after: {replay.evaluation_after.verdict.replaceAll('_', ' ')}</p>}
    </div>
  )
}

export default function RegulatoryFinancePanel({
  shipmentId,
  obligations,
  exposures,
  shipmentCurrency,
  shipmentHsCode,
  mode = 'all',
}: Props) {
  const queryClient = useQueryClient()
  const [reviewerId, setReviewerId] = useState('')
  const [notification, setNotification] = useState(initialNotification)
  const [scopeText, setScopeText] = useState({ hs: '', destinations: '', conditions: '', evidence: '' })
  const [versionLinks, setVersionLinks] = useState({ previous: '', supersedes: '' })
  const [ruleDates, setRuleDates] = useState<Record<string, string>>({})
  const [ruleSourceVerified, setRuleSourceVerified] = useState<Record<string, boolean>>({})
  const [replayDates, setReplayDates] = useState(() => {
    const today = new Date()
    const from = new Date(today.getTime() - 30 * 24 * 60 * 60 * 1000)
    return {
      from: from.toISOString().slice(0, 10),
      to: today.toISOString().slice(0, 10),
      eventType: 'shipment',
    }
  })
  const [penalty, setPenalty] = useState({
    obligationId: '',
    type: 'daily_percentage' as PenaltyTerms['penalty_type'],
    currency: shipmentCurrency ?? '',
    base: 'contract_value' as NonNullable<PenaltyTerms['base']>,
    rate: '',
    amount: '',
    unitAmount: '',
    shortfall: '',
    delay: '',
    grace: '0',
    cap: '',
    capPercent: '',
    reviewerNote: '',
  })
  const [incentive, setIncentive] = useState<IncentiveCalculationRequest>({
    scheme: 'RoDTEP',
    event_date: '',
    export_type: 'DTA',
    fob_value_inr: '',
    quantity_kg: '',
    other_schemes: [],
  })

  const sources = useQuery({
    queryKey: ['regulatory-sources'],
    queryFn: api.listRegulatorySources,
  })
  const rules = useQuery({
    queryKey: ['regulatory-rules'],
    queryFn: api.listRegulatoryRules,
  })
  const schedules = useQuery({
    queryKey: ['incentive-schedules'],
    queryFn: api.listIncentiveSchedules,
  })

  async function refreshShipment() {
    await queryClient.invalidateQueries({ queryKey: ['workspace', shipmentId] })
    await queryClient.invalidateQueries({ queryKey: ['regulatory-rules'] })
    await queryClient.invalidateQueries({ queryKey: ['incentive-schedules'] })
  }

  const importRule = useMutation({
    mutationFn: (payload: NotificationImportRequest) => api.importRegulatoryNotification(payload),
    onSuccess: async () => {
      setNotification(initialNotification)
      setScopeText({ hs: '', destinations: '', conditions: '', evidence: '' })
      setVersionLinks({ previous: '', supersedes: '' })
      await queryClient.invalidateQueries({ queryKey: ['regulatory-rules'] })
    },
  })
  const reviewRule = useMutation({
    mutationFn: ({ rule, decision }: { rule: StatutoryRule; decision: 'approve' | 'reject' | 'needs_review' }) =>
      api.reviewRegulatoryRule(rule.id, {
        decision,
        reviewer_id: reviewerId.trim(),
        source_verified: decision === 'approve' && ruleSourceVerified[rule.id] === true,
        effective_from: ruleDates[rule.id] || rule.effective_from || undefined,
        conditions: rule.conditions,
      }),
    onSuccess: refreshShipment,
  })
  const reviewSchedule = useMutation({
    mutationFn: ({ schedule, decision }: { schedule: IncentiveSchedule; decision: 'approve' | 'reject' | 'needs_review' }) =>
      api.reviewIncentiveSchedule(schedule.id, {
        decision,
        reviewer_id: reviewerId.trim(),
        source_verified: decision === 'approve',
      }),
    onSuccess: refreshShipment,
  })
  const replay = useMutation({
    mutationFn: () => api.replayTithi(shipmentId, replayDates.from, replayDates.to, replayDates.eventType || undefined),
  })
  const createPenalty = useMutation({
    mutationFn: (payload: PenaltyExposureRequest) => api.createPenaltyExposure(shipmentId, payload),
    onSuccess: refreshShipment,
  })
  const calculateIncentive = useMutation({
    mutationFn: (payload: IncentiveCalculationRequest) => api.calculateIncentive(shipmentId, payload),
    onSuccess: refreshShipment,
  })

  function submitNotification(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    importRule.mutate({
      ...notification,
      hs_code_scope: splitList(scopeText.hs),
      destination_scope: splitList(scopeText.destinations),
      conditions: splitList(scopeText.conditions),
      evidence_required: splitList(scopeText.evidence),
      effective_from: notification.effective_from || null,
      effective_to: notification.effective_to || null,
      previous_version_id: versionLinks.previous.trim() || undefined,
      supersedes_rule_id: versionLinks.supersedes.trim() || undefined,
    })
  }

  function submitPenalty(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!penalty.obligationId || !reviewerId.trim()) return
    const terms: PenaltyTerms = {
      penalty_type: penalty.type,
      currency: penalty.currency.toUpperCase(),
      reviewer_id: reviewerId.trim(),
      reviewer_note: penalty.reviewerNote || undefined,
      grace_period_days: Number(penalty.grace),
      cap_amount: penalty.cap || undefined,
      cap_percent_of_base: penalty.capPercent || undefined,
    }
    if (penalty.type === 'daily_percentage' || penalty.type === 'tiered_daily_percentage') {
      terms.base = penalty.base
      if (penalty.type === 'daily_percentage') terms.rate_percent_per_day = penalty.rate
      else terms.tiers = [{ from_delay_day: 1, rate_percent_per_day: penalty.rate }]
    } else if (penalty.type === 'fixed' || penalty.type === 'documentary') {
      terms.fixed_amount = penalty.amount
    } else {
      terms.amount_per_unit = penalty.unitAmount
      terms.shortfall_quantity = penalty.shortfall
    }
    createPenalty.mutate({
      obligation_id: penalty.obligationId,
      delay_days: penalty.delay ? Number(penalty.delay) : undefined,
      terms,
    })
  }

  const confirmedObligations = obligations.filter((item) => item.confirmation_status === 'confirmed')
  const confirmedPenaltyObligations = confirmedObligations.filter(hasPenaltyLanguage)
  const displayedExposures = [...exposures].reverse()

  return (
    <section className="detail-grid regulatory-finance-module" aria-label="Regulatory and financial intelligence">
      {mode !== 'exposure' && <>
      <article className="detail-panel" id="tithi">
        <p className="eyebrow">Tithi · Effective-dated rule replay</p>
        <h2>Compare statutory obligations by event date</h2>
        <form className="module-form" onSubmit={(event) => {
          event.preventDefault()
          replay.mutate()
        }}>
          <div className="form-grid">
            <label>Event date from<input type="date" value={replayDates.from} onChange={(event) => setReplayDates((current) => ({ ...current, from: event.target.value }))} required /></label>
            <label>Event date to<input type="date" value={replayDates.to} onChange={(event) => setReplayDates((current) => ({ ...current, to: event.target.value }))} required /></label>
            <label>Event type<input value={replayDates.eventType} onChange={(event) => setReplayDates((current) => ({ ...current, eventType: event.target.value }))} /></label>
          </div>
          <button type="submit" disabled={replay.isPending || !replayDates.from || !replayDates.to || replayDates.from > replayDates.to}>
            {replay.isPending ? 'Replaying…' : 'Compare dates'}
          </button>
        </form>
        {replay.isError && <p className="inline-error" role="alert">{replay.error.message}</p>}
        {replay.data ? <ReplayDetails replay={replay.data} /> : <p className="muted">Rules are evaluated for explicit dates by the backend.</p>}
      </article>

      <article className="detail-panel" id="regulatory-sources">
        <p className="eyebrow">Regulatory source registry</p>
        <h2>Primary authorities</h2>
        {sources.isPending && <p role="status">Loading registered sources…</p>}
        {sources.isError && <p className="inline-error" role="alert">{sources.error.message}</p>}
        {sources.data?.items?.length ? (
          <ul className="source-list">{sources.data.items.map((source) => (
            <li key={source.id}>
              <a href={source.base_url} target="_blank" rel="noreferrer">{source.authority}</a>
              <small>{source.source_types.join(' · ')}</small>
            </li>
          ))}</ul>
        ) : sources.isSuccess ? <p className="muted">No government authorities are registered.</p> : null}
      </article>

      <article className="detail-panel">
        <p className="eyebrow">Tithi · Human review</p>
        <h2>Versioned rule catalogue</h2>
        <label>Reviewer identity<input placeholder="Required — e.g. aman" title="Review buttons stay disabled until reviewer identity is entered" value={reviewerId} onChange={(event) => setReviewerId(event.target.value)} required /></label>
        {rules.isPending && <p role="status">Loading rule versions…</p>}
        {rules.isError && <p className="inline-error" role="alert">{rules.error.message}</p>}
        {rules.data?.items?.map((rule) => (
          <div className="amendment-card" key={rule.id}>
            <div className="timeline-row">
              <strong>{rule.rule_name}</strong>
              <span>v{rule.version_number} · {rule.review_status} · {rule.source_status}</span>
            </div>
            <p>{rule.notification_reference}</p>
            <p>Published {rule.publication_date ?? 'date unavailable'} · Effective {rule.effective_from ?? 'date unresolved'} to {rule.effective_to ?? 'open-ended'}</p>
            <p>{rule.requirement}</p>
            <a href={rule.source_url} target="_blank" rel="noreferrer">Primary source</a>
            {rule.review_status !== 'approved' && (
              <div className="module-form">
                <label>Effective from<input type="date" value={ruleDates[rule.id] ?? rule.effective_from ?? ''} onChange={(event) => setRuleDates((current) => ({ ...current, [rule.id]: event.target.value }))} /></label>
                <label>
                  <input type="checkbox" checked={ruleSourceVerified[rule.id] ?? false} onChange={(event) => setRuleSourceVerified((current) => ({ ...current, [rule.id]: event.target.checked }))} />
                  I verified this rule against the primary source
                </label>
                <div className="form-actions">
                  <button type="button" disabled={reviewRule.isPending || !reviewerId.trim() || !ruleSourceVerified[rule.id] || !(ruleDates[rule.id] || rule.effective_from)} onClick={() => reviewRule.mutate({ rule, decision: 'approve' })}>Approve rule</button>
                  <button type="button" className="secondary" disabled={reviewRule.isPending || !reviewerId.trim()} onClick={() => reviewRule.mutate({ rule, decision: 'needs_review' })}>Needs review</button>
                  <button type="button" className="secondary" disabled={reviewRule.isPending || !reviewerId.trim()} onClick={() => reviewRule.mutate({ rule, decision: 'reject' })}>Reject</button>
                </div>
              </div>
            )}
          </div>
        ))}
        {rules.isSuccess && !rules.data.items?.length && <p className="muted">No statutory rules are registered.</p>}
        {reviewRule.isError && <p className="inline-error" role="alert">{reviewRule.error.message}</p>}
        {reviewRule.data && <p role="status">Review saved. {reviewRule.data.affected_shipments.length} shipment(s) may need evaluation.</p>}

        <details>
          <summary>Register notification details</summary>
          <p className="muted">This records reviewer-supplied metadata and an excerpt; it does not fetch or parse the source document.</p>
          <form className="module-form" onSubmit={submitNotification}>
            <div className="form-grid">
              <label>Rule ID<input value={notification.id} onChange={(event) => setNotification((current) => ({ ...current, id: event.target.value }))} required /></label>
              <label>Rule family ID<input value={notification.rule_family_id} onChange={(event) => setNotification((current) => ({ ...current, rule_family_id: event.target.value }))} required /></label>
              <label className="span-two">Rule name<input value={notification.rule_name} onChange={(event) => setNotification((current) => ({ ...current, rule_name: event.target.value }))} required /></label>
              <label>Jurisdiction<input value={notification.jurisdiction} onChange={(event) => setNotification((current) => ({ ...current, jurisdiction: event.target.value }))} required /></label>
              <label>Notification reference<input value={notification.notification_reference} onChange={(event) => setNotification((current) => ({ ...current, notification_reference: event.target.value }))} required /></label>
              <label>Publication date<input type="date" value={notification.publication_date} onChange={(event) => setNotification((current) => ({ ...current, publication_date: event.target.value }))} required /></label>
              <label>Effective from (optional)<input type="date" value={notification.effective_from ?? ''} onChange={(event) => setNotification((current) => ({ ...current, effective_from: event.target.value || null }))} /></label>
              <label>Effective to (optional)<input type="date" value={notification.effective_to ?? ''} onChange={(event) => setNotification((current) => ({ ...current, effective_to: event.target.value || null }))} /></label>
              <label>Verified-on date<input type="date" value={notification.verified_on} onChange={(event) => setNotification((current) => ({ ...current, verified_on: event.target.value }))} required /></label>
              <label className="span-two">Primary source URL<input type="url" value={notification.source_url} onChange={(event) => setNotification((current) => ({ ...current, source_url: event.target.value }))} required /></label>
              <label>HS code scopes (comma-separated)<input value={scopeText.hs} onChange={(event) => setScopeText((current) => ({ ...current, hs: event.target.value }))} /></label>
              <label>Destination scopes (comma-separated)<input value={scopeText.destinations} onChange={(event) => setScopeText((current) => ({ ...current, destinations: event.target.value }))} /></label>
              <label className="span-two">Rule requirement<input value={notification.requirement} onChange={(event) => setNotification((current) => ({ ...current, requirement: event.target.value }))} required /></label>
              <label className="span-two">Conditions (comma-separated)<input value={scopeText.conditions} onChange={(event) => setScopeText((current) => ({ ...current, conditions: event.target.value }))} /></label>
              <label className="span-two">Evidence required (comma-separated)<input value={scopeText.evidence} onChange={(event) => setScopeText((current) => ({ ...current, evidence: event.target.value }))} /></label>
              <label className="span-two">Exact source excerpt<textarea value={notification.source_excerpt} onChange={(event) => setNotification((current) => ({ ...current, source_excerpt: event.target.value }))} required /></label>
              <label>Previous version ID<input value={versionLinks.previous} onChange={(event) => setVersionLinks((current) => ({ ...current, previous: event.target.value }))} /></label>
              <label>Superseded rule ID<input value={versionLinks.supersedes} onChange={(event) => setVersionLinks((current) => ({ ...current, supersedes: event.target.value }))} /></label>
            </div>
            <button type="submit" disabled={importRule.isPending}>{importRule.isPending ? 'Registering…' : 'Register as proposed'}</button>
          </form>
          {importRule.isError && <p className="inline-error" role="alert">{importRule.error.message}</p>}
          {importRule.isSuccess && <p role="status">Notification registered as proposed; human source verification is still required.</p>}
        </details>
      </article>
      </>}

      {mode !== 'tithi' && <>
      <article className="detail-panel" id="exposure">
        <p className="eyebrow">Money-at-Risk · Buyer penalties</p>
        <h2>Review explicit clause terms</h2>
        {displayedExposures.length ? (
          <div className="exposure-list">{displayedExposures.map((exposure) => (
            <div className="exposure-card" key={exposure.id}>
              <div className="exposure-row"><strong>{exposure.exposure_type.replaceAll('_', ' ')}</strong><span>{exposure.currency ?? 'Currency unavailable'} · {exposure.amount ?? 'Unpriced'}</span></div>
              <p>{exposure.formula}</p>
              <small>{exposure.verification_status}{exposure.calculation_provenance ? ` · ${exposure.calculation_provenance}` : ''}</small>
              {exposure.source_url && <a href={exposure.source_url} target="_blank" rel="noreferrer">{exposure.notification_reference ?? 'Schedule source'}</a>}
              {exposure.status_reason && <p>{exposure.status_reason}</p>}
            </div>
          ))}</div>
        ) : <p className="muted">No financial exposure records are available.</p>}
        <form className="module-form" onSubmit={submitPenalty}>
          <label>Confirmed buyer clause<select value={penalty.obligationId} onChange={(event) => setPenalty((current) => ({ ...current, obligationId: event.target.value }))} required>
            <option value="">Select a confirmed clause</option>
            {confirmedPenaltyObligations.map((obligation) => <option key={obligation.id} value={obligation.id}>{obligation.requirement}</option>)}
          </select></label>
          <div className="form-grid">
            <label>Penalty structure<select value={penalty.type} onChange={(event) => setPenalty((current) => ({ ...current, type: event.target.value as PenaltyTerms['penalty_type'] }))}>
              <option value="daily_percentage">Daily percentage</option><option value="fixed">Fixed</option><option value="tiered_daily_percentage">Tiered daily percentage</option><option value="quantity_shortfall">Quantity shortfall</option><option value="documentary">Documentary</option>
            </select></label>
            <label>
              Currency{shipmentCurrency ? ` (shipment: ${shipmentCurrency})` : ''}
              <input maxLength={3} value={penalty.currency} onChange={(event) => setPenalty((current) => ({ ...current, currency: event.target.value }))} required />
            </label>
            {(penalty.type === 'daily_percentage' || penalty.type === 'tiered_daily_percentage') && (
              <>
                <label>Calculation base<select value={penalty.base} onChange={(event) => setPenalty((current) => ({ ...current, base: event.target.value as typeof current.base }))}><option value="contract_value">Contract value</option><option value="shipment_value">Shipment value</option></select></label>
                <label>Rate (% per day)<input inputMode="decimal" value={penalty.rate} onChange={(event) => setPenalty((current) => ({ ...current, rate: event.target.value }))} required /></label>
                <label>Delay days<input type="number" min="0" value={penalty.delay} onChange={(event) => setPenalty((current) => ({ ...current, delay: event.target.value }))} required /></label>
                <label>Grace days<input type="number" min="0" value={penalty.grace} onChange={(event) => setPenalty((current) => ({ ...current, grace: event.target.value }))} /></label>
              </>
            )}
            {(penalty.type === 'fixed' || penalty.type === 'documentary') && <label>Explicit fixed amount<input inputMode="decimal" value={penalty.amount} onChange={(event) => setPenalty((current) => ({ ...current, amount: event.target.value }))} required /></label>}
            {penalty.type === 'quantity_shortfall' && (
              <>
                <label>Amount per unit<input inputMode="decimal" value={penalty.unitAmount} onChange={(event) => setPenalty((current) => ({ ...current, unitAmount: event.target.value }))} required /></label>
                <label>Shortfall quantity<input inputMode="decimal" value={penalty.shortfall} onChange={(event) => setPenalty((current) => ({ ...current, shortfall: event.target.value }))} required /></label>
              </>
            )}
            <label>Maximum cap (optional)<input inputMode="decimal" value={penalty.cap} onChange={(event) => setPenalty((current) => ({ ...current, cap: event.target.value }))} /></label>
            {(penalty.type === 'daily_percentage' || penalty.type === 'tiered_daily_percentage') && (
              <label>Maximum percentage of selected base (optional)<input inputMode="decimal" value={penalty.capPercent} onChange={(event) => setPenalty((current) => ({ ...current, capPercent: event.target.value }))} /></label>
            )}
            <label className="span-two">Reviewer note<input value={penalty.reviewerNote} onChange={(event) => setPenalty((current) => ({ ...current, reviewerNote: event.target.value }))} /></label>
          </div>
          {confirmedPenaltyObligations.length ? (
            <button type="submit" disabled={createPenalty.isPending || !reviewerId.trim()}>{createPenalty.isPending ? 'Recording…' : 'Calculate from reviewed terms'}</button>
          ) : confirmedObligations.length ? (
            <p className="muted">No confirmed penalty clause is available. A delivery date alone is not a priced penalty; Vachan must identify and a reviewer must confirm the explicit penalty terms first.</p>
          ) : <p className="muted">Confirm a buyer penalty clause before pricing an exposure.</p>}
        </form>
        {createPenalty.isError && <p className="inline-error" role="alert">{createPenalty.error.message}</p>}
      </article>

      <article className="detail-panel">
        <p className="eyebrow">Money-at-Risk · Verified incentives</p>
        <h2>Check a source-backed schedule</h2>
        {schedules.isPending && <p role="status">Loading incentive schedules…</p>}
        {schedules.isError && <p className="inline-error" role="alert">{schedules.error.message}</p>}
        {schedules.data?.items
          ?.filter(
            (schedule) =>
              !schedule.hs_code_scope.length ||
              (shipmentHsCode != null &&
                schedule.hs_code_scope.some((scope) =>
                  shipmentHsCode.toLowerCase().startsWith(scope.toLowerCase()),
                )),
          )
          .map((schedule) => (
          <div className="amendment-card" key={schedule.id}>
            <strong>{schedule.scheme} · {schedule.review_status} / {schedule.source_status}</strong>
            <p>{schedule.notification_reference}</p>
            <p>HS {schedule.hs_code_scope.join(', ') || 'all'} · {schedule.effective_from} to {schedule.effective_to ?? 'open-ended'}</p>
            <a href={schedule.source_url} target="_blank" rel="noreferrer">Primary schedule</a>
            {schedule.review_status !== 'approved' && (
              <button type="button" disabled={reviewSchedule.isPending || !reviewerId.trim()} onClick={() => reviewSchedule.mutate({ schedule, decision: 'approve' })}>
                Verify source and approve schedule
              </button>
            )}
          </div>
        ))}
        {schedules.isSuccess && !schedules.data.items?.length && <p className="muted">No incentive schedules are registered.</p>}
        {schedules.isSuccess &&
          schedules.data.items?.length > 0 &&
          !schedules.data.items.some(
            (schedule) =>
              !schedule.hs_code_scope.length ||
              (shipmentHsCode != null &&
                schedule.hs_code_scope.some((scope) =>
                  shipmentHsCode.toLowerCase().startsWith(scope.toLowerCase()),
                )),
          ) && (
            <p className="muted">
              No registered incentive schedule matches this shipment HS code
              {shipmentHsCode ? ` ${shipmentHsCode}` : ''}. Non-matching schedules are not shown.
            </p>
          )}
        {reviewSchedule.isError && <p className="inline-error" role="alert">{reviewSchedule.error.message}</p>}
        <form className="module-form" onSubmit={(event) => {
          event.preventDefault()
          calculateIncentive.mutate(incentive)
        }}>
          <div className="form-grid">
            <label>Scheme<select value={incentive.scheme} onChange={(event) => setIncentive((current) => ({ ...current, scheme: event.target.value as IncentiveSchedule['scheme'] }))}>
              {schemeNames.map((scheme) => <option key={scheme} value={scheme}>{scheme}</option>)}
            </select></label>
            <label>Event date<input type="date" value={incentive.event_date} onChange={(event) => setIncentive((current) => ({ ...current, event_date: event.target.value }))} required /></label>
            <label>Export category<select value={incentive.export_type} onChange={(event) => setIncentive((current) => ({ ...current, export_type: event.target.value as IncentiveCalculationRequest['export_type'] }))}>
              <option value="DTA">DTA</option><option value="AA">Advance Authorisation</option><option value="SEZ">SEZ</option><option value="EOU">EOU</option>
            </select></label>
            <label>FOB value (INR)<input inputMode="decimal" value={incentive.fob_value_inr} onChange={(event) => setIncentive((current) => ({ ...current, fob_value_inr: event.target.value }))} required /></label>
            <label>Quantity (kg)<input inputMode="decimal" value={incentive.quantity_kg} onChange={(event) => setIncentive((current) => ({ ...current, quantity_kg: event.target.value }))} required /></label>
            <label className="span-two">Other schemes (comma-separated)<input value={incentive.other_schemes.join(', ')} onChange={(event) => setIncentive((current) => ({ ...current, other_schemes: splitList(event.target.value) }))} /></label>
          </div>
          <p className="muted">The backend requires an approved schedule and does not assume scheme stacking.</p>
          <button type="submit" disabled={calculateIncentive.isPending || !incentive.event_date || !incentive.fob_value_inr || !incentive.quantity_kg}>
            {calculateIncentive.isPending ? 'Checking…' : 'Check incentive eligibility'}
          </button>
        </form>
        {calculateIncentive.isError && <p className="inline-error" role="alert">{calculateIncentive.error.message}</p>}
      </article>
      </>}
    </section>
  )
}
