// @vitest-environment jsdom
/// <reference types="node" />

import { existsSync } from 'node:fs'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { DEMO_CASES, apparelUaeCase, engineeringGermanyCase, spicesUaeCase } from './cases'
import { toShipmentWorkspace } from './demo-types'
import { validateDemoCase } from './demo-validation'

describe('ExportSarthi synthetic demonstration cases', () => {
  it('passes all cross-feature validation invariants across all three cases', () => {
    expect(DEMO_CASES).toHaveLength(3)
    for (const study of DEMO_CASES) {
      const report = validateDemoCase(study)
      expect(report.errors, `Validation errors in ${study.id}`).toEqual([])
      expect(report.valid).toBe(true)

      const workspace = toShipmentWorkspace(study)
      expect(workspace.shipment.id).toBe(study.id)
      expect(workspace.obligations.length).toBeGreaterThanOrEqual(8)
      expect(workspace.obligations.length).toBeLessThanOrEqual(12)
      expect(workspace.impact_graph.nodes.length).toBeGreaterThanOrEqual(10)
      expect(workspace.impact_graph.edges.length).toBeGreaterThanOrEqual(10)
    }
  })

  it('verifies Case 01 (Meridian Apparel Works) arithmetic, amendment, and packing discrepancy', () => {
    expect(apparelUaeCase.suppliers.reduce((s, x) => s + x.quantity, 0)).toBe(5200)
    expect(Number(apparelUaeCase.shipment.contract_value)).toBe(21840)
    expect(apparelUaeCase.expectedTotals.packingDeclaredUnits).toBe(5100)
    expect(apparelUaeCase.expectedTotals.packingExpectedUnits).toBe(5200)
    expect(apparelUaeCase.discrepancies[0].code).toBe('QUANTITY MISMATCH')
    expect(apparelUaeCase.exposures[0].amount).toBe('218.40')
    expect(apparelUaeCase.exposures[0].max_cap_amount).toBe('1092.00')
    expect(apparelUaeCase.evaluation.verdict).toBe('not_ready')
  })

  it('verifies Case 02 (Western Precision Components) heat MTC gap and EUR 300 conditional exposure', () => {
    expect(engineeringGermanyCase.suppliers.reduce((s, x) => s + x.quantity, 0)).toBe(1200)
    expect(Number(engineeringGermanyCase.shipment.contract_value)).toBe(57600)
    expect(engineeringGermanyCase.shipment.currency).toBe('EUR')
    expect(engineeringGermanyCase.discrepancies[0].code).toBe('MISSING DOCUMENTARY EVIDENCE')
    expect(engineeringGermanyCase.exposures[0].amount).toBe('300.00')
    expect(engineeringGermanyCase.exposures[0].currency).toBe('EUR')
    expect(engineeringGermanyCase.evaluation.verdict).toBe('not_ready')
  })

  it('verifies Case 03 (Saffron Coast Spices) lot traceability and USD 960 conditional deduction ceiling', () => {
    expect(spicesUaeCase.suppliers.reduce((s, x) => s + x.quantity, 0)).toBe(50000)
    expect(Number(spicesUaeCase.shipment.contract_value)).toBe(120000)
    expect(spicesUaeCase.exposures[0].amount).toBe('960.00')
    expect(spicesUaeCase.exposures[0].display_label).toContain('CONDITIONAL EXPOSURE IF TEST CONFIRMS NON-CONFORMANCE')
    expect(spicesUaeCase.evaluation.verdict).toBe('needs_review')
  })

  it('ensures every referenced public demo document fixture exists on disk', () => {
    const publicRoot = path.resolve(process.cwd(), 'public')
    for (const study of DEMO_CASES) {
      for (const doc of study.documents) {
        if (doc.public_path) {
          const fullPath = path.join(publicRoot, doc.public_path.replace(/^\//, ''))
          expect(existsSync(fullPath), `Missing fixture file: ${fullPath}`).toBe(true)
        }
      }
    }
  })
})
