import {
  useEffect,
  useId,
  useRef,
  useState,
  type InputHTMLAttributes,
  type KeyboardEvent,
  type ReactNode,
  type Ref,
} from 'react'

// A text box that offers a list as a person types (a time zone, a time of
// day), drawn in the theme. The browser's own list (a datalist) was a grey
// system menu the page could not style. It is the combobox pattern of ARIA:
// the arrow keys move in the list, Enter takes the marked item, Escape
// closes the list and leaves the box as typed. What is typed stays the
// value: the list only helps, the form or the server checks it.
//
// The list opens under the box inside the page's own tree, not in a layer
// over the page, so a window around the form keeps its Tab and Escape.

// The most items drawn at once: the list scrolls, and a person narrows it by
// typing (there are about 400 time zones).
const SHOWN = 100

export function SuggestField({
  value,
  onChange,
  options,
  match = 'contains',
  near,
  searchOf = (option) => option,
  fold = (text) => text.toLowerCase(),
  render = (option) => option,
  ref,
  ...input
}: {
  value: string
  onChange: (value: string) => void
  options: string[]
  // How typed text picks items: anywhere in the item, or at its start.
  match?: 'contains' | 'prefix'
  // With nothing typed, the list opens at this item (a time near now).
  near?: string
  // The text an item is found by (the item itself unless told otherwise),
  // how a text is made comparable (lower case unless told otherwise), and
  // how an item is drawn in the list.
  searchOf?: (option: string) => string
  fold?: (text: string) => string
  render?: (option: string) => ReactNode
  ref?: Ref<HTMLInputElement>
} & Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange'>) {
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  // Typed text filters the list; opened by a click or the arrow, the whole
  // list shows, marked at the value.
  const [typed, setTyped] = useState(false)
  const list = useRef<HTMLUListElement>(null)
  const listId = useId()

  // Items whose text starts with what is typed come first ("ist" puts
  // Istanbul before Boa Vista), each group in the list's own order.
  const needle = fold(value.trim())
  const items = (
    typed && needle
      ? [
          ...options.filter((o) => fold(searchOf(o)).startsWith(needle)),
          ...(match === 'prefix'
            ? []
            : options.filter((o) => {
                const text = fold(searchOf(o))
                return text.includes(needle) && !text.startsWith(needle)
              })),
        ]
      : options
  ).slice(0, typed ? SHOWN : options.length)

  function openList() {
    setTyped(false)
    const at = options.indexOf(value)
    setActive(at >= 0 ? at : near ? options.indexOf(near) : -1)
    setOpen(true)
  }

  function pick(item: string) {
    onChange(item)
    setOpen(false)
    setTyped(false)
  }

  function onKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      if (!open) {
        openList()
        return
      }
      const step = event.key === 'ArrowDown' ? 1 : -1
      setActive((i) => Math.min(Math.max(i + step, 0), items.length - 1))
    } else if (event.key === 'Enter' && open && active >= 0 && items[active]) {
      event.preventDefault()
      pick(items[active])
    } else if (event.key === 'Escape' && open) {
      // Only the list closes: a window around the form stays open.
      event.stopPropagation()
      setOpen(false)
    }
  }

  // The marked item stays in sight as the arrows move it.
  useEffect(() => {
    if (!open || active < 0) return
    list.current?.children[active]?.scrollIntoView?.({ block: 'nearest' })
  }, [open, active])

  const shown = open && items.length > 0
  return (
    <span className="suggest">
      <input
        {...input}
        ref={ref}
        className={input.className ?? 'text-input'}
        role="combobox"
        aria-expanded={shown}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={shown && active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        value={value}
        onChange={(event) => {
          onChange(event.target.value)
          setTyped(true)
          setActive(0)
          setOpen(true)
        }}
        onClick={() => (open ? setOpen(false) : openList())}
        onKeyDown={onKey}
        onBlur={(event) => {
          setOpen(false)
          input.onBlur?.(event)
        }}
      />
      {shown && (
        <ul ref={list} id={listId} role="listbox" className="suggest-list">
          {items.map((item, i) => (
            <li
              key={item}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={item === value ? 'suggest-item current' : 'suggest-item'}
              // Pressed before the box loses the focus, so the box keeps it.
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => pick(item)}
            >
              {render(item)}
            </li>
          ))}
        </ul>
      )}
    </span>
  )
}
