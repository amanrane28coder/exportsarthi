import { useState } from 'react'
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  type Edge,
  type Node,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import type { ImpactGraph } from './api/client'

function makeFlowNodes(graph: ImpactGraph): Node[] {
  return graph.nodes.map((node, index) => ({
    id: node.id,
    position: { x: (index % 3) * 240, y: Math.floor(index / 3) * 130 },
    data: { label: `${node.label}\n${node.status}` },
    style: { width: 200, whiteSpace: 'pre-wrap', borderColor: '#147a67' },
  }))
}

function makeFlowEdges(graph: ImpactGraph): Edge[] {
  return graph.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    label: edge.relationship,
  }))
}

export default function ImpactGraphPanel({ graph }: { graph: ImpactGraph }) {
  const [selectedNode, setSelectedNode] = useState<string | null>(null)
  const node = graph.nodes.find((item) => item.id === selectedNode)

  return (
    <section className="detail-panel" id="impact">
      <p className="eyebrow">Shipment Impact Graph</p>
      <h2>Shipment dependencies</h2>
      {graph.nodes.length ? (
        <>
          <p className="muted">{graph.nodes.length} node(s) · {graph.edges.length} edge(s). Drag nodes or use the controls to explore backend dependencies.</p>
          <div className="flow-canvas" aria-label="Interactive shipment impact graph">
            <ReactFlowProvider>
              <ReactFlow
                nodes={makeFlowNodes(graph)}
                edges={makeFlowEdges(graph)}
                fitView
                nodesDraggable
                onNodeClick={(_event, selected) => setSelectedNode(selected.id)}
              >
                <Background />
                <MiniMap />
                <Controls />
              </ReactFlow>
            </ReactFlowProvider>
          </div>
          {node && <p className="selected-node" aria-live="polite"><strong>{node.label}</strong> · {node.type} · {node.status}</p>}
        </>
      ) : <p className="muted">The backend has not returned impact graph nodes for this shipment.</p>}
    </section>
  )
}
