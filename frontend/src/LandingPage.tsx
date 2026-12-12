import './LandingPage.css'

type LandingPageProps = {
  onOpenWorkspace: () => void
}

const modules = [
  {
    number: '01',
    name: 'Vachan',
    title: 'Buyer obligations',
    description: 'Turn buyer instructions into dated, testable requirements linked to their source.',
  },
  {
    number: '02',
    name: 'Amendment Intelligence',
    title: 'What changed—and what is binding?',
    description: 'Keep the version chain visible and send ambiguous supersession to human review.',
  },
  {
    number: '03',
    name: 'Promise-to-Physical',
    title: 'Promises against the plan',
    description: 'Connect procurement, production, testing and logistics to user-provided deadlines.',
  },
  {
    number: '04',
    name: 'Tithi',
    title: 'Rules on the right date',
    description: 'Replay source-tracked statutory findings against explicit event dates.',
  },
  {
    number: '05',
    name: 'Money-at-Risk',
    title: 'Exposure with its working',
    description: 'Separate priced clauses from unpriced risks and unverified incentives.',
  },
  {
    number: '06',
    name: 'Shipment Impact Graph',
    title: 'See what depends on what',
    description: 'Trace real relationships between evidence, obligations, milestones and findings.',
  },
]

function BrandMark() {
  return (
    <svg aria-hidden="true" className="brand-mark" viewBox="0 0 36 36" fill="none">
      <path d="M5 25.5 18 5l13 20.5H5Z" stroke="currentColor" strokeWidth="2" />
      <path d="M10 25.5 18 13l8 12.5M18 13v17" stroke="currentColor" strokeWidth="2" />
      <path d="M5 30h26" stroke="currentColor" strokeWidth="2" />
    </svg>
  )
}

