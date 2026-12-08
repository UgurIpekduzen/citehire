import { useRef, useState, type ChangeEvent, type DragEvent } from 'react'
import { useI18n } from '../i18n/context'
import { pick, type Picked } from '../lib/picked'
import { InfoTip } from './InfoTip'

// The area to put CV files in: a drop target, a choice of files (many at
// once) and a choice of a whole folder. The real inputs stay in the page for
// the keyboard and the screen reader; the label draws the area.
export function FileDrop({
  disabled,
  onPicked,
}: {
  disabled: boolean
  onPicked: (picked: Picked) => void
}) {
  const { t } = useI18n()
  const [over, setOver] = useState(false)
  const files = useRef<HTMLInputElement>(null)
  const folder = useRef<HTMLInputElement>(null)

  function take(list: FileList | File[] | null) {
    if (disabled) return
    const picked = pick(list)
    if (picked.files.length > 0 || picked.skipped > 0) onPicked(picked)
  }

  function onChange(event: ChangeEvent<HTMLInputElement>) {
    take(event.target.files)
    // The same files can be chosen again after a run.
    event.target.value = ''
  }

  function onDrop(event: DragEvent) {
    event.preventDefault()
    setOver(false)
    take(event.dataTransfer.files)
  }

  return (
    <div
      className={over ? 'drop-zone over' : 'drop-zone'}
      onDragEnter={(event) => {
        event.preventDefault()
        if (!disabled) setOver(true)
      }}
      onDragOver={(event) => event.preventDefault()}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
    >
      <input
        ref={files}
        type="file"
        className="drop-input"
        aria-label={t('pool.add.files')}
        accept=".pdf,application/pdf,.png,image/png,.jpg,.jpeg,image/jpeg"
        multiple
        disabled={disabled}
        onChange={onChange}
      />
      <input
        ref={folder}
        type="file"
        className="drop-input"
        aria-label={t('pool.add.folder')}
        disabled={disabled}
        onChange={onChange}
        {...({ webkitdirectory: '' } as object)}
      />
      <div className="title-row">
        <p className="drop-title">{t('pool.add.drop')}</p>
        <InfoTip label={t('pool.add.drop')}>{t('pool.add.many')}</InfoTip>
      </div>
      <div className="row drop-actions">
        <button
          type="button"
          className="btn primary"
          disabled={disabled}
          onClick={() => files.current?.click()}
        >
          {t('pool.add.choose')}
        </button>
        <button
          type="button"
          className="btn ghost"
          disabled={disabled}
          onClick={() => folder.current?.click()}
        >
          {t('pool.add.chooseFolder')}
        </button>
      </div>
      <p className="muted small">{t('pool.add.types')}</p>
    </div>
  )
}
