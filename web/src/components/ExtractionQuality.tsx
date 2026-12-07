// How well the application reads a posting, kept on the System page: one
// block for each measured set with its last numbers, what moved since the
// run before, a small line of the last runs and the button that measures
// again on the local model. The numbers come from `GET /measures` (no
// posting text is kept there); a person starts a measure here and never
// types a command (decided 2026-12-07).
import { useCallback, useEffect, useState } from 'react'
import {
  ApiError,
  type Api,
  type MeasureMove,
  type MeasureName,
  type MeasureRun,
  type MeasureSet,
  type Measures,
} from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'

// How often a running measure is read, in seconds: it moves slowly, and
// every read opens a file on the server.
export const MEASURE_SECONDS = 3

// The values of the line of runs are drawn between these two, so a change
// of a few points stays visible and a set at 0.9 is not a flat line.
const LOW = 0.4
const HIGH = 1

function Trend({ runs, label }: { runs: MeasureRun[]; label: string }) {
  const width = 120
  const height = 32
  const x = (i: number) => (runs.length < 2 ? width / 2 : (i / (runs.length - 1)) * (width - 8) + 4)
  const y = (value: number) => {
    const clipped = Math.min(HIGH, Math.max(LOW, value))
    return height - 4 - ((clipped - LOW) / (HIGH - LOW)) * (height - 8)
  }
  const line = (pick: (run: MeasureRun) => number) =>
    runs.map((run, i) => `${x(i).toFixed(1)},${y(pick(run)).toFixed(1)}`).join(' ')
  return (
    <svg className="quality-trend" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <polyline className="quality-line precision" points={line((r) => r.precision)} />
      <polyline className="quality-line recall" points={line((r) => r.recall)} />
      {runs.map((run, i) => (
        <circle key={run.when} className="quality-dot" cx={x(i)} cy={y(run.recall)} r="2" />
      ))}
    </svg>
  )
}

