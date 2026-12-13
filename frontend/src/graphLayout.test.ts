import { describe, expect, it } from 'vitest'
import { layoutGraphPositions } from './graphLayout'

describe('layoutGraphPositions', () => {
  it('places dependencies in later columns and separates siblings vertically', () => {
    const positions = layoutGraphPositions(
      [{ id: 'supplier' }, { id: 'production' }, { id: 'material' }, { id: 'packing' }, { id: 'note' }],
      [
        { source: 'supplier', target: 'production' },
        { source: 'supplier', target: 'material' },
        { source: 'production', target: 'packing' },
      ],
    )

    expect(positions.get('supplier')?.x).toBeLessThan(positions.get('production')?.x ?? 0)
    expect(positions.get('production')?.x).toBeLessThan(positions.get('packing')?.x ?? 0)
    expect(positions.get('production')?.y).not.toBe(positions.get('material')?.y)
    expect(positions.get('supplier')?.x).toBe(positions.get('note')?.x)
  })
})
