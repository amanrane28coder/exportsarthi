import { useState } from 'react'
import { Background, Controls, ReactFlow, ReactFlowProvider, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'

export type OpsMilestone = { external_id: string; record_type: string; name: string; earliest_finish?: string | null; latest_finish?: string | null; slack_days?: number | null; status: string; provenance: string }
export type OpsGraph = { nodes: Array<{id:string;type:string;label:string;status:string}>; edges: Array<{id:string;source:string;target:string;relationship:string}> }

export function OperationsSummary({ milestones, criticalPath }: { milestones: OpsMilestone[]; criticalPath: string[] }) {
  return <div><p>Critical path: {criticalPath.join(' → ') || 'unverifiable'}</p>
    <table><thead><tr><th>Record</th><th>Type</th><th>Finish</th><th>Slack</th><th>Status</th><th>Provenance</th></tr></thead>
    <tbody>{milestones.map(m => <tr key={m.external_id}><td>{m.name}</td><td>{m.record_type}</td><td>{m.earliest_finish ?? '—'}</td><td>{m.slack_days ?? '—'}</td><td>{m.status}</td><td>{m.provenance}</td></tr>)}</tbody></table></div>
}

const base = () => (import.meta.env.VITE_API_BASE_URL as string | undefined) || 'http://localhost:8000/api/v1'
async function call(path: string, init?: RequestInit) {
  const res = await fetch(`${base()}${path}`, { headers: { 'Content-Type': 'application/json' }, ...init })
  if (!res.ok) throw new Error(`Operations API ${res.status}`)
  return res.json()
}

export default function OperationsPanel({ shipmentId }: { shipmentId: string }) {
  const [milestones, setMilestones] = useState<OpsMilestone[]>([])
  const [criticalPath, setCriticalPath] = useState<string[]>([])
  const [graph, setGraph] = useState<OpsGraph>({ nodes: [], edges: [] })
  const [simulation, setSimulation] = useState<any>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [form, setForm] = useState({ external_id: '', record_type: 'procurement', name: '', duration_days: '1', depends_on: '', planned_start: '', source: 'user input' })
  const [plan, setPlan] = useState(() => ({ planning_date: new Date().toISOString().slice(0,10), deadline: '', shift_days: '4', record_external_id: '' }))
  const run = async (fn: () => Promise<void>) => { try { setError(''); await fn() } catch (e) { setError(e instanceof Error ? e.message : 'Operations failed') } }
  const refreshGraph = async () => setGraph(await call(`/shipments/${shipmentId}/operations/graph`))
  const calculate = () => run(async () => {
    const r = await call(`/shipments/${shipmentId}/operations/feasibility/calculate`, { method: 'POST', body: JSON.stringify({ planning_date: plan.planning_date, deadline: plan.deadline }) })
    setMilestones(r.milestones); setCriticalPath(r.critical_path); await refreshGraph()
  })
  const nodes: Node[] = graph.nodes.map((n, i) => ({ id: n.id, position: { x: (i % 4) * 220, y: Math.floor(i / 4) * 120 }, data: { label: `${n.label}\n${n.type} · ${n.status}` }, style: { width: 190, whiteSpace: 'pre-wrap' } }))
  const edges: Edge[] = graph.edges.map(e => ({ id: e.id, source: e.source, target: e.target, label: e.relationship }))
  return <section className="detail-panel" id="operations">
    <p className="eyebrow">Workstream 2 · Operational Intelligence</p><h2>Feasibility & Impact Graph</h2>
    {error && <p role="alert">{error}</p>}
    <form onSubmit={e => { e.preventDefault(); run(async () => { await call(`/shipments/${shipmentId}/operations/records`, { method: 'POST', body: JSON.stringify({ ...form, duration_days: Number(form.duration_days), depends_on: form.depends_on.split(';').map(x=>x.trim()).filter(Boolean), planned_start: form.planned_start || null }) }); await refreshGraph() }) }}>
      <h3>Add operational record</h3>
      {(['external_id','name','depends_on','source'] as const).map(k => <label key={k}>{k}<input required={k!=='depends_on'} value={form[k]} onChange={e=>setForm({...form,[k]:e.target.value})} /></label>)}
      <label>type<select value={form.record_type} onChange={e=>setForm({...form,record_type:e.target.value})}>{['supplier','material','bom','procurement','production','inspection','certificate','packing','transport','vessel','port_milestone','cutoff'].map(t=><option key={t}>{t}</option>)}</select></label>
      <label>duration days<input type="number" min="0" value={form.duration_days} onChange={e=>setForm({...form,duration_days:e.target.value})} /></label>
      <label>planned start<input type="date" value={form.planned_start} onChange={e=>setForm({...form,planned_start:e.target.value})} /></label>
      <button type="submit">Add record</button>
    </form>
    <div><h3>Schedule & simulate</h3>
      <label>planning date<input type="date" value={plan.planning_date} onChange={e=>setPlan({...plan,planning_date:e.target.value})} /></label>
      <label>deadline<input type="date" value={plan.deadline} onChange={e=>setPlan({...plan,deadline:e.target.value})} /></label>
      <button onClick={calculate} disabled={!plan.deadline}>Calculate feasibility</button>
      <label>record to shift<input value={plan.record_external_id} onChange={e=>setPlan({...plan,record_external_id:e.target.value})} /></label>
      <label>shift days<input type="number" value={plan.shift_days} onChange={e=>setPlan({...plan,shift_days:e.target.value})} /></label>
      <button disabled={!plan.deadline || !plan.record_external_id} onClick={() => run(async () => setSimulation(await call(`/shipments/${shipmentId}/operations/simulate`, { method:'POST', body: JSON.stringify({ record_external_id: plan.record_external_id, shift_days: Number(plan.shift_days), planning_date: plan.planning_date, deadline: plan.deadline }) })))}>Simulate change</button>
      {simulation && <div><p>Affected: {simulation.affected_external_ids.join(', ')}</p>
        <p>Before {simulation.before.status} → After {simulation.after.status}</p>
        <button onClick={() => run(async () => { await call(`/shipments/${shipmentId}/operations/simulate/${simulation.simulation_id}/confirm`, {method:'POST'}); setSimulation(null); await calculate() })}>Confirm change</button>
        <button onClick={() => run(async () => { await call(`/shipments/${shipmentId}/operations/simulate/${simulation.simulation_id}/cancel`, {method:'POST'}); setSimulation(null) })}>Cancel</button></div>}
    </div>
    <OperationsSummary milestones={milestones} criticalPath={criticalPath} />
    {graph.nodes.length > 0 && <div className="flow-canvas" aria-label="Operational impact graph"><ReactFlowProvider><ReactFlow nodes={nodes} edges={edges} fitView onNodeClick={(_e,n)=>setSelected(n.id)}><Background/><Controls/></ReactFlow></ReactFlowProvider></div>}
    {selected && <p aria-live="polite">Selected: {selected}</p>}
  </section>
}
