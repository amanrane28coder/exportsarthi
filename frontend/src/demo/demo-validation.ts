import type { DemoCaseStudy } from './demo-types'

export type DemoValidationReport = {
  caseId: string
  valid: boolean
  errors: string[]
}

function hasCycle(nodes: string[], edges: Array<{ source: string; target: string }>): boolean {
  const adj = new Map<string, string[]>()
  for (const id of nodes) adj.set(id, [])
  for (const edge of edges) {
    adj.get(edge.source)?.push(edge.target)
  }

  const state = new Map<string, 'visiting' | 'visited'>()
  const dfs = (id: string): boolean => {
    const current = state.get(id)
    if (current === 'visiting') return true
    if (current === 'visited') return false
    state.set(id, 'visiting')
    for (const next of adj.get(id) ?? []) {
      if (dfs(next)) return true
    }
    state.set(id, 'visited')
    return false
  }

  return nodes.some((id) => dfs(id))
}

export function validateDemoCase(study: DemoCaseStudy): DemoValidationReport {
  const errors: string[] = []
  const docIds = new Set(study.documents.map((d) => d.id))
  const milestoneIds = new Set(study.milestones.map((m) => m.id))
  const graphNodeIds = new Set(study.impact_graph.nodes.map((n) => n.id))

  // 1. Synthetic identity & disclaimer checks
  if (!study.id.startsWith('ES-DEMO-')) {
    errors.push('Shipment ID must use ES-DEMO-* namespace.')
  }
  if (!study.shipment.seller_name?.includes('DEMO-IEC-')) {
    errors.push('Exporter must carry a DEMO-IEC-* synthetic identifier.')
  }
  for (const doc of study.documents) {
    if (doc.synthetic_notice !== 'SYNTHETIC DEMONSTRATION DATA — NOT A REAL TRADE DOCUMENT') {
      errors.push(`Document ${doc.id} missing synthetic demonstration banner.`)
    }
    if (!doc.preview_lines.some((line) => line.includes('SYNTHETIC DEMONSTRATION DATA'))) {
      errors.push(`Document ${doc.id} preview_lines missing synthetic notice.`)
    }
  }

  // 2. Supplier totals reconcile to expected shipment quantity
  const supplierSum = study.suppliers.reduce((sum, sup) => sum + sup.quantity, 0)
  if (supplierSum !== study.expectedTotals.supplierTotal) {
    errors.push(
      `Supplier sum (${supplierSum}) does not reconcile to expected ${study.expectedTotals.supplierTotal}.`,
    )
  }

  // 3. Commercial shipment value & currency coherence
  const contractValue = Number(study.shipment.contract_value)
  if (Math.abs(contractValue - study.expectedTotals.commercialValue) > 0.001) {
    errors.push(
      `Contract value (${contractValue}) does not match expected ${study.expectedTotals.commercialValue}.`,
    )
  }
  if (study.shipment.currency !== study.expectedTotals.currency) {
    errors.push('Shipment currency mismatch against expected currency.')
  }

  // 4. Obligations count (8-12), document references, and missing-doc honesty
  if (study.obligations.length < 8 || study.obligations.length > 12) {
    errors.push(`Obligation count ${study.obligations.length} outside required 8–12 range.`)
  }
  for (const obl of study.obligations) {
    const docId = obl.source?.document_id ?? obl.related_document
    if (!docId || !docIds.has(docId)) {
      errors.push(`Obligation ${obl.id} references unknown document ${String(docId)}.`)
    } else {
      const doc = study.documents.find((d) => d.id === docId)
      if (doc?.missing_evidence && obl.fulfilment_status === 'satisfied') {
        errors.push(`Obligation ${obl.id} linked to missing document ${docId} cannot be satisfied.`)
      }
    }
  }

  // 5. Missing documents must remain needs_review / unverifiable, never clean verified
  for (const doc of study.documents) {
    if (doc.missing_evidence && doc.processing_status === 'extracted') {
      errors.push(`Missing-evidence document ${doc.id} cannot report clean extracted status.`)
    }
  }

  // 6. Milestones chronological order & DAG acyclicity
  for (const ms of study.milestones) {
    if (ms.planned_start > ms.planned_end) {
      errors.push(`Milestone ${ms.id} has planned_start after planned_end.`)
    }
    for (const dep of ms.depends_on) {
      if (!milestoneIds.has(dep)) {
        errors.push(`Milestone ${ms.id} depends on unknown milestone ${dep}.`)
      }
    }
  }
  if (
    hasCycle(
      study.milestones.map((m) => m.id),
      study.milestones.flatMap((m) => m.depends_on.map((dep) => ({ source: dep, target: m.id }))),
    )
  ) {
    errors.push('Physical milestone dependency graph contains a cycle.')
  }

  // 7. Tithi simulated rule isolation
  if (study.tithi.official_rule_status !== 'UNVERIFIABLE — OFFICIAL SOURCE REVIEW REQUIRED') {
    errors.push('Official Tithi rule status must require official source review.')
  }
  if (study.tithi.simulated_rule.simulation_only !== true) {
    errors.push('Simulated Tithi rule must have simulation_only: true.')
  }
  if (!study.tithi.simulated_rule.rule_id.startsWith('DEMO-SIM-RULE-')) {
    errors.push('Simulated Tithi rule must use DEMO-SIM-RULE-* namespace.')
  }
  if (study.evaluation.verdict === 'ready_to_file') {
    errors.push('Seeded discrepancy case must not display false ready_to_file compliance verdict.')
  }

  // 8. Financial exposures currency & exact amount verification
  const pricedPrimary = study.exposures.find(
    (e) => e.category === 'PROJECTED_EXPOSURE' || e.category === 'CONDITIONAL_EXPOSURE' || e.category === 'CONFIRMED_EXPOSURE',
  )
  if (!pricedPrimary || Number(pricedPrimary.amount) !== study.expectedTotals.primaryExposureAmount) {
    errors.push('Primary financial exposure does not match documented formula result.')
  }
  if (pricedPrimary && pricedPrimary.currency !== study.expectedTotals.primaryExposureCurrency) {
    errors.push('Primary financial exposure currency mismatch.')
  }

  // 9. Impact graph edge integrity & acyclicity
  for (const edge of study.impact_graph.edges) {
    if (!graphNodeIds.has(edge.source)) {
      errors.push(`Impact graph edge ${edge.id} references missing source ${edge.source}.`)
    }
    if (!graphNodeIds.has(edge.target)) {
      errors.push(`Impact graph edge ${edge.id} references missing target ${edge.target}.`)
    }
  }
  if (hasCycle(Array.from(graphNodeIds), study.impact_graph.edges)) {
    errors.push('Shipment Impact Graph contains a cycle.')
  }

  return {
    caseId: study.id,
    valid: errors.length === 0,
    errors,
  }
}
