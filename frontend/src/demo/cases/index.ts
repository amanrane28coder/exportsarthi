import type { DemoCaseId, DemoCaseStudy } from '../demo-types'
import { apparelUaeCase } from './apparel-uae'
import { engineeringGermanyCase } from './engineering-germany'
import { spicesUaeCase } from './spices-uae'

export const DEMO_CASES: DemoCaseStudy[] = [
  apparelUaeCase,
  engineeringGermanyCase,
  spicesUaeCase,
]

export function getDemoCase(id: DemoCaseId): DemoCaseStudy {
  return DEMO_CASES.find((item) => item.id === id) ?? apparelUaeCase
}

export { apparelUaeCase, engineeringGermanyCase, spicesUaeCase }
