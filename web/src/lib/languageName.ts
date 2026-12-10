// The name of a language in the language of the screen ("İngilizce" on a
// Turkish screen), begun with a capital. A code the browser cannot name is
// given as it is.
export function languageName(code: string, lang: string): string {
  let name: string | undefined
  try {
    name = new Intl.DisplayNames([lang], { type: 'language' }).of(code)
  } catch {
    name = undefined
  }
  if (!name || name === code) return code
  return name.charAt(0).toLocaleUpperCase(lang) + name.slice(1)
}
