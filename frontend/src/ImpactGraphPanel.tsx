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
import { layoutGraphPositions } from './graphLayout'

function statusAccent(status: string) {
  const normalized = status.toLowerCase()
  if (normalized.includes('block') || normalized.includes('infeasible') || normalized.includes('unsatisfied')) {
    return '#DC4C45'
  }
  if (normalized.includes('ready') || normalized.includes('satisfied') || normalized.includes('feasible') || normalized.includes('confirmed')) {
    return '#32846C'
  }
  if (normalized.includes('unverifiable') || normalized.includes('proposed') || normalized.includes('risk') || normalized.includes('review')) {
    return '#D99A43'
  }
  return '#0A5264'
}

function makeFlowNodes(graph: ImpactGraph): Node[] {
  const positions = layoutGraphPositions(graph.nodes, graph.edges)
  return graph.nodes.map((node) => {
    const accent = statusAccent(node.status)
    return {
      id: node.id,
      position: positions.get(node.id) ?? { x: 0, y: 0 },
      data: { label: `${node.label}\n${node.type} · ${node.status}` },
      style: {
        width: 215,
        whiteSpace: 'pre-wrap',
        border: `2px solid ${accent}`,
        borderRadius: 8,
        background: '#FFFFFF',
        color: '#142E3A',
        padding: '10px 12px',
        boxShadow: '0 2px 6px rgba(6, 43, 59, 0.06)',
      },
    }
  })
}

function makeFlowEdges(graph: ImpactGraph): Edge[] {
  return graph.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    label: edge.relationship,
    style: { stroke: '#315B6B', strokeWidth: 1.5 },
    labelStyle: { fill: '#142E3A', fontSize: 11, fontWeight: 600 },
  }))
}

export default function ImpactGraphPanel({ graph }: { graph: ImpactGraph }) {
  const [selectedNode, setSelectedNode] = useState<string | null>(null)
  const node = graph.nodes.find((item) => item.id === selectedNode)

  return (
    <section className="detail-panel" id="impact">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Shipment Impact Graph</p>
          <h2>Shipment dependencies</h2>
        </div>
        <span className="count-badge tabular-nums">
          {graph.nodes.length} node(s) · {graph.edges.length} edge(s)
        </span>
      </div>

      {graph.nodes.length ? (
        <>
          <p className="muted">
            Nodes and edges reflect canonical backend shipment records. Drag nodes or click any node to inspect its status.
          </p>
          <div className="flow-canvas" aria-label="Interactive shipment impact graph">
            <ReactFlowProvider>
              <ReactFlow
                nodes={makeFlowNodes(graph)}
                edges={makeFlowEdges(graph)}
                fitView
                nodesDraggable
                onNodeClick={(_event, selected) => setSelectedNode(selected.id)}
              >
                <Background color="#DCE4E5" gap={20} />
                <MiniMap nodeStrokeColor="#073F4B" nodeColor="#F1F4F3" />
                <Controls />
              </ReactFlow>
            </ReactFlowProvider>
          </div>
          {node && (
            <p className="selected-node" aria-live="polite">
              <strong>{node.label}</strong> · {node.type} · {node.status}
            </p>
          )}
        </>
      ) : (
        <p className="muted">
          The backend has not returned impact graph nodes for this shipment.
        </p>
      )}
    </section>
  )
}
