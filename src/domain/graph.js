export function buildImpactGraph(shipment, documents, obligations, dependencies, exposures, evaluation) {
  const nodes = [
    { id: `shipment:${shipment.id}`, kind: "obligation", label: shipment.shipment_reference, status: evaluation?.final_verdict || "draft", data: { shipment_id: shipment.id } }
  ];
  const edges = [];

  for (const document of documents) {
    nodes.push({ id: `document:${document.id}`, kind: "document", label: document.filename, status: document.processing_status, data: document });
    edges.push({ source: `document:${document.id}`, target: `shipment:${shipment.id}`, kind: "supports" });
  }
  for (const obligation of obligations) {
    nodes.push({ id: `obligation:${obligation.id}`, kind: "obligation", label: obligation.requirement, status: obligation.fulfilment_status, data: obligation });
    edges.push({ source: `obligation:${obligation.id}`, target: `shipment:${shipment.id}`, kind: "affects" });
  }
  for (const dependency of dependencies) {
    nodes.push({ id: `dependency:${dependency.id}`, kind: "production_task", label: dependency.dependency_type, status: dependency.status, data: dependency });
    edges.push({ source: `dependency:${dependency.source_node}`, target: `dependency:${dependency.target_node}`, kind: dependency.dependency_type, active: true });
  }
  for (const exposure of exposures) {
    nodes.push({ id: `exposure:${exposure.id}`, kind: "financial_exposure", label: `${exposure.currency} ${exposure.amount}`, status: exposure.verification_status, data: exposure });
  }
  return { shipment_id: shipment.id, nodes, edges };
}