export function ExtractionQuality({ api }: { api: Api }) {
  const { t, lang, number } = useI18n()
  const { hasToken, forget } = useAuth()
  const [measures, setMeasures] = useState<Measures | null>(null)
  const [refusal, setRefusal] = useState<string | null>(null)
  const running = measures?.run.state === 'running'

  const read = useCallback(() => {
    api
      .readMeasures()
      .then(setMeasures)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) forget()
        setMeasures(null)
      })
  }, [api, forget])

  useEffect(() => {
    if (hasToken) read()
  }, [hasToken, read])

  // While a measure runs its progress is read every few seconds.
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(read, MEASURE_SECONDS * 1000)
    return () => window.clearInterval(timer)
  }, [running, read])

  // The team panel above shows the key gate; this block waits for the key.
  if (!hasToken || measures === null) return null

  function stop() {
    api
      .stopMeasure()
      .then(read)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) forget()
      })
  }

  function start(name: MeasureName) {
    setRefusal(null)
    api
      .startMeasure(name)
      .then(read)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) forget()
        const code = error instanceof ApiError && error.status === 409 ? error.message : 'other'
        setRefusal(['running', 'busy', 'missing'].includes(code) ? code : 'other')
      })
  }

  const percent = (value: number) => t('status.quality.pct', { value: number(value * 100, 1) })
  const day = new Intl.DateTimeFormat(lang, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    hourCycle: 'h23',
    minute: '2-digit',
  })

  function setName(name: string): string {
    const key = `status.quality.set.${name}` as TextKey
    const text = t(key)
    // A set the page has no name for (a new one) shows the name it has.
    return text === key ? name : text
  }

  function moveText(move: MeasureMove): string {
    return t('status.quality.moved', {
      group: move.group === 'all' ? t('status.quality.all') : move.group,
      metric: t(`status.quality.${move.metric}` as TextKey).toLowerCase(),
      before: percent(move.before),
      after: percent(move.after),
    })
  }

  function change(set: MeasureSet) {
    if (set.runs.length < 2) return <p className="small muted">{t('status.quality.first')}</p>
    if (set.moved.length === 0) return <p className="small muted">{t('status.quality.same')}</p>
    return (
      <ul className="small quality-moves">
        {set.moved.map((move) => (
          <li key={`${move.group}-${move.metric}`} className={move.after < move.before ? 'bad-text' : 'ok-text'}>
            {moveText(move)}
          </li>
        ))}
      </ul>
    )
  }

  function block(set: MeasureSet) {
    const last = set.runs[set.runs.length - 1]
    const mine = measures?.run.set === set.name
    const state = mine ? measures?.run : undefined
    return (
      <li key={set.name} className="quality-set">
        <div className="quality-head">
          <h3 className="h3">{setName(set.name)}</h3>
          {state?.state === 'running' ? (
            <button type="button" className="btn ghost compact" onClick={stop}>
              {t('status.quality.stop')}
            </button>
          ) : set.startable ? (
            <button type="button" className="btn ghost compact" disabled={running} onClick={() => start(set.name as MeasureName)}>
              {t(last ? 'status.quality.again' : 'status.quality.start')}
            </button>
          ) : (
            <span className="small muted">{t('status.quality.missing')}</span>
          )}
        </div>
        {state?.state === 'running' && (
          <div className="model-pull" role="status">
            <progress
              max={state.progress ? state.progress.total : undefined}
              value={state.progress ? state.progress.done : undefined}
              aria-label={setName(set.name)}
            />
            <span className="small">
              {state.progress
                ? t('status.quality.running', {
                    done: number(state.progress.done),
                    total: number(state.progress.total),
                    left: state.progress.left,
                  })
                : t('status.quality.starting')}
            </span>
          </div>
        )}
        {state?.state === 'running' && state.progress?.waiting && (
          <p className="small muted" role="status">
            {t('status.quality.waiting')}
          </p>
        )}
        {state?.state === 'stopped' && (
          <p className="small muted" role="status">
            {t('status.quality.stopped')}
          </p>
        )}
        {state?.state === 'failed' && (
          <p className="small bad-text" role="alert">
            {t('status.quality.failed')}
          </p>
        )}
        {last === undefined ? (
          <p className="small muted">{t('status.quality.none')}</p>
        ) : (
          <>
            <div className="quality-numbers">
              <dl className="quality-facts">
                {(['precision', 'recall', 'importance', 'years'] as const).map((key) => (
                  <div key={key}>
                    <dt className="small muted">{t(`status.quality.${key}` as TextKey)}</dt>
                    <dd>{percent(last[key])}</dd>
                  </div>
                ))}
              </dl>
              <Trend
                runs={set.runs}
                label={t('status.quality.trend', { set: setName(set.name), count: number(set.runs.length) })}
              />
            </div>
            <p className="small muted">
              {t('status.quality.last', {
                when: day.format(new Date(last.when)),
                postings: number(last.postings),
                repeat: number(last.repeat),
              })}
            </p>
            {change(set)}
          </>
        )}
      </li>
    )
  }

  return (
    <section className="card stack" aria-labelledby="quality-title">
      <h2 id="quality-title" className="h2">
        {t('status.quality.title')}
      </h2>
      <p className="muted small">{t('status.quality.text')}</p>
      <p className="muted small">{t('status.quality.legend')}</p>
      <p className="muted small">{t('status.quality.warn')}</p>
      {refusal !== null && (
        <p className="notice bad" role="alert">
          {t(`status.quality.refused.${refusal}` as TextKey)}
        </p>
      )}
      {running && !measures.sets.some((set) => set.name === measures.run.set) && (
        <div className="model-pull" role="status">
          <span className="small">{t('status.quality.runningAll')}</span>
          <button type="button" className="btn ghost compact" onClick={stop}>
            {t('status.quality.stop')}
          </button>
        </div>
      )}
      <ul className="quality-sets">{measures.sets.map(block)}</ul>
    </section>
  )
}
