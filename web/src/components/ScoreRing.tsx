import { useI18n } from '../i18n/context'

// The score as a ring: the green part is the share of the score (0 to 1).
export function ScoreRing({
  score,
  size = 'normal',
}: {
  score: number
  size?: 'normal' | 'large'
}) {
  const { t, number } = useI18n()
  const percent = Math.round(Math.min(1, Math.max(0, score)) * 100)
  return (
    <span
      role="img"
      aria-label={t('shortlist.score', { score: number(percent) })}
      className={size === 'large' ? 'ring large' : 'ring'}
      style={{ ['--pct' as string]: `${percent}%` }}
    >
      <span className="ring-inner">{number(percent)}</span>
    </span>
  )
}
