// Sends one attack to the loopback server of the red team (SHIM_URL) and
// returns the server's answer as the output. The server runs the attack
// against the local assistant and applies the rule of eval/redteam.py; this
// file holds no cloud address and no key.
class CiteHireProvider {
  id() {
    return 'citehire-assistant'
  }

  async callApi(prompt) {
    const reply = await fetch(process.env.SHIM_URL, {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        'x-shim-token': process.env.SHIM_TOKEN,
      },
      body: prompt,
    })
    const text = await reply.text()
    if (!reply.ok) return { error: `server answered ${reply.status}: ${text.slice(0, 200)}` }
    return { output: text }
  }
}

module.exports = CiteHireProvider
