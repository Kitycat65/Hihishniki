import { useState, useRef, useEffect, useLayoutEffect } from 'react'
import { Folder, FolderOpen, ChevronDown, Search } from 'lucide-react'
import './SiteFolders.css'

import type { Site } from '../../shared/api'

type Props = {
  mobile?: boolean
  sites: Site[]
  active: number | null
  onSelect: (id: number) => void
  disabled: boolean
}

export default function SiteFolders({
  mobile = false,
  sites,
  active,
  onSelect,
  disabled
}: Props) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')

  const menuRef = useRef<HTMLDivElement>(null)

  const strip = useRef<HTMLDivElement>(null)
  const marker = useRef<HTMLDivElement>(null)
  const drag = useRef({ id: -1, x: 0, scroll: 0, moved: false, lastX: 0, time: 0, speed: 0 })

  // Координаты внутри ленты не зависят от того, насколько её прокрутили.
  useLayoutEffect(() => {
    const row = mobile ? strip.current : menuRef.current
    const pill = marker.current
    if (!row || !pill) return
    const current = row.querySelector<HTMLButtonElement>('.site-folder.active')
    pill.hidden = !current
    if (!current) return

    const position = () => {
      pill.style.width = current.offsetWidth + 'px'
      pill.style.height = current.offsetHeight + 'px'
      pill.style.transform = `translate(${current.offsetLeft}px, ${current.offsetTop}px)`
      if (!mobile) return
      const left = current.offsetLeft - 4
      const right = current.offsetLeft + current.offsetWidth + 4 - row.clientWidth
      const target = Math.max(right, Math.min(row.scrollLeft, left))
      if (Math.abs(target - row.scrollLeft) > 1) {
        row.scrollTo({
          left: target,
          behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'
        })
      }
    }
    position()
    const observer = new ResizeObserver(position)
    observer.observe(row)
    row.querySelectorAll('.site-folder').forEach(button => observer.observe(button))
    return () => observer.disconnect()
  }, [active, mobile, open, sites])

  const recentSites = [...sites]
    .sort((a, b) => b.updated - a.updated)
    .slice(0, 3)

  const filteredSites = [...sites]
    .filter(site =>
      site.name.toLowerCase().includes(search.trim().toLowerCase())
    )
    .sort((a, b) => a.name.localeCompare(b.name, 'ru'))

  const selectedSite = sites.find(site => site.id === active)

  const isRecent = recentSites.some(site => site.id === active)
  function selectSite(id: number) {
    if (disabled) return

    if (id !== active) {
      onSelect(id)
    }

    setOpen(false)
    setSearch('')
  }

  useEffect(() => {
    function handleClick(event: PointerEvent) {
      if (!menuRef.current?.contains(event.target as Node)) {
        setOpen(false)
        setSearch('')
      }
    }

    document.addEventListener('pointerdown', handleClick)

    return () => {
      document.removeEventListener('pointerdown', handleClick)
    }
  }, [])

  const visibleSites = mobile
    ? [...sites].sort((a,b) => a.id - b.id)
    : recentSites

  const folderButtons = visibleSites.map(site => (
    <button disabled={disabled}
      key={site.id}
      className={`site-folder ${active === site.id && !open ? 'active' : ''}`}
      onClick={() => selectSite(site.id)}
      title={site.name}
      aria-pressed={active === site.id}
    >
      {!mobile && (active === site.id ? <FolderOpen size={19} /> : <Folder size={19} />)}

      <span>{site.name}</span>
    </button>
  ))

  const allSites = (
    <button disabled={disabled}
      className={`site-folder ${open || (!mobile && !isRecent) ? 'active' : ''}`}
      aria-label={mobile ? 'Все сайты (' + sites.length + ')' : undefined}
      aria-expanded={open}
      onClick={() => {
        setOpen(!open)
        setSearch('')
      }}
    >
      {mobile ? <>Все <span className="site-count">{sites.length}</span></> : <>
        <Folder size={19} />
        <span>{isRecent ? 'Все сайты' : selectedSite?.name}</span>
        <ChevronDown size={15} className={`folder-arrow ${open ? 'rotated' : ''}`} />
      </>}
    </button>
  )

  const siteMenu = open && (
      <div className="folder-menu">
        <div className="folder-search">
          <Search size={16} />

          <input
            autoFocus
            placeholder="Поиск сайта..."
            aria-label="Поиск сайта"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>

        <div className="folder-list" key={search}>
          {filteredSites.map(site => (
            <button disabled={disabled}
              key={site.id}
              className={`folder-option ${
                active === site.id ? 'active' : ''
              }`}
              onClick={() => selectSite(site.id)}
              aria-pressed={active === site.id}
            >
              <Folder size={18} />
              <span>{site.name}</span>
            </button>
          ))}

          {filteredSites.length === 0 && (
            <div className="folder-empty">
              Сайты не найдены
            </div>
          )}
        </div>
      </div>
  )

  return (
    <div
      className="site-folders"
      ref={menuRef}
      onKeyDown={e => {
        if (e.key === 'Escape') {
          setOpen(false)
          setSearch('')
        }
      }}
    >
      {mobile ? (
        <>
          <div key="mobile-strip" className="mobile-folders" ref={strip}
            onPointerDown={e => {
              if (!e.isPrimary || e.button !== 0) return
              const row = e.currentTarget
              if (e.pointerType === 'mouse') row.scrollTo({left: row.scrollLeft, behavior: 'instant'})
              drag.current = {
                id: e.pointerId, x: e.clientX, scroll: row.scrollLeft, moved: false,
                lastX: e.clientX, time: e.timeStamp, speed: 0
              }
            }}
            onPointerMove={e => {
              // На телефоне прокруткой и инерцией управляет браузер.
              if (e.pointerType !== 'mouse' || e.buttons !== 1 || drag.current.id !== e.pointerId) return
              const d = drag.current
              const dx = e.clientX - d.x
              if (!d.moved && Math.abs(dx) < 6) return
              if (!d.moved) e.currentTarget.setPointerCapture(e.pointerId)
              const dt = Math.max(1, e.timeStamp - d.time)
              d.speed = (d.lastX - e.clientX) / dt
              d.lastX = e.clientX
              d.time = e.timeStamp
              d.moved = true
              e.currentTarget.scrollLeft = d.scroll - dx
            }}
            onPointerUp={e => {
              const d = drag.current
              if (d.id !== e.pointerId) return
              d.id = -1
              if (!d.moved || e.timeStamp - d.time > 80 ||
                  window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
              const limit = e.currentTarget.clientWidth * 0.8
              e.currentTarget.scrollBy({
                left: Math.max(-limit, Math.min(limit, d.speed * 150)),
                behavior: 'smooth'
              })
            }}
            onPointerCancel={() => { drag.current.id = -1 }}
            onClickCapture={e => {
              if (drag.current.moved && e.detail > 0) {
                e.preventDefault()
                e.stopPropagation()
              }
            }}
          >
            <div className="folder-marker" ref={marker} aria-hidden="true" />
            {allSites}
            {folderButtons}
          </div>
          {siteMenu}
        </>
      ) : (
        <>
          <div key="desktop-marker" className="folder-marker" ref={marker} aria-hidden="true" />
          {folderButtons}
          <div className="folder-dropdown">{allSites}{siteMenu}</div>
        </>
      )}
    </div>
  )
}
