import { useEffect, useRef, useState } from 'react'
import { ArrowRightIcon, BrandMark, CloseIcon, MenuIcon } from './Icons'

type SiteHeaderProps = {
  onOpenWorkspace: () => void
  onOpenDemo?: () => void
}

const navItems = [
  { label: 'Platform', href: '#platform' },
  { label: 'Solutions', href: '#solutions' },
  { label: 'Capabilities', href: '#capabilities' },
  { label: 'Resources', href: '#resources' },
  { label: 'Workspace', href: '#workspace' },
]

export function SiteHeader({ onOpenWorkspace, onOpenDemo }: SiteHeaderProps) {
  const [scrolled, setScrolled] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const menuButtonRef = useRef<HTMLButtonElement>(null)
  const drawerCloseRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 36)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    if (!drawerOpen) return
    drawerCloseRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setDrawerOpen(false)
        menuButtonRef.current?.focus()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [drawerOpen])

  const handleOpenWorkspace = () => {
    setDrawerOpen(false)
    onOpenWorkspace()
  }

  const handleOpenDemo = () => {
    setDrawerOpen(false)
    if (onOpenDemo) onOpenDemo()
    else onOpenWorkspace()
  }

  return (
    <>
      <header className={`es-header ${scrolled ? 'is-scrolled' : ''}`}>
        <div className="es-header-inner">
          <a className="es-brand" href="#top" aria-label="ExportSarthi home">
            <BrandMark size={34} />
            <span className="es-brand-text">
              <strong>ExportSarthi</strong>
              <small>Export Fulfilment Intelligence</small>
            </span>
          </a>

          <nav className="es-nav" aria-label="Primary navigation">
            {navItems.map((item) => (
              <a key={item.href} href={item.href} className="es-nav-link">
                {item.label}
              </a>
            ))}
          </nav>

          <div className="es-header-actions">
            <button
              type="button"
              className="es-btn es-btn-ghost-nav"
              onClick={handleOpenDemo}
            >
              View Demo
            </button>
            <button
              type="button"
              className="es-btn es-btn-amber"
              onClick={handleOpenWorkspace}
            >
              Launch Pre-Flight
              <ArrowRightIcon size={15} />
            </button>
            <button
              ref={menuButtonRef}
              type="button"
              className="es-menu-toggle"
              aria-label="Open navigation menu"
              aria-expanded={drawerOpen}
              aria-controls="es-mobile-drawer"
              onClick={() => setDrawerOpen(true)}
            >
              <MenuIcon size={20} />
            </button>
          </div>
        </div>
      </header>

      {drawerOpen && (
        <div
          className="es-drawer-backdrop"
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget) {
              setDrawerOpen(false)
              menuButtonRef.current?.focus()
            }
          }}
        >
          <div
            id="es-mobile-drawer"
            className="es-mobile-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Mobile navigation"
          >
            <div className="es-drawer-head">
              <span className="es-brand">
                <BrandMark size={28} />
                <span className="es-brand-text">
                  <strong>ExportSarthi</strong>
                </span>
              </span>
              <button
                ref={drawerCloseRef}
                type="button"
                className="es-drawer-close"
                aria-label="Close navigation menu"
                onClick={() => {
                  setDrawerOpen(false)
                  menuButtonRef.current?.focus()
                }}
              >
                <CloseIcon size={20} />
              </button>
            </div>
            <nav className="es-drawer-nav" aria-label="Mobile links">
              {navItems.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setDrawerOpen(false)}
                >
                  {item.label}
                </a>
              ))}
            </nav>
            <div className="es-drawer-actions">
              <button
                type="button"
                className="es-btn es-btn-outline-dark"
                onClick={handleOpenDemo}
              >
                View Demo
              </button>
              <button
                type="button"
                className="es-btn es-btn-amber"
                onClick={handleOpenWorkspace}
              >
                Launch Pre-Flight
                <ArrowRightIcon size={15} />
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
