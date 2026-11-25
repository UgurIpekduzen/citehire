/* The light and dark themes of the simulated job site, the same rule as the
   CiteHire interface: a saved choice, otherwise the system's setting. It is
   loaded in the head and sets the theme before the first paint, so a dark
   page does not flash light. The choice is kept in this browser only. */
;(function () {
  var KEY = 'apply-sim.theme'
  var root = document.documentElement

  function saved() {
    try {
      var value = window.localStorage.getItem(KEY)
      return value === 'dark' || value === 'light' ? value : null
    } catch (error) {
      return null
    }
  }

  function system() {
    return Boolean(
      window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches,
    )
  }

  function apply() {
    root.dataset.theme = saved() || (system() ? 'dark' : 'light')
  }

  apply()

  // Follow the system while nothing has been chosen.
  if (window.matchMedia) {
    try {
      window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () {
        if (!saved()) apply()
        name()
      })
    } catch (error) {
      // An old browser: the theme stays as it was set.
    }
  }

  function name() {
    var button = document.getElementById('theme-toggle')
    if (!button) return
    var text = root.dataset.theme === 'dark' ? button.dataset.toLight : button.dataset.toDark
    button.setAttribute('aria-label', text)
    button.setAttribute('title', text)
  }

  document.addEventListener('DOMContentLoaded', function () {
    var button = document.getElementById('theme-toggle')
    if (!button) return
    name()
    button.addEventListener('click', function () {
      var next = root.dataset.theme === 'dark' ? 'light' : 'dark'
      root.dataset.theme = next
      try {
        window.localStorage.setItem(KEY, next)
      } catch (error) {
        // Storage closed: the choice holds for this page only.
      }
      name()
    })
  })
})()
