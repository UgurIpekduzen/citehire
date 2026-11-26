// The script of the simulated job site: the search, the filters and the sort
// of the list, the postings kept in this browser (saved, recently viewed,
// applied to), the link copy and the application form. No library, no inline
// script. What the browser keeps never goes to the server.
(function () {
  'use strict'

  // The texts come from the server in the page's language, in a JSON data
  // block (it is data, not a script).
  var MESSAGES = JSON.parse(document.getElementById('messages').textContent)
  var MAX_BYTES = 10 * 1024 * 1024
  var EXTENSIONS = /\.(pdf|png|jpe?g)$/i
  var TYPES = ['application/pdf', 'image/png', 'image/jpeg']

  function byId(id) {
    return document.getElementById(id)
  }

  function show(element, text) {
    element.textContent = text
    element.hidden = false
  }

  var KEYS = {
    saved: 'apply-sim.saved',
    applied: 'apply-sim.applied',
    recent: 'apply-sim.recent',
  }
  var RECENT_MAX = 5
  var SAFE_ID = /^[A-Za-z0-9_-]{1,40}$/

  // The browser may refuse storage (a private window, blocked site data): the
  // site then works without keeping anything.
  function load(key) {
    try {
      var list = JSON.parse(window.localStorage.getItem(key) || '[]')
      return Array.isArray(list) ? list.filter(valid) : []
    } catch (error) {
      return []
    }
  }

  function save(key, list) {
    try {
      window.localStorage.setItem(key, JSON.stringify(list))
    } catch (error) {
      return
    }
  }

  function valid(entry) {
    return (
      entry &&
      typeof entry.id === 'string' &&
      SAFE_ID.test(entry.id) &&
      typeof entry.title === 'string'
    )
  }

  function find(list, id) {
    return list.filter(function (entry) {
      return entry.id === id
    })[0]
  }

  function entryOf(element) {
    return {
      id: element.dataset.id,
      title: element.dataset.title,
      company: element.dataset.company,
      city: element.dataset.city,
    }
  }

  function make(tag, className, text) {
    var element = document.createElement(tag)
    if (className) element.className = className
    if (text !== undefined) element.textContent = text
    return element
  }

  function dateText(iso) {
    var when = new Date(iso)
    if (isNaN(when.getTime())) return ''
    return when.toLocaleDateString(document.documentElement.lang)
  }

  // A small card built from a kept entry; every value is set as text.
  function miniCard(entry, note) {
    var card = make('article', 'job')
    card.dataset.id = entry.id
    var heading = make('h2')
    var link = make('a', '', entry.title)
    link.href = '/jobs/' + entry.id
    heading.appendChild(link)
    card.appendChild(heading)
    card.appendChild(make('p', 'meta', [entry.company, entry.city].join(' · ')))
    if (note) card.appendChild(make('p', 'chips')).appendChild(note)
    return card
  }

  function badge() {
    var element = byId('saved-count')
    if (!element) return
    var count = load(KEYS.saved).length
    element.textContent = String(count)
    element.hidden = count === 0
  }

  function reflect(button, on) {
    button.setAttribute('aria-pressed', on ? 'true' : 'false')
    button.querySelector('span').textContent = on
      ? button.dataset.on
      : button.dataset.off
  }

  function saving() {
    var buttons = document.querySelectorAll('[data-save]')
    var saved = load(KEYS.saved)
    buttons.forEach(function (button) {
      var owner = button.closest('[data-id]')
      reflect(button, !!find(saved, owner.dataset.id))
      button.addEventListener('click', function () {
        var list = load(KEYS.saved)
        var id = owner.dataset.id
        var now = !find(list, id)
        list = now
          ? [entryOf(owner)].concat(list)
          : list.filter(function (entry) {
              return entry.id !== id
            })
        save(KEYS.saved, list)
        document.querySelectorAll('[data-id="' + id + '"] [data-save]').forEach(function (other) {
          reflect(other, now)
        })
        badge()
      })
    })
  }

  // The chip and the note of a posting this browser applied to.
  function appliedMarks(noteToo) {
    var applied = load(KEYS.applied)
    document.querySelectorAll('[data-id]').forEach(function (owner) {
      var chip = owner.querySelector('[data-applied-chip]')
      if (chip) chip.hidden = !find(applied, owner.dataset.id)
    })
    var note = byId('applied-note')
    var posting = byId('posting')
    var mine = posting && find(applied, posting.dataset.id)
    // The note is for a visit after the application, not for the moment of
    // applying, when the receipt already says it.
    if (note && mine && noteToo) {
      show(note, MESSAGES.js_applied_note)
    }
  }

  function rememberApplication(job) {
    var posting = byId('posting')
    if (!posting || posting.dataset.id !== job) return
    var list = load(KEYS.applied)
    if (find(list, job)) return
    var entry = entryOf(posting)
    entry.at = new Date().toISOString()
    save(KEYS.applied, [entry].concat(list))
    appliedMarks(false)
  }

  function rememberView() {
    var posting = byId('posting')
    if (!posting) return
    var list = load(KEYS.recent).filter(function (entry) {
      return entry.id !== posting.dataset.id
    })
    save(KEYS.recent, [entryOf(posting)].concat(list).slice(0, RECENT_MAX))
  }

  function showRecent() {
    var section = byId('recent')
    if (!section) return
    var list = load(KEYS.recent)
    if (!list.length) return
    var holder = byId('recent-list')
    list.forEach(function (entry) {
      holder.appendChild(miniCard(entry))
    })
    section.hidden = false
  }

  function stored() {
    var holder = byId('stored-list')
    if (!holder) return
    var applied = holder.dataset.kind === 'applications'
    var list = load(applied ? KEYS.applied : KEYS.saved)
    byId('skeleton').hidden = true
    if (!list.length) {
      show(byId('stored-empty'), applied ? MESSAGES.js_apps_empty : MESSAGES.js_saved_empty)
      return
    }
    list.forEach(function (entry) {
      var note = null
      if (applied) {
        note = make('span', 'chip applied')
        note.textContent = MESSAGES.js_applied_on.replace('{date}', dateText(entry.at))
      }
      var card = miniCard(entry, note)
      if (!applied) card.appendChild(removeButton(entry.id))
      holder.appendChild(card)
    })
    holder.hidden = false
  }

  function removeButton(id) {
    var button = make('button', 'link-button', MESSAGES.js_remove)
    button.type = 'button'
    button.addEventListener('click', function () {
      save(KEYS.saved, load(KEYS.saved).filter(function (entry) {
        return entry.id !== id
      }))
      window.location.reload()
    })
    return button
  }

  function sharing() {
    var button = byId('share')
    if (!button) return
    button.addEventListener('click', async function () {
      var label = button.querySelector('span')
      var before = label.textContent
      var link = window.location.origin + window.location.pathname
      try {
        await navigator.clipboard.writeText(link)
        label.textContent = button.dataset.done
      } catch (error) {
        label.textContent = button.dataset.fail
      }
      window.setTimeout(function () {
        label.textContent = before
      }, 2000)
    })
  }

  // A long posting is cut short with a button; a short one is left whole.
  function clamping() {
    var box = byId('clamp')
    if (!box) return
    box.classList.add('clamped')
    if (box.scrollHeight <= box.clientHeight + 2) {
      box.classList.remove('clamped')
      return
    }
    var button = make('button', 'link-button', box.dataset.more)
    button.type = 'button'
    button.setAttribute('aria-expanded', 'false')
    button.addEventListener('click', function () {
      var open = box.classList.toggle('clamped') === false
      button.textContent = open ? box.dataset.less : box.dataset.more
      button.setAttribute('aria-expanded', open ? 'true' : 'false')
    })
    box.insertAdjacentElement('afterend', button)
  }

  function valueOf(id) {
    var element = byId(id)
    return element ? element.value : ''
  }

  function sortKey(order, lang) {
    if (order === 'old') {
      return function (a, b) {
        return Number(b.dataset.days) - Number(a.dataset.days)
      }
    }
    if (order === 'title') {
      return function (a, b) {
        return a.dataset.title.localeCompare(b.dataset.title, lang)
      }
    }
    return function (a, b) {
      return Number(a.dataset.days) - Number(b.dataset.days)
    }
  }

  function matches(card, wanted) {
    return (
      (wanted.text === '' || card.dataset.search.indexOf(wanted.text) !== -1) &&
      (!wanted.work || card.dataset.work === wanted.work) &&
      (!wanted.city || card.dataset.where === wanted.city) &&
      (!wanted.level || card.dataset.level === wanted.level)
    )
  }

  function pageFromAddress() {
    var number = parseInt(new URLSearchParams(window.location.search).get('page'), 10)
    return number > 0 ? number : 1
  }

  function rememberPage(number) {
    var address = new URL(window.location.href)
    if (number > 1) address.searchParams.set('page', String(number))
    else address.searchParams.delete('page')
    window.history.replaceState(null, '', address)
  }

  function pageButton(label, number, className) {
    var button = make('button', className, label)
    button.type = 'button'
    button.dataset.page = String(number)
    return button
  }

  // The links of the pages: previous, the numbers, next. The current one is
  // marked and the ends of the row are disabled.
  function drawPager(pager, current, last) {
    pager.textContent = ''
    if (last < 2) {
      pager.hidden = true
      return
    }
    var back = pageButton(MESSAGES.js_prev, current - 1, 'page-btn')
    back.disabled = current === 1
    pager.appendChild(back)
    for (var number = 1; number <= last; number += 1) {
      var button = pageButton(String(number), number, 'page-btn')
      button.setAttribute('aria-label', MESSAGES.js_page.replace('{n}', number))
      if (number === current) button.setAttribute('aria-current', 'page')
      pager.appendChild(button)
    }
    var forward = pageButton(MESSAGES.js_next, current + 1, 'page-btn')
    forward.disabled = current === last
    pager.appendChild(forward)
    pager.hidden = false
  }

  // The search box, the three filters, the sort and the pages of the list.
  // The cards come from the server whole; this only hides and reorders them.
  function search() {
    var box = byId('search')
    var jobs = byId('jobs')
    if (!box || !jobs) return
    var lang = document.documentElement.lang
    var perPage = parseInt(jobs.dataset.perPage, 10) || 10
    var pager = byId('pager')
    var current = pageFromAddress()
    function update() {
      var wanted = {
        text: box.value.trim().toLowerCase(),
        work: valueOf('filter-work'),
        city: valueOf('filter-city'),
        level: valueOf('filter-level'),
      }
      var cards = Array.prototype.slice.call(jobs.querySelectorAll('.job'))
      cards.sort(sortKey(valueOf('sort') || 'new', lang))
      var found = cards.filter(function (card) {
        return matches(card, wanted)
      })
      var last = Math.max(1, Math.ceil(found.length / perPage))
      current = Math.min(Math.max(current, 1), last)
      cards.forEach(function (card) {
        var at = found.indexOf(card)
        card.hidden = at < (current - 1) * perPage || at >= current * perPage
        jobs.appendChild(card)
      })
      byId('no-match').hidden = found.length > 0
      byId('result-count').textContent = MESSAGES.js_count.replace('{n}', found.length)
      drawPager(pager, current, last)
      rememberPage(current)
    }
    function restart() {
      current = 1
      update()
    }
    box.addEventListener('input', restart)
    document.querySelectorAll('.filters select').forEach(function (select) {
      select.addEventListener('change', restart)
    })
    pager.addEventListener('click', function (event) {
      var button = event.target.closest('button[data-page]')
      if (!button || button.disabled) return
      current = parseInt(button.dataset.page, 10)
      update()
      byId('result-count').scrollIntoView({ block: 'start' })
    })
    update()
  }

  function sizeText(bytes) {
    if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + ' KB'
    var mb = (bytes / (1024 * 1024)).toFixed(1)
    if (document.documentElement.lang === 'tr') mb = mb.replace('.', ',')
    return mb + ' MB'
  }

  // The reason a file cannot be sent, or an empty string. The server checks
  // again; this only saves the candidate a trip.
  function problemWith(file) {
    if (TYPES.indexOf(file.type) === -1 || !EXTENSIONS.test(file.name)) {
      return MESSAGES.js_type
    }
    return file.size > MAX_BYTES ? MESSAGES.js_big : ''
  }

  function picker() {
    var input = byId('cv-file')
    var drop = byId('drop')
    if (!input || !drop) return
    var picked = byId('picked')
    var area = drop.querySelector('.drop-area')
    var status = byId('apply-status')

    function clear() {
      input.value = ''
      picked.hidden = true
      area.hidden = false
    }

    function choose() {
      var file = input.files[0]
      if (!file) return clear()
      var problem = problemWith(file)
      if (problem) {
        clear()
        return show(status, problem)
      }
      status.hidden = true
      byId('file-name').textContent = file.name
      byId('file-size').textContent = sizeText(file.size)
      picked.hidden = false
      area.hidden = true
    }

    input.addEventListener('change', choose)
    byId('file-clear').addEventListener('click', function () {
      clear()
      input.focus()
    })
    ;['dragenter', 'dragover'].forEach(function (name) {
      drop.addEventListener(name, function (event) {
        event.preventDefault()
        drop.classList.add('over')
      })
    })
    ;['dragleave', 'drop'].forEach(function (name) {
      drop.addEventListener(name, function () {
        drop.classList.remove('over')
      })
    })
    drop.addEventListener('drop', function (event) {
      event.preventDefault()
      if (event.dataTransfer && event.dataTransfer.files.length) {
        input.files = event.dataTransfer.files
        choose()
      }
    })
  }

  function reading(status, started) {
    var seconds = Math.floor((Date.now() - started) / 1000)
    show(status, MESSAGES.js_reading.replace('{seconds}', seconds))
  }

  // Who applies, as headers, percent-encoded. Nothing of it is kept in the
  // browser or by this site.
  function who() {
    var read = function (id) {
      return byId(id).value.trim()
    }
    var headers = {
      'X-Candidate-Name': encodeURIComponent(read('cand-name')),
      'X-Candidate-Email': encodeURIComponent(read('cand-email')),
    }
    if (read('cand-phone')) {
      headers['X-Candidate-Phone'] = encodeURIComponent(read('cand-phone'))
      headers['X-Candidate-Phone-Code'] = byId('cand-code').value
    }
    return headers
  }

  async function send(file, job, version) {
    return fetch('/jobs/' + encodeURIComponent(job) + '/apply', {
      method: 'POST',
      headers: Object.assign(
        { 'Content-Type': file.type, 'X-Consent': version },
        who(),
      ),
      body: file,
    })
  }

  function apply() {
    var form = byId('apply-form')
    if (!form) return
    form.addEventListener('submit', async function (event) {
      event.preventDefault()
      var status = byId('apply-status')
      var file = byId('cv-file').files[0]
      var consent = byId('consent')
      var named = byId('cand-name').value.trim()
      var email = byId('cand-email').value.trim()
      if (!named || email.indexOf('@') < 1) {
        return show(status, MESSAGES.js_no_name)
      }
      if (!file) return show(status, MESSAGES.js_no_file)
      if (!consent.checked) return show(status, MESSAGES.js_no_consent)
      var button = byId('apply-button')
      button.disabled = true
      var started = Date.now()
      reading(status, started)
      var timer = window.setInterval(function () {
        reading(status, started)
      }, 1000)
      try {
        var reply = await send(file, form.dataset.job, consent.dataset.version)
        var body = await reply.json()
        if (!reply.ok) {
          show(status, body.message || MESSAGES.js_network)
        } else {
          if (body.received) {
            rememberApplication(form.dataset.job)
            status.hidden = true
            byId('receipt').hidden = false
            form.hidden = true
          } else {
            show(status, body.message)
          }
        }
      } catch (error) {
        show(status, MESSAGES.js_network)
      } finally {
        window.clearInterval(timer)
        button.disabled = false
      }
    })
  }

  search()
  picker()
  apply()
  saving()
  appliedMarks(true)
  badge()
  rememberView()
  showRecent()
  stored()
  sharing()
  clamping()
})()
