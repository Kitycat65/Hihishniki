// Injected only into sandboxed measurement copies. Only the draft can be clicked.
window.addEventListener('load', async () => {
  await document.fonts.ready
  const root = document.documentElement
  const operation = new URLSearchParams(location.search).get('check')
  const result = {kind: 'page-check', width: innerWidth, overflow: root.scrollWidth > root.clientWidth}

  function visible(element) {
    return element.getClientRects().length > 0 && getComputedStyle(element).visibility === 'visible'
  }

  // The confirmed value is #RRGGBB. Browsers serialize opaque sRGB as rgb(r, g, b).
  function background(button) {
    const css = getComputedStyle(button).backgroundColor
    const rgb = /^rgb\((\d+),\s*(\d+),\s*(\d+)\)$/.exec(css)
    return rgb ? '#' + rgb.slice(1).map(n => Number(n).toString(16).padStart(2, '0')).join('').toUpperCase() : css
  }

  function cards() {
    return Array.from(document.querySelectorAll('#catalog .card')).filter(visible).map(card => {
      const links = card.querySelectorAll('a.button')
      const button = links.length === 1 && visible(links[0]) ? links[0] : null
      const href = button?.getAttribute('href') || ''
      const id = new URLSearchParams(href.split('?')[1]).get('id')
      return {
        id, href, title: card.querySelector('h2')?.textContent.trim() || '',
        label: button?.textContent.trim() || '',
        color: operation === 'color' && button ? background(button) : ''
      }
    })
  }

  if (['label', 'color', 'filter'].includes(operation)) result.buttons = cards()
  if (operation === 'filter') {
    // LESSONS is a global lexical binding in the training site's classic catalog.js.
    if (typeof LESSONS !== 'undefined' && Array.isArray(LESSONS)) {
      result.lessons = LESSONS.map(row => ({id: row?.id, price: row?.price, title: row?.title}))
    }
    const controls = document.querySelectorAll('#catalogFilter')
    const box = controls[0]
    if (/\/preview\/staging\/[^/]+\/index\.html$/.test(location.pathname) && controls.length === 1 &&
        box.matches('input[type="checkbox"]:enabled') && visible(box) && !box.checked) {
      // The site's change handlers update display synchronously. Reading layout flushes styles.
      box.click()
      if (box.checked) {
        result.filtered = cards()
        box.click()
        if (!box.checked) result.restored = cards()
      }
    }
  }
  parent.postMessage(result, location.origin)
}, {once: true})
