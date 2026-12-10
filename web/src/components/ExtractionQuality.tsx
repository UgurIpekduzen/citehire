// How well the application reads a posting, kept in the developer's panel of
// the System page, as daily work does not need it (decided 2026-12-08). A
// button measures every set one after the other
// and another downloads the numbers as a report. Inside, one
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
import { ConfirmDialog } from './ConfirmDialog'
import { RankingChecks } from './RankingChecks'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { extractionReport, saveFile, setName as nameOfSet } from '../lib/report'
import { InfoTip } from './InfoTip'

// How often a running measure is read, in seconds: it moves slowly, and
// every read opens a file on the server.
export const MEASURE_SECONDS = 3

// The values of the line of runs are drawn between these two, so a change
// of a few points stays visible and a set at 0.9 is not a flat line.
const LOW = 0.4
const HIGH = 1

// The drawing's own size: close to the width it gets on a narrow screen, so
// the labels of the scale stay readable there.
const WIDTH = 360
const HEIGHT = 120
// Room for the labels at the left and a margin around the points.
const LEFT = 42
const PAD = 8
const MARKS = [LOW, (LOW + HIGH) / 2, HIGH]

function Trend({ runs, label, mark }: { runs: MeasureRun[]; label: string; mark: (value: number) => string }) {
  const span = WIDTH - LEFT - PAD
  const x = (i: number) => LEFT + (runs.length < 2 ? span / 2 : (i / (runs.length - 1)) * span)
  const y = (value: number) => {
    const clipped = Math.min(HIGH, Math.max(LOW, value))
    return HEIGHT - PAD - ((clipped - LOW) / (HIGH - LOW)) * (HEIGHT - 2 * PAD)
  }
  const line = (pick: (run: MeasureRun) => number) =>
    runs.map((run, i) => `${x(i).toFixed(1)},${y(pick(run)).toFixed(1)}`).join(' ')
  return (
    <svg className="quality-trend" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={label}>
      {MARKS.map((value) => (
        <g key={value} aria-hidden="true">
          <line className="quality-grid" x1={LEFT} x2={WIDTH - PAD} y1={y(value)} y2={y(value)} />
          <text className="quality-mark" x={LEFT - 6} y={y(value)}>
            {mark(value)}
          </text>
        </g>
      ))}
      <polyline className="quality-line precision" points={line((r) => r.precision)} />
      <polyline className="quality-line recall" points={line((r) => r.recall)} />
      {runs.map((run, i) => (
        <circle key={run.when} className="quality-dot" cx={x(i)} cy={y(run.recall)} r="3" />
      ))}
    </svg>
  )
}

