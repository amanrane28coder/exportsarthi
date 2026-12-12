export type LayoutNode = { id: string }
export type LayoutEdge = { source: string; target: string }
export type GraphPosition = { x: number; y: number }

export function layoutGraphPositions(
  nodes: LayoutNode[],
  edges: LayoutEdge[],
): Map<string, GraphPosition> {
  const nodeIds = new Set(nodes.map((node) => node.id))
  const incoming = new Map(nodes.map((node) => [node.id, 0]))
  const outgoing = new Map(nodes.map((node) => [node.id, [] as string[]]))

  for (const edge of edges) {
    if (!nodeIds.has(edge.source) || !nodeIds.has(edge.target)) continue
    outgoing.get(edge.source)?.push(edge.target)
    incoming.set(edge.target, (incoming.get(edge.target) ?? 0) + 1)
  }

  const depth = new Map(nodes.map((node) => [node.id, 0]))
  const queue = nodes
    .filter((node) => incoming.get(node.id) === 0)
    .map((node) => node.id)
  let cursor = 0

  while (cursor < queue.length) {
    const source = queue[cursor]
    cursor += 1
    for (const target of outgoing.get(source) ?? []) {
      depth.set(target, Math.max(depth.get(target) ?? 0, (depth.get(source) ?? 0) + 1))
      const remainingIncoming = (incoming.get(target) ?? 1) - 1
      incoming.set(target, remainingIncoming)
      if (remainingIncoming === 0) queue.push(target)
    }
  }

  const layers = new Map<number, string[]>()
  for (const node of nodes) {
    const layer = depth.get(node.id) ?? 0
    const layerNodes = layers.get(layer) ?? []
    layerNodes.push(node.id)
    layers.set(layer, layerNodes)
  }

  const positions = new Map<string, GraphPosition>()
  for (const [layer, layerNodes] of layers) {
    layerNodes.forEach((id, index) => {
      positions.set(id, {
        x: layer * 300,
        y: (index - (layerNodes.length - 1) / 2) * 170,
      })
    })
  }
  return positions
}
