import { useState } from 'react'
import type { DemoCaseStudy } from '../demo/demo-types'

export function DemoReconciliationSection({ study }: { study: DemoCaseStudy }) {
  return (
    <section className="detail-panel" aria-label="Supplier reconciliation and discrepancies">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Cross-Document &amp; Supplier Reconciliation</p>
          <h2>Suppliers, lots &amp; seeded discrepancies</h2>
        </div>
        <span className="status-chip status-chip-proposed">{study.hsNotice}</span>
      </div>

      <div className="ops-grid">
        <div className="ops-card">
          <h3>Supplier / Lot Aggregation ({study.expectedTotals.supplierTotal.toLocaleString()} {study.expectedTotals.supplierUnit})</h3>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Supplier</th>
                  <th>Lot / Heat</th>
                  <th>Invoice</th>
                  <th>Quantity</th>
                  <th>Evidence</th>
                </tr>
              </thead>
              <tbody>
                {study.suppliers.map((sup) => (
                  <tr key={sup.id}>
                    <td>{sup.name}</td>
                    <td className="tabular-nums">{sup.lot_or_heat_ref ?? '—'}</td>
                    <td>{sup.invoice_number}</td>
                    <td className="tabular-nums">{sup.quantity.toLocaleString()} {sup.unit}</td>
                    <td>
                      <span className={`status-chip status-chip-${sup.evidence_status === 'verified' ? 'confirmed' : 'proposed'}`}>
                        {sup.evidence_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="ops-card">
          <h3>Detected Discrepancies &amp; Evidence Gaps</h3>
          {study.discrepancies.map((disc) => (
            <article key={disc.id} className={`discrepancy-box discrepancy-${disc.severity}`}>
              <div className="obligation-meta-top">
                <span className={`status-chip status-chip-${disc.severity === 'block' ? 'rejected' : 'proposed'}`}>
                  {disc.code}
                </span>
              </div>
              <strong>{disc.title}</strong>
              <dl className="drawer-facts">
                <div>
                  <dt>Expected</dt>
                  <dd>{disc.expected_value}</dd>
                </div>
                <div>
                  <dt>Actual</dt>
                  <dd>{disc.actual_value}</dd>
                </div>
                <div>
                  <dt>Difference</dt>
                  <dd>{disc.difference}</dd>
                </div>
                <div>
                  <dt>Source</dt>
                  <dd>{disc.source_document}</dd>
                </div>
              </dl>
              <p className="muted">{disc.implication}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}

export function DemoTimelineSection({ study }: { study: DemoCaseStudy }) {
  return (
    <section className="detail-panel" id="feasibility">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Promise-to-Physical Feasibility · Demo Planning Data</p>
          <h2>Connected fulfilment timeline ({study.milestones.length} milestones)</h2>
        </div>
        <span className={`verdict-badge verdict-${study.feasibility.status === 'infeasible' ? 'blocked' : 'warning'}`}>
          {study.feasibility.status.replaceAll('_', ' ').toUpperCase()}
        </span>
      </div>

      {study.feasibility.assumptions?.length ? (
        <ul className="extraction-warnings">
          {study.feasibility.assumptions.map((line) => (
            <li key={line} className="inline-warning">{line}</li>
          ))}
        </ul>
      ) : null}

      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Milestone</th>
              <th>Owner</th>
              <th>Planned Window</th>
              <th>Duration</th>
              <th>Slack</th>
              <th>Status</th>
              <th>Provenance</th>
              <th>Evidence</th>
            </tr>
          </thead>
          <tbody>
            {study.milestones.map((ms) => (
              <tr key={ms.id}>
                <td><strong>{ms.name}</strong></td>
                <td>{ms.owner}</td>
                <td className="tabular-nums">{ms.planned_start} → {ms.planned_end}</td>
                <td className="tabular-nums">{ms.duration_days}d</td>
                <td className="tabular-nums">{ms.slack_days}d</td>
                <td>
                  <span className={`status-chip status-chip-${ms.status === 'completed' ? 'confirmed' : ms.status === 'blocked' ? 'rejected' : 'proposed'}`}>
                    {ms.status.replaceAll('_', ' ')}
                  </span>
                </td>
                <td><span className="status-chip status-chip-neutral">{ms.provenance}</span></td>
                <td>{ms.evidence_reference}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

export function DemoTithiExposureSection({ study }: { study: DemoCaseStudy }) {
  const [replayRan, setReplayRan] = useState(false)
  const sim = study.tithi.simulated_rule

  return (
    <section className="detail-grid" aria-label="Tithi and Money-at-Risk demonstration">
      <article className="detail-panel" id="tithi">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Tithi — Statutory Rule Change Replay</p>
            <h2>Verified rules vs. isolated simulation</h2>
          </div>
          <span className="status-chip status-chip-proposed">OFFICIAL: UNVERIFIABLE</span>
        </div>

        <div className="discrepancy-box discrepancy-unverifiable">
          <strong>{study.tithi.official_rule_status}</strong>
          <p className="muted">{study.tithi.official_rule_note}</p>
        </div>

        <div className="amendment-card" style={{ marginTop: 12 }}>
          <div className="timeline-row">
            <strong>{sim.rule_id} · {sim.notification_reference}</strong>
            <span className="status-chip status-chip-rejected">{sim.disclaimer}</span>
          </div>
          <p className="muted">
            Jurisdiction: {sim.jurisdiction} · Destination: {sim.destination} · Effective from: {sim.effective_from}
          </p>
          <p>{sim.shipment_impact}</p>
          <button type="button" onClick={() => setReplayRan(true)}>
            {replayRan
              ? `Replayed ${sim.replay_comparison.from_date} → ${sim.replay_comparison.to_date}`
              : `Run simulated date replay (${sim.replay_comparison.from_date} → ${sim.replay_comparison.to_date})`}
          </button>
          {replayRan && (
            <div className="replay-result" aria-live="polite">
              <p>
                <strong>Simulation Result ({sim.disclaimer}):</strong>{' '}
                {sim.replay_comparison.changes[0]?.status_before} →{' '}
                {sim.replay_comparison.changes[0]?.status_after}
              </p>
              <small className="muted">
                Real compliance verdict remains governed strictly by authoritative evidence, never by simulated rules.
              </small>
            </div>
          )}
        </div>
      </article>

      <article className="detail-panel" id="exposure">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Money-at-Risk Ledger</p>
            <h2>Financial exposure breakdown</h2>
          </div>
          <span className="count-badge tabular-nums">{study.shipment.currency} primary · No currency mixing</span>
        </div>

        <div className="exposure-buckets">
          {study.exposures.map((exp) => (
            <div className="exposure-card" key={exp.id}>
              <div className="exposure-row">
                <span className={`status-chip ${exp.category === 'UNPRICED_RISK' || exp.category === 'UNVERIFIED_INCENTIVE' ? 'status-chip-proposed' : 'status-chip-rejected'}`}>
                  {exp.category.replaceAll('_', ' ')}
                </span>
                <span className="tabular-nums exposure-amount">
                  {exp.currency} {exp.amount ?? 'Unpriced'}
                </span>
              </div>
              <strong>{exp.display_label}</strong>
              <p className="muted">{exp.note}</p>
              <details className="details-disclosure">
                <summary>Calculation formula &amp; source clause</summary>
                <p>{exp.formula}</p>
                <small className="muted">Source: {exp.source_clause} · {exp.calculation_provenance}</small>
              </details>
            </div>
          ))}
        </div>
      </article>
    </section>
  )
}
