import type { pool as tr } from '../tr/pool'

export const pool: Record<keyof typeof tr, string> = {
  'pool.title': 'CV pool',
  'pool.intro':
    'Each CV is read once. Identity details are stored in a separate, locked area; the agent sees only the anonymous content.',
  'pool.add.title': 'Add a CV',
  'pool.add.hint':
    'Files are processed on your computer. Choose a .pdf, .png or .jpg file: every page is read by the reading model, which takes a few seconds a page.',
  'pool.add.files': 'Choose files (.pdf, .png, .jpg)',
  'pool.add.reading': 'Reading {name}… {seconds} s',
  'pool.add.busy': 'Adding…',
  'pool.add.done': '{count} CVs added.',
  'pool.add.updated': '{count} CVs updated.',
  'pool.add.known': '{count} CVs were already in the pool and were not added again.',
  'pool.add.partial': '{done} CVs added, {failed} could not be added.',
  'pool.table.label': 'Candidates in the pool',
  'pool.table.candidate': 'Candidate',
  'pool.table.size': 'Size',
  'pool.table.sizeValue': '{count} characters',
  'pool.table.output': 'Output',
  'pool.table.inspect': 'Inspect',
  'pool.table.inspectLabel': 'Inspect the output of candidate {pseudonym}',
  'pool.empty': 'The pool is empty. Add a CV file.',
  'pool.agent.title': 'What does the agent see?',
  'pool.agent.hint':
    'Placeholders ([NAME], [EMAIL], [PHONE], [LINK]) stand in for identity. The agent and the scoring see only this text; the CV text stays in its own language.',
  'pool.dialog.close': 'Close',
  'pool.zoom.in': 'Zoom in',
  'pool.zoom.out': 'Zoom out',
  'pool.zoom.reset': 'Back to the original size',
  'pool.zoom.value': '{percent}%',
  'pool.locked.title': 'Locked · the agent cannot access',
  'pool.locked.name': 'Full name',
  'pool.locked.email': 'Email',
  'pool.locked.phone': 'Phone',
  'pool.locked.hint':
    'These details are revealed only when you approve an interview invitation.',
  'pool.next': 'Go to the job',
}
