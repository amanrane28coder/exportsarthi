import { useEffect, useState } from 'react'
import { Background, Controls, ReactFlow, ReactFlowProvider, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { layoutGraphPositions } from '../../graphLayout'

export type OpsMilestone = { external_id: string; record_type: string; name: string; earliest_finish?: string | null; latest_finish?: string | null; slack_days?: number | null; status: string; provenance: string }
export type OpsGraph = { nodes: Array<{id:string;type:string;label:string;status:string}>; edges: Array<{id:string;source:string;target:string;relationship:string}> }

export function OperationsSummary({ milestones, criticalPath }: { milestones: OpsMilestone[]; criticalPath: string[] }) {
  return (
    <div className="ops-card">
      <h3>Schedule milestones</h3>
      <p className="muted">Critical path: <strong>{criticalPath.join(' → ') || 'unverifiable'}</strong></p>
      <div className="table-scroll">
        <table>
          <thead><tr><th>Record</th><th>Type</th><th>Finish</th><th>Slack</th><th>Status</th><th>Provenance</th></tr></thead>
          <tbody>{milestones.map(m => <tr key={m.external_id}><td>{m.name}</td><td>{m.record_type}</td><td className="tabular-nums">{m.earliest_finish ?? '—'}</td><td className="tabular-nums">{m.slack_days ?? '—'}</td><td>{m.status}</td><td>{m.provenance}</td></tr>)}</tbody>
        </table>
      </div>
    </div>
  )
}

export type OpsEvent = { id:string; record_external_id:string; record_type:string; event_type:string; shift_days?:number|null; old_values:Record<string,unknown>; new_values:Record<string,unknown>; source:string; provenance:string; evidence:string; status:string; received_at:string; source_timestamp?:string|null }
export function EventsInbox({ events, onConfirm, onReject }: { events: OpsEvent[]; onConfirm:(id:string)=>void; onReject:(id:string)=>void }) {
  const pending = events.filter(e=>e.status==='PENDING')
  return (
    <div className="ops-card">
      <h3>Live events inbox ({pending.length} pending)</h3>
      {pending.length===0 && <p className="muted">No pending events. New supplier/buyer updates appear here for confirmation.</p>}
      {pending.map(e=>(
        <article className="ops-event-card" key={e.id}>
          <p><strong>{e.event_type.replaceAll('_', ' ')}</strong> · {e.record_external_id} ({e.record_type.replaceAll('_', ' ')}) {e.shift_days!=null && <>· shift {e.shift_days>0?'+':''}{e.shift_days} days</>}</p>
          <p className="muted">Change: {e.shift_days!=null?`${e.record_external_id} shifts ${e.shift_days>0?'+':''}${e.shift_days} days`:Object.entries(e.new_values).map(([k,v])=>`${k.replaceAll('_',' ')} → ${String(v)}`).join(', ') || 'update pending confirmation'}</p>
          {e.evidence && <blockquote>{e.evidence}</blockquote>}
          <p className="muted"><span>{e.provenance.replaceAll('_', ' ')}</span> · source: {e.source} · as of {new Date(e.source_timestamp ?? e.received_at).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })}</p>
          <div className="form-actions">
            <button type="button" onClick={()=>onConfirm(e.id)}>Confirm event</button>
            <button type="button" className="secondary" onClick={()=>onReject(e.id)}>Reject</button>
          </div>
        </article>
      ))}
    </div>
  )
}
export function EmailIngest({
  onAnalyze,
  result,
}: {
  onAnalyze: (file: File) => Promise<boolean>
  result?: string
}) {
  const [file, setFile] = useState<File | null>(null)
  const [pending, setPending] = useState(false)

  async function analyze() {
    if (!file) return
    setPending(true)
    try {
      if (await onAnalyze(file)) setFile(null)
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="ops-card ops-form">
      <h3>Automatic update from email</h3>
      <p className="muted">Choose a supplier/buyer .eml or .txt email, then analyze it to propose a change for human confirmation.</p>
      <label>supplier/buyer email file<input type="file" accept=".eml,.txt,message/rfc822,text/plain"
        onChange={e=>setFile(e.target.files?.[0] ?? null)} /></label>
      <button type="button" disabled={!file || pending} onClick={() => void analyze()}>
        {pending ? 'Analyzing email…' : 'Analyze email'}
      </button>
      {result && <p className="muted" aria-live="polite">{result}</p>}
    </div>
  )
}
export type CsvPreview = { rows:Array<{external_id:string;record_type:string;name:string;action:string;provenance:string;source:string}>; errors:Array<{row:number;error:string}>; valid:boolean; create_count:number }
export function CsvPreviewTable({ preview }: { preview: CsvPreview }) {
  return (
    <div>
      <p className="muted">CSV preview: {preview.create_count} to create{preview.valid?'':' — fix duplicates/errors before import'}</p>
      <div className="table-scroll">
        <table>
          <thead><tr><th>ID</th><th>Type</th><th>Name</th><th>Action</th><th>Provenance</th><th>Source</th></tr></thead>
          <tbody>{preview.rows.map(r=><tr key={r.external_id}><td>{r.external_id}</td><td>{r.record_type}</td><td>{r.name}</td><td>{r.action}</td><td>{r.provenance}</td><td>{r.source}</td></tr>)}</tbody>
        </table>
      </div>
      {preview.errors.map(e=><p className="inline-error" key={e.row} role="alert">{e.row ? `Row ${e.row}` : 'CSV'}: {e.error}</p>)}
    </div>
  )
}
const base = () => (import.meta.env.VITE_API_BASE_URL as string | undefined) || 'http://localhost:8000/api/v1'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function apiErrorMessage(body: unknown, status: number, operation = 'Operations API') {
  const payload = isRecord(body) ? body : {}
  const detail = payload.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => {
      if (!isRecord(item)) return String(item)
      const location = Array.isArray(item.loc) ? item.loc.join('.') : 'request'
      return `${location}: ${String(item.msg ?? 'Invalid value')}`
    })
    return messages.join('; ') || `${operation} ${status}`
  }
  if (isRecord(detail)) {
    if (typeof detail.message === 'string') return detail.message
    if (typeof detail.error === 'string') return detail.error
  }
  return typeof payload.message === 'string' ? payload.message : `${operation} ${status}`
}

