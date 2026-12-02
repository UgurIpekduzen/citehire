import type { shortlist as tr } from '../tr/shortlist'

export const shortlist: Record<keyof typeof tr, string> = {
  'shortlist.title': 'Shortlist',
  'shortlist.intro':
    'We looked at all {total} candidates in the pool. Next to each result is a quote from the CV that shows why.',
  'shortlist.introApplicants':
    'Showing the {count} applicants among the {total} CVs in the pool. Next to each result is a quote from the CV that shows why.',
  'shortlist.top': 'Top {count} Candidates',
  'shortlist.scope.label': 'Whose CVs to show',
  'shortlist.scope.all': 'All CVs ({count})',
  'shortlist.scope.applicants': 'Applicants ({count})',
  'shortlist.applied': 'Applied',
  'shortlist.check.done': 'Years decided',
  'shortlist.check.chip': 'Check the years: {skills}',
  'shortlist.check.note': 'This requirement shows as met, but the years asked do not show in a sentence or job about it. Open the candidate card and check.',
  'shortlist.partly.chip': 'Read in part',
  'shortlist.apart.chip': 'Dates apart',
  'shortlist.apart.note': 'A date in this CV stands apart from every job: check the years on the card, a requirement of years may show as unknown.',
  'shortlist.partly.note': 'This CV file was not read cleanly: check the content, the score may rest on less than the file holds.',
  'shortlist.showAll': 'Show all ({total})',
  'shortlist.showTop': 'Show only the top {count} candidates',
  'shortlist.loading':
    'Evaluating the candidates. The first time, the model runs for every CV; this can take about a minute.',
  'shortlist.none.title': 'No Job Selected',
  'shortlist.none.text':
    'The shortlist is made for a job whose requirements you approved.',
  'shortlist.none.go': 'Go to the job',
  'shortlist.emptyPool': 'The pool is empty. Add CVs first.',
  'shortlist.unapproved.title': 'The requirements are not approved yet',
  'shortlist.unapproved.text':
    'The ranking below uses the extracted list. Go back to the job screen to approve or correct it.',
  'shortlist.unapproved.go': 'Back to the job',
  'shortlist.score': 'Score {score}',
  'shortlist.required': 'Required {met}/{total}',
  'shortlist.unknown': '{count} unclear',
  'shortlist.met': 'Met: {skills}',
  'shortlist.noneMet': 'No evidence was found for any requirement.',
  'shortlist.quote': '“{quote}” · {skill}',
  'shortlist.card': 'Open the card',
  'shortlist.card.label': 'Open the card of {pseudonym}',
  'shortlist.refreshing': 'Showing the results of the earlier scan, updating…',
  'shortlist.refreshFailed': 'The results below are from the earlier scan; they could not be refreshed.',
  'shortlist.how.title': 'Method',
  'shortlist.how.scan': 'Scan · {count} candidates in the pool',
  'shortlist.how.score':
    'Scoring · {candidates} candidates scored against {requirements} requirements',
  'shortlist.how.evidence':
    'Evidence · {quoted} of {claims} claims come with a quote from the CV',
  'shortlist.how.time': '{seconds} seconds · your data did not leave your computer',
  'shortlist.how.weights':
    'A required requirement weighs {required}, a preferred one {preferred}.',
}
