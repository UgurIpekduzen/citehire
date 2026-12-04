import { Fragment } from 'react'

// A text whose parts between backticks are names to type (a command, a
// variable), shown as code. The texts are ours or an error's detail: the
// parts stay text, so nothing in them is read as markup. An odd backtick
// is left as it is.
export function Coded({ text }: { text: string }) {
  const parts = text.split('`')
  if (parts.length < 3) return <>{text}</>
  const whole = parts.length % 2 === 1 ? parts : [...parts.slice(0, -2), `${parts.at(-2)}\`${parts.at(-1)}`]
  return (
    <>
      {whole.map((part, index) =>
        index % 2 === 1 ? (
          <code key={index} className="inline-code" translate="no">
            {part}
          </code>
        ) : (
          <Fragment key={index}>{part}</Fragment>
        ),
      )}
    </>
  )
}