function HeroIllustration() {
  return (
    <div className="hero-art">
      <svg
        className="hero-map"
        viewBox="0 0 780 600"
        role="img"
        aria-labelledby="hero-art-title hero-art-description"
      >
        <title id="hero-art-title">A shipment route connecting evidence to the port</title>
        <desc id="hero-art-description">
          An original illustration of a cargo vessel, a route across a chart, and linked
          shipment records. The interface cards are illustrative, not live shipment data.
        </desc>
        <defs>
          <pattern id="chart-grid" width="36" height="36" patternUnits="userSpaceOnUse">
            <path d="M36 0H0v36" fill="none" stroke="#68827d" strokeOpacity=".16" />
          </pattern>
          <linearGradient id="sea" x1="120" y1="348" x2="683" y2="572" gradientUnits="userSpaceOnUse">
            <stop stopColor="#173d42" />
            <stop offset="1" stopColor="#0d282f" />
          </linearGradient>
          <linearGradient id="sail" x1="261" y1="350" x2="495" y2="481" gradientUnits="userSpaceOnUse">
            <stop stopColor="#f4bc67" />
            <stop offset="1" stopColor="#d78a42" />
          </linearGradient>
          <filter id="card-shadow" x="0" y="0" width="1" height="1" colorInterpolationFilters="sRGB">
            <feGaussianBlur in="SourceAlpha" stdDeviation="9" />
            <feOffset dy="7" />
            <feComponentTransfer>
              <feFuncA type="linear" slope=".14" />
            </feComponentTransfer>
            <feMerge>
              <feMergeNode />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>
        <rect x="14" y="14" width="752" height="572" rx="26" fill="#e8e4d8" />
        <rect x="14" y="14" width="752" height="572" rx="26" fill="url(#chart-grid)" />
        <path
          d="M37 316c79-61 99-37 148-94 36-42 75-51 108-22 25 22 17 42 46 49 26 6 42-16 67-8 29 9 20 40 56 50 30 8 51-12 73-3 40 16 32 57 74 66 40 9 73-15 119 11v209H37V316Z"
          fill="#d4d7c8"
        />
        <path
          d="M37 316c79-61 99-37 148-94 36-42 75-51 108-22 25 22 17 42 46 49 26 6 42-16 67-8 29 9 20 40 56 50 30 8 51-12 73-3 40 16 32 57 74 66 40 9 73-15 119 11"
          fill="none"
          stroke="#86978a"
          strokeOpacity=".55"
          strokeWidth="2"
        />
        <path
          d="M37 350c93-37 123-15 193-53 40-22 63-24 88-3m205-4c28 17 56 14 81 30 38 24 61 19 125 15"
          fill="none"
          stroke="#86978a"
          strokeOpacity=".38"
          strokeDasharray="4 8"
        />
        <path d="M82 480c90-88 133-88 207-65 81 25 94-49 163-47 57 2 76 56 150 45 45-7 60-29 102-23" fill="none" stroke="#d78a42" strokeWidth="2" strokeDasharray="5 8" />
        <path d="M82 480c90-88 133-88 207-65 81 25 94-49 163-47 57 2 76 56 150 45" fill="none" stroke="#d78a42" strokeOpacity=".28" strokeWidth="9" />
        <circle cx="82" cy="480" r="7" fill="#d78a42" />
        <circle cx="602" cy="413" r="8" fill="#e9a953" stroke="#fff9ec" strokeWidth="4" />
        <text x="54" y="510" fill="#526660" fontSize="11" fontWeight="700" letterSpacing="2">ORIGIN</text>
        <text x="568" y="443" fill="#526660" fontSize="11" fontWeight="700" letterSpacing="2">PORT</text>
        <path d="M122 114h536" stroke="#758982" strokeOpacity=".25" />
        <path d="M122 124h162" stroke="#758982" strokeOpacity=".18" />
        <circle cx="699" cy="67" r="25" fill="#f3efe4" stroke="#9eaa99" />
        <path d="M699 49v36m-18-18h36m-30-13 25 25m0-25-25 25" stroke="#70847b" strokeOpacity=".55" />
        <text x="694" y="40" fill="#526660" fontSize="9" fontWeight="700">N</text>
        <rect x="111" y="346" width="559" height="213" rx="18" fill="url(#sea)" />
        <path d="M111 375c59-19 108-8 158 0 54 9 93-15 153-8 70 8 116 32 248 4v188H111V375Z" fill="#17434a" />
        <path d="M111 398c55-14 102 3 154 3 55 0 104-20 164-12 79 10 119 21 241 6" fill="none" stroke="#78a29a" strokeOpacity=".3" />
        <path d="M111 433c60-16 110 7 172 2 49-4 93-19 148-11 71 11 121 18 239 4" fill="none" stroke="#78a29a" strokeOpacity=".24" />
        <path d="M111 475c53-13 108 7 167 1 57-5 94-13 147-7 80 10 127 17 245 3" fill="none" stroke="#78a29a" strokeOpacity=".2" />
        <path d="M111 518c63-12 112 5 169 1 61-5 93-10 153-3 73 9 121 10 237 0" fill="none" stroke="#78a29a" strokeOpacity=".16" />
        <path d="M212 405h337l-38 70H261l-49-70Z" fill="#102c32" />
        <path d="M226 409h304l-29 52H267l-41-52Z" fill="#f1ead8" />
        <path d="M261 390h65v20h-65z" fill="#d78a42" />
        <path d="M326 390h65v20h-65z" fill="#e9bd73" />
        <path d="M391 390h65v20h-65z" fill="#d78a42" />
        <path d="M456 390h63v20h-63z" fill="#71877a" />
        <path d="M275 369h64v21h-64z" fill="#71877a" />
        <path d="M339 369h64v21h-64z" fill="#d78a42" />
        <path d="M403 369h64v21h-64z" fill="#e9bd73" />
        <path d="M467 369h47v21h-47z" fill="#71877a" />
        <path d="M246 352h258v16H246z" fill="#f1ead8" />
        <path d="M274 336h31v16h-31zm39 0h31v16h-31zm39 0h31v16h-31zm39 0h31v16h-31zm39 0h31v16h-31zm39 0h31v16h-31z" fill="#d78a42" />
        <path d="M537 409h18v38h-18z" fill="#f1ead8" />
        <path d="M542 400h8v9h-8z" fill="#d78a42" />
        <path d="m193 405 17-11v11" fill="#d78a42" />
        <path d="M218 480h344" stroke="#e9a953" strokeOpacity=".4" strokeDasharray="2 8" />
        <g filter="url(#card-shadow)">
          <rect x="37" y="55" width="211" height="81" rx="12" fill="#fffdf7" />
          <circle cx="61" cy="80" r="7" fill="#6a927f" />
          <text x="78" y="83" fill="#6f7a6e" fontSize="9" fontWeight="700" letterSpacing="1.5">SOURCE EVIDENCE</text>
          <path d="M55 101h164M55 113h122" stroke="#d8d8ca" strokeWidth="4" strokeLinecap="round" />
        </g>
        <g filter="url(#card-shadow)">
          <rect x="511" y="157" width="218" height="83" rx="12" fill="#fffdf7" />
          <path d="M530 183h15v15h-15z" fill="#e9bd73" />
          <path d="M534 190h7m-3.5-3.5v7" stroke="#755536" strokeWidth="1.5" />
          <text x="556" y="186" fill="#6f7a6e" fontSize="9" fontWeight="700" letterSpacing="1.3">BUYER REQUIREMENTS</text>
          <path d="M530 211h170M530 222h122" stroke="#d8d8ca" strokeWidth="4" strokeLinecap="round" />
        </g>
        <g filter="url(#card-shadow)">
          <rect x="442" y="271" width="229" height="61" rx="12" fill="#fffdf7" />
          <path d="m460 302 7 7 13-16" fill="none" stroke="#6a927f" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
          <text x="492" y="300" fill="#526660" fontSize="10" fontWeight="700" letterSpacing="1.1">REVIEW BEFORE FILING</text>
          <path d="M492 313h143" stroke="#d8d8ca" strokeWidth="4" strokeLinecap="round" />
        </g>
        <g fill="#e8c88b">
          <circle cx="143" cy="175" r="2" />
          <circle cx="156" cy="175" r="2" />
          <circle cx="169" cy="175" r="2" />
        </g>
      </svg>
      <p className="hero-art-caption">Illustrative route and interface · not live shipment data</p>
    </div>
  )
}

