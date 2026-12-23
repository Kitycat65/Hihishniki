import { useState, useRef, useEffect } from 'react'
import { Folder, FolderOpen, ChevronDown, Search } from 'lucide-react'

import type { Site } from './api'

type Props = {
  sites: Site[]
  active: number | null
  onSelect: (id: number) => void
  disabled: boolean
}

export default function SiteFolders({
  sites,
  active,
  onSelect,
  disabled
}: Props) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')

  const menuRef = useRef<HTMLDivElement>(null)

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
      {recentSites.map(site => (
        <button disabled={disabled}
          key={site.id}
          className={`site-folder ${active === site.id ? 'active' : ''}`}
          onClick={() => selectSite(site.id)}
          title={site.name}
          aria-pressed={active === site.id}
        >
          {active === site.id
            ? <FolderOpen size={19} />
            : <Folder size={19} />
          }

          <span>{site.name}</span>
        </button>
      ))}

      <div className="folder-dropdown">
        <button disabled={disabled}
          className={`site-folder ${open || !isRecent ? 'active' : ''}`}
          aria-expanded={open}
          onClick={() => {
            setOpen(!open)
            setSearch('')
          }}
        >
          <Folder size={19} />

          <span>
            {isRecent ? 'Все сайты' : selectedSite?.name}
          </span>

          <ChevronDown
            size={15}
            className={`folder-arrow ${open ? 'rotated' : ''}`}
          />
        </button>

        {open && (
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
        )}
      </div>
    </div>
  )
}