async function call(path: string, init?: RequestInit) {
  const res = await fetch(`${base()}${path}`, { headers: { 'Content-Type': 'application/json' }, ...init })
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    throw new Error(apiErrorMessage(body, res.status))
  }
  return res.json()
}

export default function OperationsPanel({ shipmentId }: { shipmentId: string }) {
  const [milestones, setMilestones] = useState<OpsMilestone[]>([])
  const [criticalPath, setCriticalPath] = useState<string[]>([])
  const [graph, setGraph] = useState<OpsGraph>({ nodes: [], edges: [] })
  const [simulation, setSimulation] = useState<any>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [events, setEvents] = useState<OpsEvent[]>([])
  const [csvText, setCsvText] = useState('')
  const [csvPreview, setCsvPreview] = useState<CsvPreview | null>(null)
  const [emailResult, setEmailResult] = useState('')
  const [error, setError] = useState('')
  const [form, setForm] = useState({ external_id: '', record_type: 'procurement', name: '', duration_days: '1', depends_on: '', planned_start: '', source: 'user input' })
  const [plan, setPlan] = useState(() => ({ planning_date: new Date().toISOString().slice(0,10), deadline: '', shift_days: '4', record_external_id: '' }))
  const run = async (fn: () => Promise<void>) => { try { setError(''); await fn(); return true } catch (e) { setError(e instanceof Error ? e.message : 'Operations failed'); return false } }
  const refreshGraph = async () => setGraph(await call(`/shipments/${shipmentId}/operations/graph`))
  const refreshEvents = async () => setEvents((await call(`/shipments/${shipmentId}/operations/events`)).items)
  useEffect(()=>{ let live=true
    call(`/shipments/${shipmentId}/operations/events`).then(r=>{ if(live) setEvents(r.items) }).catch(()=>{})
    call(`/shipments/${shipmentId}/operations/graph`).then(r=>{ if(live) setGraph(r) }).catch(()=>{})
    call(`/shipments/${shipmentId}/feasibility`).then(r=>{ if(live && Array.isArray(r.milestones)) { setMilestones(r.milestones); setCriticalPath(r.critical_path ?? []); const finishes=r.milestones.map((m:any)=>m.latest_finish).filter(Boolean).sort(); if(finishes.length) setPlan(prev=>prev.deadline?prev:{...prev,deadline:finishes[finishes.length-1]}) } }).catch(()=>{})
    return ()=>{ live=false } },[shipmentId])
  const calculate = () => run(async () => {
    const r = await call(`/shipments/${shipmentId}/operations/feasibility/calculate`, { method: 'POST', body: JSON.stringify({ planning_date: plan.planning_date, deadline: plan.deadline }) })
    setMilestones(r.milestones); setCriticalPath(r.critical_path); await refreshGraph()
  })
  const positions = layoutGraphPositions(graph.nodes, graph.edges)
  const nodes: Node[] = graph.nodes.map(n => ({ id: n.id, position: positions.get(n.id) ?? { x: 0, y: 0 }, data: { label: `${n.label}\n${n.type} · ${n.status}` }, style: { width: 190, whiteSpace: 'pre-wrap' } }))
  const edges: Edge[] = graph.edges.map(e => ({ id: e.id, source: e.source, target: e.target, label: e.relationship }))
  return <section className="detail-panel ops-section" id="operations">
    <div className="section-heading">
      <div>
        <p className="eyebrow">Operational Intelligence</p>
        <h2>Feasibility &amp; Operational Graph</h2>
      </div>
    </div>
    {error && <p className="inline-error" role="alert">{error}</p>}
    <div className="ops-grid">
      <form className="ops-card ops-form module-form" onSubmit={e => { e.preventDefault(); run(async () => { await call(`/shipments/${shipmentId}/operations/records`, { method: 'POST', body: JSON.stringify({ ...form, duration_days: Number(form.duration_days), depends_on: form.depends_on.split(';').map(x=>x.trim()).filter(Boolean), planned_start: form.planned_start || null }) }); await refreshGraph() }) }}>
        <h3>Add operational record</h3>
        <div className="form-grid">
          {(['external_id','name','depends_on','source'] as const).map(k => <label key={k}>{{external_id:'record id',name:'name',depends_on:'depends on (; separated)',source:'source'}[k]}<input required={k!=='depends_on'} value={form[k]} onChange={e=>setForm({...form,[k]:e.target.value})} /></label>)}
          <label>type<select value={form.record_type} onChange={e=>setForm({...form,record_type:e.target.value})}>{['supplier','material','bom','procurement','production','inspection','certificate','packing','transport','vessel','port_milestone','cutoff'].map(t=><option key={t}>{t}</option>)}</select></label>
          <label>duration days<input type="number" min="0" value={form.duration_days} onChange={e=>setForm({...form,duration_days:e.target.value})} /></label>
          <label className="span-two">planned start<input type="date" value={form.planned_start} onChange={e=>setForm({...form,planned_start:e.target.value})} /></label>
        </div>
        <button type="submit">Add record</button>
      </form>
      <div className="ops-card ops-form module-form">
        <h3>Schedule &amp; simulate</h3>
        <div className="form-grid">
          <label>planning date<input type="date" value={plan.planning_date} onChange={e=>setPlan({...plan,planning_date:e.target.value})} /></label>
          <label>deadline<input type="date" value={plan.deadline} onChange={e=>setPlan({...plan,deadline:e.target.value})} /></label>
        </div>
        <button type="button" onClick={calculate} disabled={!plan.deadline}>Calculate feasibility</button>
        <div className="form-grid">
          <label>record to shift<input value={plan.record_external_id} onChange={e=>setPlan({...plan,record_external_id:e.target.value})} /></label>
          <label>shift days<input type="number" value={plan.shift_days} onChange={e=>setPlan({...plan,shift_days:e.target.value})} /></label>
        </div>
        <button type="button" className="secondary" disabled={!plan.deadline || !plan.record_external_id} onClick={() => run(async () => setSimulation(await call(`/shipments/${shipmentId}/operations/simulate`, { method:'POST', body: JSON.stringify({ record_external_id: plan.record_external_id, shift_days: Number(plan.shift_days), planning_date: plan.planning_date, deadline: plan.deadline }) })))}>Simulate change</button>
        {simulation && <div className="ops-event-card"><p>Affected: {simulation.affected_external_ids.join(', ')}</p>
          <p className="muted">Before {simulation.before.status} → After {simulation.after.status}</p>
          <div className="form-actions">
            <button type="button" onClick={() => run(async () => { await call(`/shipments/${shipmentId}/operations/simulate/${simulation.simulation_id}/confirm`, {method:'POST'}); setSimulation(null); await calculate() })}>Confirm change</button>
            <button type="button" className="secondary" onClick={() => run(async () => { await call(`/shipments/${shipmentId}/operations/simulate/${simulation.simulation_id}/cancel`, {method:'POST'}); setSimulation(null) })}>Cancel</button>
          </div></div>}
      </div>
    </div>
    <div className="ops-grid">
      <EventsInbox events={events}
        onConfirm={id=>run(async()=>{ await call(`/shipments/${shipmentId}/operations/events/${id}/confirm`,{method:'POST'}); await refreshEvents(); if(plan.deadline) await calculate(); else await refreshGraph() })}
        onReject={id=>run(async()=>{ await call(`/shipments/${shipmentId}/operations/events/${id}/reject`,{method:'POST'}); await refreshEvents() })} />
      <EmailIngest result={emailResult} onAnalyze={f=>run(async()=>{
        const fd = new FormData(); fd.append('file', f)
        if(plan.planning_date) fd.append('planning_date', plan.planning_date)
        if(plan.deadline) fd.append('deadline', plan.deadline)
        const res = await fetch(`${base()}/shipments/${shipmentId}/operations/events/ingest-email`, { method:'POST', body: fd })
        if(!res.ok){ const d = await res.json().catch(()=>null); throw new Error(apiErrorMessage(d, res.status, 'Email ingest')) }
        const r = await res.json()
        const proposedChange = r.event.shift_days == null
          ? `proposed values ${JSON.stringify(r.event.new_values)}`
          : `shift ${r.event.shift_days} days`
        setEmailResult(`Analyzed: ${r.event.event_type} on ${r.event.record_external_id}, ${proposedChange}, from ${r.sender || 'unknown sender'} — pending your confirmation below.`)
        await refreshEvents()
      })} />
    </div>
    <div className="ops-card ops-form module-form">
      <h3>CSV import</h3>
      <p className="muted">The first non-empty row is treated as headers. Comma, semicolon, tab, and pipe separators are supported, including Excel sep= files; common headers such as ID, Type, and Name are recognized.</p>
      <label>CSV file<input type="file" accept=".csv,text/csv" onChange={async e=>{ const f=e.target.files?.[0]; if(f){ setCsvText(await f.text()); setCsvPreview(null) } }} /></label>
      <label>or paste CSV<textarea value={csvText} onChange={e=>{setCsvText(e.target.value); setCsvPreview(null)}} placeholder="Paste CSV rows: id, type, name, duration days, depends on, planned start, basis, source" /></label>
      <div className="form-actions">
        <button type="button" disabled={!csvText} onClick={()=>run(async()=>setCsvPreview(await call(`/shipments/${shipmentId}/operations/records/import-csv/preview`,{method:'POST',body:JSON.stringify({csv_text:csvText,source:'csv upload'})})))}>Preview CSV</button>
        {csvPreview && <button type="button" disabled={!csvPreview.valid} onClick={()=>run(async()=>{ await call(`/shipments/${shipmentId}/operations/records/import-csv`,{method:'POST',body:JSON.stringify({csv_text:csvText,source:'csv upload'})}); setCsvPreview(null); setCsvText(''); await refreshGraph() })}>Confirm import</button>}
      </div>
      {csvPreview && <CsvPreviewTable preview={csvPreview} />}
    </div>
    <OperationsSummary milestones={milestones} criticalPath={criticalPath} />
    {graph.nodes.length > 0 && <div className="flow-canvas" aria-label="Operational impact graph"><ReactFlowProvider><ReactFlow nodes={nodes} edges={edges} fitView onNodeClick={(_e,n)=>setSelected(n.id)}><Background color="#DCE4E5" gap={20} /><Controls/></ReactFlow></ReactFlowProvider></div>}
    {selected && <p className="selected-node" aria-live="polite">Selected: {selected}</p>}
  </section>
}