function LandingPage({ onOpenWorkspace }: LandingPageProps) {
  return (
    <div className="landing-page">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <header className="site-header">
        <a className="site-brand" href="#top" aria-label="ExportSarthi home">
          <BrandMark />
          <span>
            <strong>ExportSarthi</strong>
            <small>Export fulfilment intelligence</small>
          </span>
        </a>
        <nav className="site-nav" aria-label="Main navigation">
          <a href="#platform">Platform</a>
          <a href="#workflow">How it works</a>
          <a href="#modules">Modules</a>
        </nav>
        <button className="site-nav-cta" type="button" onClick={onOpenWorkspace}>
          Open workspace <span aria-hidden="true">↗</span>
        </button>
      </header>

      <main className="marketing-main" id="main-content">
        <section className="hero-section" id="top" aria-labelledby="hero-title">
          <div className="hero-copy">
            <p className="hero-kicker"><span /> THE EXPORT PREFLIGHT LAYER</p>
            <h1 id="hero-title">Know what’s missing <em>before</em> the shipment is filed.</h1>
            <p className="hero-intro">
              Connect buyer obligations, source evidence, fulfilment milestones and dated rules
              in one reviewable workspace—so teams can work through the gaps before filing.
            </p>
            <div className="hero-actions">
              <button className="button-primary" type="button" onClick={onOpenWorkspace}>
                Open shipment workspace <span aria-hidden="true">→</span>
              </button>
              <a className="button-text" href="#workflow">See how it works <span aria-hidden="true">↓</span></a>
            </div>
            <div className="principle-line" aria-label="How ExportSarthi works">
              <span>Evidence first</span><i aria-hidden="true" />
              <span>Rules by date</span><i aria-hidden="true" />
              <span>People resolve ambiguity</span>
            </div>
          </div>
          <HeroIllustration />
          <div className="hero-index" aria-hidden="true">01 / PREFLIGHT</div>
        </section>

        <section className="platform-band" id="platform" aria-label="Platform principles">
          <div className="platform-band-lead">
            <span className="band-overline">ONE QUESTION</span>
            <p>Is this shipment ready to file—and if not, what is missing?</p>
          </div>
          <div className="platform-principle">
            <span className="principle-number">A</span>
            <p><strong>AI proposes.</strong><br />Evidence verifies.</p>
          </div>
          <div className="platform-principle">
            <span className="principle-number">B</span>
            <p><strong>Deterministic checks decide.</strong><br />People resolve ambiguity.</p>
          </div>
        </section>

        <section className="workflow-section content-section" id="workflow" aria-labelledby="workflow-title">
          <div className="section-lead">
            <p className="section-kicker">A CLEARER WAY THROUGH</p>
            <h2 id="workflow-title">From a pile of documents<br />to a reviewable decision.</h2>
          </div>
          <div className="workflow-steps">
            <article className="workflow-step">
              <span className="step-number">01</span>
              <div className="step-rule" />
              <h3>Bring the evidence together</h3>
              <p>Upload shipment documents through the workspace. Facts and obligations keep their source references.</p>
            </article>
            <article className="workflow-step">
              <span className="step-number">02</span>
              <div className="step-rule" />
              <h3>Review what applies</h3>
              <p>Confirm buyer requirements, resolve amendment questions and surface unknowns for human review.</p>
            </article>
            <article className="workflow-step">
              <span className="step-number">03</span>
              <div className="step-rule" />
              <h3>Evaluate the shipment</h3>
              <p>See backend findings across obligations, milestones, dated rules and supported financial exposure.</p>
            </article>
          </div>
        </section>

        <section className="modules-section content-section" id="modules" aria-labelledby="modules-title">
          <div className="section-heading-marketing">
            <div>
              <p className="section-kicker">SIX CONNECTED LENSES</p>
              <h2 id="modules-title">One shipment. No loose ends.</h2>
            </div>
            <p className="section-aside">Each module contributes to the same canonical shipment workspace and final evaluation.</p>
          </div>
          <div className="marketing-module-grid">
            {modules.map((module) => (
              <article className="marketing-module-card" key={module.number} role="button" tabIndex={0} title="Open the workspace" onClick={onOpenWorkspace} onKeyDown={(e) => { if (e.key === 'Enter') onOpenWorkspace() }}>
                <span className="marketing-module-number">{module.number}</span>
                <div>
                  <p className="marketing-module-name">{module.name}</p>
                  <h3>{module.title}</h3>
                  <p>{module.description}</p>
                </div>
                <span className="module-arrow" aria-hidden="true">↗</span>
              </article>
            ))}
          </div>
        </section>

        <section className="workspace-section content-section" id="workspace" aria-labelledby="workspace-title">
          <div className="workspace-copy">
            <p className="section-kicker">THE WORKING VIEW</p>
            <h2 id="workspace-title">Built for the shipment in front of you.</h2>
            <p>
              Create or open a shipment, review its source material and work through the backend’s
              findings. Readiness is never guessed from a polished screen.
            </p>
            <ul className="workspace-points">
              <li><span aria-hidden="true">✓</span> One shipment context across every module</li>
              <li><span aria-hidden="true">✓</span> Loading, empty and error states that tell you what happened</li>
              <li><span aria-hidden="true">✓</span> Unknown evidence stays visibly unverifiable</li>
            </ul>
            <button className="button-primary" type="button" onClick={onOpenWorkspace}>
              Enter the workspace <span aria-hidden="true">→</span>
            </button>
          </div>
          <div className="workspace-preview" aria-label="Illustrative workspace preview">
            <div className="preview-topbar">
              <span className="preview-dots" aria-hidden="true"><i /><i /><i /></span>
              <span>SHIPMENT WORKSPACE</span>
              <span className="preview-label">ILLUSTRATIVE</span>
            </div>
            <div className="preview-body">
              <div className="preview-rail" aria-hidden="true">
                <BrandMark />
                <span className="preview-rail-active" />
                <span />
                <span />
                <span />
              </div>
              <div className="preview-content">
                <p className="preview-eyebrow">SHIPMENT OVERVIEW</p>
                <div className="preview-heading">
                  <div><span className="preview-line preview-line-long" /><span className="preview-line preview-line-short" /></div>
                  <span className="preview-status">Backend evaluation</span>
                </div>
                <div className="preview-summary">
                  <div><span>BUYER OBLIGATIONS</span><i /></div>
                  <div><span>SOURCE DOCUMENTS</span><i /></div>
                  <div><span>OPEN QUESTIONS</span><i /></div>
                </div>
                <div className="preview-record">
                  <span className="preview-record-mark" />
                  <div><span className="preview-line preview-line-medium" /><span className="preview-line preview-line-long" /></div>
                  <span className="preview-source">SOURCE LINKED</span>
                </div>
                <div className="preview-record">
                  <span className="preview-record-mark preview-record-mark-amber" />
                  <div><span className="preview-line preview-line-short" /><span className="preview-line preview-line-medium" /></div>
                  <span className="preview-source">HUMAN REVIEW</span>
                </div>
                <div className="preview-note">Live shipment values and decisions appear only after connecting to the backend.</div>
              </div>
            </div>
            <p className="preview-caption">Illustrative interface only · not live shipment data</p>
          </div>
        </section>

        <section className="closing-section" aria-labelledby="closing-title">
          <div>
            <p className="section-kicker">READY WHEN THE EVIDENCE IS</p>
            <h2 id="closing-title">Start with one shipment.</h2>
            <p>Bring its requirements, evidence and open questions into view.</p>
          </div>
          <button className="button-light" type="button" onClick={onOpenWorkspace}>
            Open the workspace <span aria-hidden="true">→</span>
          </button>
          <span className="closing-coordinate" aria-hidden="true">EXPORTSARTHI / 01</span>
        </section>
      </main>

      <footer className="site-footer">
        <a className="site-brand footer-brand" href="#top" aria-label="ExportSarthi home">
          <BrandMark />
          <span><strong>ExportSarthi</strong><small>Export fulfilment intelligence</small></span>
        </a>
        <p>Evidence-backed preflight for export fulfilment.</p>
        <a href="#top">Back to top ↑</a>
        <small className="footer-note">Final shipment decisions are produced by the connected backend. Missing evidence is not treated as verified.</small>
      </footer>
    </div>
  )
}

export default LandingPage
