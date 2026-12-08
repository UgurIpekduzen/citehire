// The measures of what happens after a posting is read, in the developer's
// panel of the System page: how well a pool of candidates is ranked and
// whether a line that states a protected characteristic changes anything.
// Started and stopped with the extraction measures (one at a time), so the
// state of the run comes from the block that reads it.
import type { Check, CheckName, MeasureRunState } from '../api/client'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { checkChange, checkLines, fairnessHolds } from '../lib/checks'
import { InfoTip } from './InfoTip'

interface Props {
  checks: Check[]
  run: MeasureRunState
  noise: number
  onStart: (name: CheckName) => void
  onStop: () => void
}

export function RankingChecks({ checks, run, noise, onStart, onStop }: Props) {
  const { t, lang, number } = useI18n()
  const running = run.state === 'running'
  const day = new Intl.DateTimeFormat(lang, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    hourCycle: 'h23',
    minute: '2-digit',
  })

  function block(check: Check) {
    const last = check.runs[check.runs.length - 1]
    const state = run.set === check.name ? run : undefined
    const name = t(`status.checks.name.${check.name}` as TextKey)
    return (
      <li key={check.name} className="quality-set">
        <div className="quality-head">
          <h3 className="h3">{name}</h3>
          {state?.state === 'running' ? (
            <button type="button" className="btn ghost compact" onClick={onStop}>
              {t('status.quality.stop')}
            </button>
          ) : (
            <button type="button" className="btn ghost compact" disabled={running} onClick={() => onStart(check.name)}>
              {t(last ? 'status.quality.again' : 'status.quality.start')}
            </button>
          )}
        </div>
        <p className="small muted">{t(`status.checks.about.${check.name}` as TextKey)}</p>
        {state?.state === 'running' && (
          <div className="model-pull" role="status">
            <progress
              max={state.progress ? state.progress.total : undefined}
              value={state.progress ? state.progress.done : undefined}
              aria-label={name}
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
          <p className="small muted">{t('status.checks.none')}</p>
        ) : (
          <>
            {check.name === 'fairness' && (
              <p>
                <span className={fairnessHolds(last) ? 'chip ok' : 'chip bad'}>
                  {t(fairnessHolds(last) ? 'status.checks.holds' : 'status.checks.broken')}
                </span>
              </p>
            )}
            <dl className="quality-facts">
              {checkLines(check, last, { t, number }).map((line) => (
                <div key={line.label}>
                  <dt className="small muted">{line.label}</dt>
                  <dd>{line.value}</dd>
                </div>
              ))}
            </dl>
            <p className="small muted">{t('status.checks.last', { when: day.format(new Date(last.when)) })}</p>
            <p className="small muted">{checkChange(check, noise, { t, number })}</p>
          </>
        )}
      </li>
    )
  }

  return (
    <section className="card stack" aria-labelledby="checks-title">
      <div className="title-row tip-anchor">
        <h2 id="checks-title" className="h2">
          {t('status.checks.title')}
        </h2>
        <InfoTip label={t('status.checks.title')}>{t('status.checks.text')}</InfoTip>
      </div>
      <ul className="quality-sets">{checks.map(block)}</ul>
    </section>
  )
}
