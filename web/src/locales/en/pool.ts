import type { pool as tr } from '../tr/pool'

export const pool: Record<keyof typeof tr, string> = {
  'pool.title': 'CV pool',
  'pool.intro':
    'Each CV is read once. Identity details are stored in a separate, locked area; the agent sees only the anonymous content.',
  'pool.add.title': 'Add a CV',
  'pool.add.hint':
    'The text is processed on your computer. Reading PDFs is not connected yet: paste the CV text or choose a .txt file.',
  'pool.add.textLabel': 'CV text',
  'pool.add.textPlaceholder': 'Paste the CV text here…',
  'pool.add.submit': 'Add to the pool',
  'pool.add.files': 'Choose files (.txt)',
  'pool.add.sample': 'Load the sample pool',
  'pool.add.sampleNote': '5 CVs of synthetic, made-up people.',
  'pool.add.busy': 'Adding…',
  'pool.add.done': '{count} CVs added.',
  'pool.add.updated': '{count} CVs updated.',
  'pool.add.known': '{count} CVs were already in the pool and were not added again.',
  'pool.add.partial': '{done} CVs added, {failed} could not be added.',
  'pool.add.empty': 'Write a CV text or choose a file first.',
  'pool.add.tooLong': 'A CV text can be at most {max} characters.',
  'pool.count.label': 'in the pool',
  'pool.table.label': 'Candidates in the pool',
  'pool.table.candidate': 'Candidate',
  'pool.table.size': 'Size',
  'pool.table.sizeValue': '{count} characters',
  'pool.table.open': 'Show candidate {pseudonym}',
  'pool.empty': 'The pool is empty. Add a CV or load the sample pool.',
  'pool.agent.title': 'What does the agent see?',
  'pool.agent.hint':
    'Placeholders stand in for identity. The CV text stays in its own language.',
  'pool.agent.none': 'Choose a candidate from the list to see the details.',
  'pool.locked.title': 'Locked · the agent cannot access',
  'pool.locked.name': 'Full name',
  'pool.locked.email': 'Email',
  'pool.locked.phone': 'Phone',
  'pool.locked.hint':
    'These details are revealed only when you approve an interview invitation.',
  'pool.next': 'Go to the job',
}
