import test from 'node:test'
import assert from 'node:assert/strict'
import { applyImportedBlocks, blockPreview, canApplyImport, diffNeedsConfirmation, importedModulesToForm, slugForFile } from './contentImport.js'

test('append keeps current blocks; replace needs confirmation', () => {
  const cur = [{ type: 'paragraph', text: 'a' }]
  const add = [{ type: 'divider' }]
  assert.deepEqual(applyImportedBlocks(cur, add, 'append'), [...cur, ...add])
  assert.throws(() => applyImportedBlocks(cur, add, 'replace', false))
  assert.deepEqual(applyImportedBlocks(cur, add, 'replace', true), add)
  assert.equal(cur.length, 1) // never mutated
})

test('apply is only offered for a clean result with blocks', () => {
  assert.equal(canApplyImport({ ok: true, blocks: [{}] }), true)
  assert.equal(canApplyImport({ ok: false, blocks: [{}] }), false)
  assert.equal(canApplyImport({ ok: true, blocks: [] }), false)
  assert.equal(canApplyImport(null), false)
})

test('block preview is plain text and short', () => {
  assert.equal(blockPreview({ type: 'paragraph', text: 'Hi <strong>there</strong> &amp; you' }), 'Hi there & you')
  assert.equal(blockPreview({ type: 'reflection', prompts: ['Why?'] }), 'Why?')
  assert.ok(blockPreview({ type: 'paragraph', text: 'x'.repeat(200) }).length <= 90)
})

test('imported curriculum keeps ids and what the import does not carry', () => {
  const current = [{ id: 1, title: 'M', assessment: { questions: [1] }, lessons: [{ id: 10, title: 'L', isPreview: true, thumbnail: { id: 5 }, transcript: 'T' }] }]
  const imported = [
    { id: 1, title: 'M2', lessons: [{ id: 10, title: 'L2', content: [{ type: 'divider' }] }, { title: 'New' }] },
    { title: 'Added', assessment: null, lessons: [] },
  ]
  const form = importedModulesToForm(imported, current)
  assert.equal(form[0].id, 1)
  assert.deepEqual(form[0].assessment, { questions: [1] }) // omitted -> kept
  assert.equal(form[0].lessons[0].id, 10)
  assert.equal(form[0].lessons[0].isPreview, true)
  assert.deepEqual(form[0].lessons[0].thumbnail, { id: 5 })
  assert.equal(form[0].lessons[0].transcript, 'T')
  assert.equal(form[0].lessons[1].id, undefined)
  assert.ok(form[0].lessons[1]._uid)
  assert.equal(form[0].lessons[1].isPreview, false)
  assert.ok(form[1]._uid && form[1].assessment === null)
})

test('removals need confirmation; file names are safe', () => {
  assert.equal(diffNeedsConfirmation({ lessonsRemoved: [], modulesRemoved: [] }), false)
  assert.equal(diffNeedsConfirmation({ lessonsRemoved: [{ id: 1 }], modulesRemoved: [] }), true)
  assert.equal(slugForFile('Privacy Policy (2026)!'), 'privacy-policy-2026')
  assert.equal(slugForFile('***'), 'export')
})

test('fields left out of the file keep the draft value for this course\'s lessons', () => {
  const current = [{ id: 1, title: 'M', lessons: [{ id: 10, title: 'L', summary: 'S', content: [{ type: 'paragraph', text: 'draft' }], externalUrl: 'https://v', articleSlug: 'a' }] }]
  const kept = importedModulesToForm([{ id: 1, title: 'M', lessons: [{ id: 10, title: 'L2', contentKept: true, content: [{ type: 'paragraph', text: 'saved' }] }] }], current)[0].lessons[0]
  assert.equal(kept.title, 'L2')
  assert.deepEqual(kept.content, [{ type: 'paragraph', text: 'draft' }]) // the unsaved draft, not the saved copy
  assert.equal(kept.summary, 'S')
  assert.equal(kept.externalUrl, 'https://v')
  assert.equal(kept.articleSlug, 'a')
  const cleared = importedModulesToForm([{ id: 1, title: 'M', lessons: [{ id: 10, title: 'L', summary: '', content: [] }] }], current)[0].lessons[0]
  assert.equal(cleared.summary, '')
  assert.deepEqual(cleared.content, [])
  const fresh = importedModulesToForm([{ title: 'N', lessons: [{ title: 'New' }] }], current)[0].lessons[0]
  assert.deepEqual(fresh.content, [])
  assert.equal(fresh.summary, '')
})