export function ExtractionQuality({ api, onRunning }: { api: Api; onRunning?: (running: boolean) => void }) {
  const { t, lang, number } = useI18n()
  const { hasToken, forget } = useAuth()
  const [measures, setMeasures] = useState<Measures | null>(null)
  const [refusal, setRefusal] = useState<string | null>(null)
  const [noReport, setNoReport] = useState(false)
  // A stop was pressed and waits for a yes: a run takes up to half an hour.
  const [stopping, setStopping] = useState(false)
  const running = measures?.run.state === 'running'
  // Older answers have no field: those servers cannot say, so it is open.
  const ready = measures?.model_ready !== false

  useEffect(() => {
    onRunning?.(running)
  }, [running, onRunning])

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

  // Every stop button opens the window; only its yes ends the run.
  function askStop() {
    setStopping(true)
  }

  function stop() {
    setStopping(false)
    api
      .stopMeasure()
      .then(read)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) forget()
      })
  }

  function start(name: MeasureName) {
    setRefusal(null)
    setStopping(false)
    api
      .startMeasure(name)
      .then(read)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) forget()
        const code = error instanceof ApiError && error.status === 409 ? error.message : 'other'
        setRefusal(['running', 'busy', 'model', 'missing'].includes(code) ? code : 'other')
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

  const setName = (name: string) => nameOfSet(t, name)

  // Both are read again, so the file holds the numbers of this moment.
  function download() {
    setNoReport(false)
    Promise.all([api.readMeasures(), api.readSignals()])
      .then(([now, signals]) => {
        const today = new Date()
        const stamp = today.toLocaleDateString('sv-SE')
        saveFile(
          `${t('status.report.file')}-${stamp}.md`,
          extractionReport(now, signals, { t, number, lang }, today),
        )
      })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) forget()
        setNoReport(true)
      })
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
            <button type="button" className="btn ghost compact" onClick={askStop}>
              {t('status.quality.stop')}
            </button>
          ) : set.startable ? (
            <button type="button" className="btn ghost compact" disabled={running || !ready} onClick={() => start(set.name as MeasureName)}>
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
                mark={(value) => t('status.quality.pct', { value: number(value * 100, 0) })}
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

  const all = measures.run.set === 'all' ? measures.run : undefined
  // A run no block below shows: of every set, or one the page does not know.
  const outside =
    running && ![...measures.sets, ...measures.checks].some((one) => one.name === measures.run.set)

  return (
    <>
      <section className="card stack" aria-labelledby="quality-title">
        <div className="quality-head tip-anchor">
          <div className="title-row">
            <h2 id="quality-title" className="h2">
              {t('status.quality.title')}
            </h2>
            <InfoTip label={t('status.quality.title')}>
              <ul className="info-points">
                <li>{t('status.quality.text')}</li>
                <li>{t('status.quality.legend')}</li>
                <li>{t('status.quality.warn')}</li>
              </ul>
            </InfoTip>
          </div>
          <div className="quality-actions">
            <button type="button" className="btn ghost compact" disabled={running || !ready} onClick={() => start('all')}>
              {t('status.quality.measureAll')}
            </button>
            <button type="button" className="btn ghost compact" onClick={download}>
              {t('status.report.download')}
            </button>
          </div>
        </div>
        <p className="muted small">{t('status.quality.allTime')}</p>
        {noReport && (
          <p className="notice bad" role="alert">
            {t('status.report.failed')}
          </p>
        )}
        {refusal !== null && (
          <p className="notice bad" role="alert">
            {t(`status.quality.refused.${refusal}` as TextKey)}
          </p>
        )}
        {!ready && !running && (
          <p className="notice" role="status">
            {t('status.quality.nomodel')}
          </p>
        )}
        {outside && (
          <div className="model-pull" role="status">
            {all?.progress?.current ? (
              <>
                <progress max={all.progress.total} value={all.progress.done} aria-label={setName(all.progress.current)} />
                <span className="small">
                  {t('status.quality.runningSet', {
                    set: setName(all.progress.current),
                    index: number(all.progress.index ?? 0),
                    sets: number(all.progress.sets ?? 0),
                    done: number(all.progress.done),
                    total: number(all.progress.total),
                  })}
                </span>
              </>
            ) : (
              <span className="small">{t('status.quality.runningAll')}</span>
            )}
            <button type="button" className="btn ghost compact" onClick={askStop}>
              {t('status.quality.stop')}
            </button>
          </div>
        )}
        {all?.progress?.waiting && (
          <p className="small muted" role="status">
            {t('status.quality.waiting')}
          </p>
        )}
        {all?.state === 'stopped' && (
          <p className="small muted" role="status">
            {t('status.quality.stoppedAll')}
          </p>
        )}
        {all?.state === 'failed' && (
          <p className="small bad-text" role="alert">
            {t('status.quality.failed')}
          </p>
        )}
        <p className="quality-key small muted">
          {(['precision', 'recall'] as const).map((metric) => (
            <span key={metric}>
              <svg viewBox="0 0 24 4" aria-hidden="true">
                <line className={`quality-line ${metric}`} x1="1" x2="23" y1="2" y2="2" />
              </svg>
              {t(`status.quality.${metric}` as TextKey)}
            </span>
          ))}
        </p>
        <ul className="quality-sets">{measures.sets.map(block)}</ul>
      </section>
      <RankingChecks checks={measures.checks} run={measures.run} noise={measures.noise} onStart={start} onStop={askStop} />
      {/* The window leaves by itself when the run ends while it is open. */}
      {stopping && running && (
        <ConfirmDialog
          title={t('status.quality.stop.title')}
          text={t(measures.run.set === 'all' ? 'status.quality.stop.all' : 'status.quality.stop.one')}
          confirm={t('status.quality.stop')}
          cancel={t('status.quality.stop.keep')}
          onConfirm={stop}
          onClose={() => setStopping(false)}
        />
      )}
    </>
  )
}
