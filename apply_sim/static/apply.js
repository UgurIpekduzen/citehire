// The script of the simulated job site: the search box of the list, the
// application form and the withdrawal form. No library, no inline script.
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

  function search() {
    var box = byId('search')
    var jobs = byId('jobs')
    if (!box || !jobs) return
    box.addEventListener('input', function () {
      var wanted = box.value.trim().toLowerCase()
      var seen = 0
      jobs.querySelectorAll('.job').forEach(function (card) {
        var match = wanted === '' || card.dataset.title.indexOf(wanted) !== -1
        card.hidden = !match
        if (match) seen += 1
      })
      byId('no-match').hidden = seen > 0
    })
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

  async function send(file, job, version) {
    return fetch('/jobs/' + encodeURIComponent(job) + '/apply', {
      method: 'POST',
      headers: { 'Content-Type': file.type, 'X-Consent': version },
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
          if (body.code) {
            status.hidden = true
            byId('receipt-code').textContent = body.code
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

  function withdraw() {
    var form = byId('withdraw-form')
    if (!form) return
    form.addEventListener('submit', async function (event) {
      event.preventDefault()
      var result = byId('withdraw-result')
      var code = byId('withdraw-code').value.trim()
      if (!code) return show(result, MESSAGES.js_no_code)
      try {
        var reply = await fetch('/withdraw', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code: code }),
        })
        var body = await reply.json()
        show(result, body.message || MESSAGES.js_network)
      } catch (error) {
        show(result, MESSAGES.js_network)
      }
    })
  }

  search()
  picker()
  apply()
  withdraw()
})()
