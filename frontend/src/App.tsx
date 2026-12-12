import { useQuery } from '@tanstack/react-query'
import { api } from './api/client'

const modules = [
  { id: 'vachan', label: 'Vachan' },
  { id: 'amendments', label: 'Amendments' },
  { id: 'feasibility', label: 'Feasibility' },
  { id: 'tithi', label: 'Tithi' },
  { id: 'exposure', label: 'Exposure' },
  { id: 'impact', label: 'Impact Graph' },
]

function App() {
  const health = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    retry: false,
  })

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Shipment workspace navigation">
        <div className="brand">
          <strong>ExportSarthi</strong>
          <span>Fulfilment intelligence</span>
        </div>
        <nav>
          <a href="#overview" className="nav-link active">
            <span>Overview</span>
          </a>
          {modules.map((module) => (
            <a className="nav-link" href={`#${module.id}`} key={module.id}>
              <span>{module.label}</span>
            </a>
          ))}
          <a className="nav-link" href="#final">
            <span>Final readiness</span>
          </a>
        </nav>
      </aside>

      <main>
        <header className="topbar">
          <div>
            <p className="eyebrow">Shipment workspace</p>
            <h1>ExportSarthi</h1>
          </div>
          <div
            className={`api-status ${health.isError ? 'offline' : health.isSuccess ? 'connected' : 'pending'}`}
            role="status"
          >
            <span aria-hidden="true" />
            {health.isLoading
              ? 'Checking API'
              : health.isError
                ? 'API offline'
                : 'API connected'}
          </div>
        </header>

        <section className="readiness" id="overview">
          <div>
            <p className="eyebrow">Readiness spine</p>
            <h2>Is this shipment ready to file?</h2>
            <p className="muted">
              No shipment is selected. The workspace will aggregate backend blockers,
              warnings and unverifiable evidence across all six modules.
            </p>
          </div>
          <div className="readiness-state">
            <span>NEEDS SHIPMENT</span>
            <strong>Not evaluated</strong>
          </div>
        </section>

        {health.isError && (
          <div className="notice" role="alert">
            <strong>Backend unavailable</strong>
            <span>
              Start FastAPI or set VITE_API_BASE_URL. No readiness verdict or
              shipment decisions are being simulated in this screen.
            </span>
          </div>
        )}

        <section className="module-grid" aria-label="Connected modules">
          {modules.map((module, index) => (
            <article className="module-card" id={module.id} key={module.id}>
              <span className="module-index">{String(index + 1).padStart(2, '0')}</span>
              <div>
                <p className="eyebrow">Module</p>
                <h3>{module.label}</h3>
                <p>Waiting for a selected shipment and backend workspace payload.</p>
              </div>
            </article>
          ))}
        </section>

        <section className="final-panel" id="final">
          <p className="eyebrow">Final readiness</p>
          <h2>Awaiting evaluation</h2>
          <p className="muted">Create or open a shipment to run the canonical evaluation.</p>
        </section>
      </main>
    </div>
  )
}

export default App
