import { useState } from 'react'
import type {
  Amendment,
  Evaluation,
  Exposure,
  FeasibilityPlanInput,
  FeasibilityResult,
  Obligation,
  RuleReplay,
} from './api/client'

type MutationState = {
  pending: boolean
  error?: Error | null
}

function MutationNotice({ error }: { error?: Error | null }) {
  return error ? (
    <p className="inline-error" role="alert">
      {error.message}
    </p>
  ) : null
}

export function AmendmentPanel({
  amendments,
  onResolve,
  pending,
  error,
}: {
  amendments: Amendment[]
  onResolve: (id: string, decision: 'confirm_supersession' | 'reject_supersession' | 'needs_review', note: string) => void
} & MutationState) {
  const [notes, setNotes] = useState<Record<string, string>>({})

  return (
    <article className="detail-panel" id="amendments">
      <p className="eyebrow">Amendment Intelligence</p>
      <h2>Version timeline</h2>
      {amendments.length ? (
        <div className="timeline-list">
          {amendments.map((amendment) => (
            <div className="amendment-card" key={amendment.id}>
              <div className="timeline-row">
                <span>{amendment.resolution_status}</span>
                <strong>{amendment.id}</strong>
                <small>{new Date(amendment.received_at).toLocaleString()}</small>
              </div>
              {amendment.changed_fields?.length ? (
                <ul className="change-list">
                  {amendment.changed_fields.map((field, index) => (
                    <li key={`${amendment.id}-change-${index}`}>
                      {Object.entries(field).map(([key, value]) => `${key}: ${String(value)}`).join(' · ')}
                    </li>
                  ))}
                </ul>
              ) : null}
              {amendment.candidate_supersession && (
                <p className="muted">Candidate supersession: {amendment.candidate_supersession}</p>
              )}
              {amendment.resolution_status === 'proposed' || amendment.resolution_status === 'needs_review' ? (
                <div className="module-form">
                  <label>
                    Reviewer note
                    <input
                      value={notes[amendment.id] ?? ''}
                      onChange={(event) =>
                        setNotes((current) => ({ ...current, [amendment.id]: event.target.value }))
                      }
                    />
                  </label>
                  <div className="form-actions">
                    <button type="button" disabled={pending} onClick={() => onResolve(amendment.id, 'confirm_supersession', notes[amendment.id] ?? '')}>
                      Confirm supersession
                    </button>
                    <button type="button" className="secondary" disabled={pending} onClick={() => onResolve(amendment.id, 'reject_supersession', notes[amendment.id] ?? '')}>
                      Reject
                    </button>
                    <button type="button" className="secondary" disabled={pending} onClick={() => onResolve(amendment.id, 'needs_review', notes[amendment.id] ?? '')}>
                      Needs review
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          ))}
        </div>
      ) : (
        <p className="muted">No amendment records in the workspace.</p>
      )}
      <MutationNotice error={error} />
    </article>
  )
}

type TaskDraft = {
  id: string
  name: string
  duration_days: string
  provenance: FeasibilityPlanInput['tasks'][number]['provenance']
  depends_on: string
}

const blankTask = (): TaskDraft => ({
  id: '',
  name: '',
  duration_days: '',
  provenance: 'USER_INPUT',
  depends_on: '',
})

function milestoneValue(milestone: Record<string, unknown>, key: string) {
  const value = milestone[key]
  return value === undefined || value === null ? '—' : String(value)
}

export function FeasibilityPanel({
  result,
  onSave,
  pending,
  error,
}: {
  result?: FeasibilityResult
  onSave: (plan: FeasibilityPlanInput) => void
} & MutationState) {
  const [planningDate, setPlanningDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [deadline, setDeadline] = useState(() => {
    const finishes = (result?.milestones ?? [])
      .map((m) => (m as Record<string, unknown>).latest_finish)
      .filter((v): v is string => typeof v === 'string' && v.length > 0)
      .sort()
    return finishes[finishes.length - 1] ?? ''
  })
  const [tasks, setTasks] = useState<TaskDraft[]>([blankTask()])
  const [validationError, setValidationError] = useState('')

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setValidationError('')
    if (!planningDate || !deadline || planningDate > deadline) {
      setValidationError('Choose a planning date on or before the deadline.')
      return
    }
    if (tasks.some((task) => !task.id.trim() || !task.name.trim())) {
      setValidationError('Every task needs a unique ID and a name.')
      return
    }
    const ids = tasks.map((task) => task.id.trim())
    if (new Set(ids).size !== ids.length) {
      setValidationError('Task IDs must be unique.')
      return
    }
    if (tasks.some((task) => task.depends_on.split(',').map((id) => id.trim()).filter(Boolean).includes(task.id.trim()))) {
      setValidationError('A task cannot depend on itself.')
      return
    }

    onSave({
      planning_date: planningDate,
      deadline,
      tasks: tasks.map((task) => ({
        id: task.id.trim(),
        name: task.name.trim(),
        duration_days: task.duration_days === '' ? undefined : Number(task.duration_days),
        provenance: task.provenance,
        depends_on: task.depends_on.split(',').map((id) => id.trim()).filter(Boolean),
      })),
    })
  }

  return (
    <article className="detail-panel" id="feasibility">
      <p className="eyebrow">Promise-to-Physical Feasibility</p>
      <h2>Backward schedule</h2>
      {result ? (
        <div className="schedule-summary">
          <strong className={`status-${result.status}`}>{result.status.replaceAll('_', ' ')}</strong>
          {result.critical_path?.length ? <span>Critical path: {result.critical_path.join(' → ')}</span> : null}
          {result.assumptions?.map((assumption) => <p className="muted" key={assumption}>{assumption}</p>)}
          {result.milestones.length ? (
            <div className="table-scroll">
              <table>
                <thead><tr><th>Task</th><th>Duration</th><th>Earliest</th><th>Latest start</th><th>Slack</th><th>Basis</th></tr></thead>
                <tbody>
                  {result.milestones.map((milestone, index) => (
                    <tr key={milestoneValue(milestone, 'id') || index}>
                      <td>{milestoneValue(milestone, 'name')}</td>
                      <td>{milestoneValue(milestone, 'duration_days')}</td>
                      <td>{milestoneValue(milestone, 'earliest_start')}</td>
                      <td>{milestoneValue(milestone, 'latest_start')}</td>
                      <td>{milestoneValue(milestone, 'slack_days')}</td>
                      <td>{milestoneValue(milestone, 'provenance')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="muted">The backend has no scheduled milestones yet.</p>}
        </div>
      ) : <p className="muted">No feasibility schedule is available.</p>}
      <form className="module-form" onSubmit={submit}>
        <div className="form-grid">
          <label>Planning date<input type="date" value={planningDate} onChange={(event) => setPlanningDate(event.target.value)} required /></label>
          <label>Shipment deadline<input type="date" value={deadline} onChange={(event) => setDeadline(event.target.value)} required /></label>
        </div>
        <h3>Tasks and prerequisites</h3>
        {tasks.map((task, index) => (
          <fieldset className="task-row" key={`task-${index}`}>
            <legend>Task {index + 1}</legend>
            <div className="form-grid">
              <label>Task ID<input value={task.id} onChange={(event) => setTasks((current) => current.map((item, i) => i === index ? { ...item, id: event.target.value } : item))} required /></label>
              <label>Name<input value={task.name} onChange={(event) => setTasks((current) => current.map((item, i) => i === index ? { ...item, name: event.target.value } : item))} required /></label>
              <label>Duration (days)<input type="number" min="0" value={task.duration_days} onChange={(event) => setTasks((current) => current.map((item, i) => i === index ? { ...item, duration_days: event.target.value } : item))} /></label>
              <label>Duration basis<select value={task.provenance} onChange={(event) => setTasks((current) => current.map((item, i) => i === index ? { ...item, provenance: event.target.value as TaskDraft['provenance'] } : item))}>
                <option value="USER_INPUT">User input</option><option value="VERIFIED">Verified</option><option value="TYPICAL">Typical</option><option value="UNVERIFIABLE">Unverifiable</option>
              </select></label>
              <label className="span-two">Depends on task IDs (comma-separated)<input value={task.depends_on} onChange={(event) => setTasks((current) => current.map((item, i) => i === index ? { ...item, depends_on: event.target.value } : item))} /></label>
            </div>
            {tasks.length > 1 && <button type="button" className="text-button" onClick={() => setTasks((current) => current.filter((_, i) => i !== index))}>Remove task</button>}
          </fieldset>
        ))}
        <button type="button" className="secondary" onClick={() => setTasks((current) => [...current, blankTask()])}>Add task</button>
        {validationError && <p className="inline-error" role="alert">{validationError}</p>}
        <button type="submit" disabled={pending}>{pending ? 'Scheduling…' : 'Save and schedule'}</button>
      </form>
      <MutationNotice error={error} />
    </article>
  )
}

export function TithiPanel({
  onReplay,
  result,
  pending,
  error,
}: {
  onReplay: (fromDate: string, toDate: string, eventType: string) => void
  result?: RuleReplay
} & MutationState) {
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [eventType, setEventType] = useState('')
  const [validationError, setValidationError] = useState('')

  return (
    <article className="detail-panel" id="tithi">
      <p className="eyebrow">Tithi — Statutory Rule Replay</p>
      <h2>Compare event dates</h2>
      <form className="module-form" onSubmit={(event) => {
        event.preventDefault()
        if (!fromDate || !toDate || fromDate > toDate) {
          setValidationError('Choose two event dates in chronological order.')
          return
        }
        setValidationError('')
        onReplay(fromDate, toDate, eventType)
      }}>
        <div className="form-grid">
          <label>Event date from<input type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} required /></label>
          <label>Event date to<input type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} required /></label>
          <label>Event type<input value={eventType} onChange={(event) => setEventType(event.target.value)} placeholder="e.g. shipment" /></label>
        </div>
        {validationError && <p className="inline-error" role="alert">{validationError}</p>}
        <button type="submit" disabled={pending}>{pending ? 'Replaying…' : 'Replay rules'}</button>
      </form>
      {result ? (
        <div className="replay-result" aria-live="polite">
          <p>Comparison: <strong>{result.from_date}</strong> → <strong>{result.to_date}</strong></p>
          <p>{result.changes.length} rule change(s) returned by the backend.</p>
          {result.changes.length ? <pre>{JSON.stringify(result.changes, null, 2)}</pre> : <p className="muted">No rule changes were reported for these dates.</p>}
          {result.evaluation_before && <p>Before: {result.evaluation_before.verdict.replaceAll('_', ' ')}</p>}
          {result.evaluation_after && <p>After: {result.evaluation_after.verdict.replaceAll('_', ' ')}</p>}
        </div>
      ) : <p className="muted">Select explicit event dates to request a historical replay.</p>}
      <MutationNotice error={error} />
    </article>
  )
}

export function ExposurePanel({
  exposures,
  obligations,
  onCreate,
  pending,
  error,
}: {
  exposures: Exposure[]
  obligations: Obligation[]
  onCreate: (obligationId: string, delayDays?: number) => void
} & MutationState) {
  const [obligationId, setObligationId] = useState('')
  const [delayDays, setDelayDays] = useState('')
  const confirmed = obligations.filter((obligation) => obligation.confirmation_status === 'confirmed')

  return (
    <article className="detail-panel" id="exposure">
      <p className="eyebrow">Money-at-Risk Ledger</p>
      <h2>Financial exposure</h2>
      {exposures.length ? (
        <div className="exposure-list">
          {exposures.map((exposure) => (
            <div className="exposure-card" key={exposure.id}>
              <div className="exposure-row">
                <strong>{exposure.exposure_type.replaceAll('_', ' ')}</strong>
                <span>{exposure.currency ?? 'Currency unspecified'} · {exposure.amount ?? 'Unpriced'}</span>
              </div>
              <p>{exposure.formula}</p>
              <small>{exposure.verification_status}{exposure.calculation_provenance ? ` · ${exposure.calculation_provenance}` : ''}</small>
            </div>
          ))}
        </div>
      ) : <p className="muted">No priced or unpriced exposure items recorded.</p>}
      <form className="module-form" onSubmit={(event) => {
        event.preventDefault()
        if (obligationId) onCreate(obligationId, delayDays === '' ? undefined : Number(delayDays))
      }}>
        <h3>Create penalty exposure from a confirmed clause</h3>
        {confirmed.length ? (
          <>
            <label>Confirmed obligation<select value={obligationId} onChange={(event) => setObligationId(event.target.value)} required>
              <option value="">Select a confirmed obligation</option>
              {confirmed.map((obligation) => <option value={obligation.id} key={obligation.id}>{obligation.requirement}</option>)}
            </select></label>
            <label>Delay days (if applicable)<input type="number" min="0" value={delayDays} onChange={(event) => setDelayDays(event.target.value)} /></label>
            <p className="muted">The backend verifies clause evidence and determines whether the amount is priced or remains unpriced risk.</p>
            <button type="submit" disabled={pending || !obligationId}>{pending ? 'Calculating…' : 'Create exposure'}</button>
          </>
        ) : <p className="muted">Confirm a buyer obligation before requesting exposure review.</p>}
      </form>
      <MutationNotice error={error} />
    </article>
  )
}

export function EvaluationDetails({
  evaluation,
  onNavigateModule,
}: {
  evaluation?: Evaluation
  onNavigateModule?: (moduleId: string) => void
}) {
  if (!evaluation) return null
  return (
    <div className="evaluation-details">
      <p>Evaluated at {new Date(evaluation.evaluated_at).toLocaleString()}</p>
      {evaluation.blockers.length > 0 && (
        <div className="evaluation-group">
          <strong>Blockers ({evaluation.blockers.length})</strong>
          <ul className="evaluation-item-list">
            {evaluation.blockers.map((item, index) => (
              <li key={`blocker-${index}`}>
                {String(item.message ?? item.code ?? Object.values(item).join(' · '))}
              </li>
            ))}
          </ul>
        </div>
      )}
      {evaluation.unverifiable_items.length > 0 && (
        <div className="evaluation-group">
          <strong>Unverifiable items ({evaluation.unverifiable_items.length})</strong>
          <ul className="evaluation-item-list">
            {evaluation.unverifiable_items.map((item, index) => (
              <li key={`unverifiable-${index}`}>
                {String(item.message ?? item.code ?? Object.values(item).join(' · '))}
              </li>
            ))}
          </ul>
        </div>
      )}
      {evaluation.recommended_actions?.length ? (
        <div className="evaluation-group">
          <strong>Next recommended actions</strong>
          <ul className="evaluation-item-list">
            {evaluation.recommended_actions.map((action, index) => {
              const targetModule = typeof action.module === 'string' ? action.module : undefined
              return (
                <li key={`action-${index}`} className="evaluation-action-row">
                  <span>{String(action.action ?? Object.values(action).map(String).join(' · '))}</span>
                  {onNavigateModule && targetModule && (
                    <button
                      type="button"
                      className="action-link-btn"
                      onClick={() => onNavigateModule(targetModule)}
                    >
                      Open {targetModule}
                    </button>
                  )}
                </li>
              )
            })}
          </ul>
        </div>
      ) : null}
    </div>
  )
}
