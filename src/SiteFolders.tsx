import { useState, useRef, useEffect } from 'react'
import { Folder, FolderOpen, ChevronDown, Search } from 'lucide-react'

import type { Site } from './api'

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
  const drag = useRef({ id: -1, x: 0, scroll: 0, moved: false })

  // Показываем выбранную папку, не меняя порядок и не сбрасывая прокрутку.
  useEffect(() => {
    const row = strip.current
    if (!mobile || !row) return
    const reveal = () => {
      const current = row.querySelector<HTMLButtonElement>('button[aria-pressed="true"]')
      current?.scrollIntoView({
        block: 'nearest', inline: 'nearest',
        behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'
      })
    }
    const observer = new ResizeObserver(reveal)
    observer.observe(row)
    return () => observer.disconnect()
  }, [active, mobile])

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
      className={`site-folder ${active === site.id && !(mobile && open) ? 'active' : ''}`}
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
          <div className="mobile-folders" ref={strip}
            onPointerDown={e => {
              drag.current = { id: e.pointerId, x: e.clientX, scroll: e.currentTarget.scrollLeft, moved: false }
            }}
            onPointerMove={e => {
              // На телефоне прокруткой и инерцией управляет браузер.
              if (e.pointerType !== 'mouse' || e.buttons !== 1 || drag.current.id !== e.pointerId) return
              const dx = e.clientX - drag.current.x
              if (!drag.current.moved && Math.abs(dx) < 6) return
              if (!drag.current.moved) e.currentTarget.setPointerCapture(e.pointerId)
              drag.current.moved = true
              e.currentTarget.scrollLeft = drag.current.scroll - dx
            }}
            onPointerUp={() => { drag.current.id = -1 }}
            onPointerCancel={() => { drag.current.id = -1 }}
            onClickCapture={e => {
              if (drag.current.moved && e.detail > 0) {
                e.preventDefault()
                e.stopPropagation()
              }
            }}
          >
            {allSites}
            {folderButtons}
          </div>
          {siteMenu}
        </>
      ) : (
        <>
          {folderButtons}
          <div className="folder-dropdown">{allSites}{siteMenu}</div>
        </>
      )}
    </div>
  )
}
