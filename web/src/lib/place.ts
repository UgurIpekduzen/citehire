// Tells an online meeting address from a typed place. The server makes the
// address (an https link) and stores it in the same field as a typed place,
// so the screens tell them apart by the shape. Only https counts as a link
// here: it is what the server writes and the only scheme worth opening from
// a page.

const ADDRESS = /^https:\/\/\S+$/i

export function isAddress(place: string): boolean {
  return ADDRESS.test(place.trim())
}
