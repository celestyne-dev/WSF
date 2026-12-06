import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { sameContent, stableStringify, wordCountOfBlocks } from './editorState.js'
import { DRAFT_TTL_MS, clearDraft, draftKey, loadDraft, saveDraft } from './editorDrafts.js'
import { describeSaveError } from './editorErrors.js'
import { cleanLines, listFieldProblem } from './lineList.js'
import { programFormToPayload } from './learningProgramPayload.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

function fakeStorage({ failWrites = false } = {}) {
  const data = new Map()
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => {
      if (failWrites) throw Object.assign(new Error('QuotaExceededError'), { name: 'QuotaExceededError' })
      data.set(k, String(v))
    },
    removeItem: (k) => data.delete(k),
    data,
  }
}

test('structural comparison: key order ignored, nested changes and reordering detected', () => {
  const blocks = [{ type: 'paragraph', text: 'A' }, { type: 'list', items: ['x', 'y'] }]
  assert.equal(stableStringify({ b: 1, a: { d: [1, 2], c: null } }), stableStringify({ a: { c: null, d: [1, 2] }, b: 1 }))
  assert.ok(sameContent({ content: blocks, hero: undefined }, { content: JSON.parse(JSON.stringify(blocks)) }))
  assert.ok(!sameContent({ content: blocks }, { content: [blocks[1], blocks[0]] })) // reorder is a change
  assert.ok(!sameContent({ content: blocks }, { content: [blocks[0], { type: 'list', items: ['x', 'z'] }] })) // nested edit
  assert.ok(!sameContent({ content: blocks }, { content: blocks.slice(0, 1) })) // deletion
  assert.equal(wordCountOfBlocks([{ type: 'paragraph', text: 'Hello <strong>bold</strong> world' }, { type: 'list', items: ['one two'] }]), 5)
})

test('draft safety copy: per account and record, survives a reload, expires, never throws on a full storage', () => {
  globalThis.window = { sessionStorage: fakeStorage() }
  const key = draftKey(7, 'page', 5)
  assert.equal(key, 'wsf-editor-draft:7:page:5')
  assert.equal(draftKey(null, 'page', 5), null) // no account, no copy
  assert.notEqual(draftKey(8, 'page', 5), key)
  assert.equal(saveDraft(key, { content: [1, 2, 3] }, '2026-12-01T10:00:00Z'), true)
  const back = loadDraft(key)
  assert.deepEqual(back.form, { content: [1, 2, 3] })
  assert.equal(back.baseVersion, '2026-12-01T10:00:00Z')
  assert.equal(loadDraft(draftKey(8, 'page', 5)), null) // another account sees nothing
  assert.equal(loadDraft(key, Date.now() + DRAFT_TTL_MS + 1), null) // expired copies are removed
  saveDraft(key, { content: [] })
  clearDraft(key)
  assert.equal(loadDraft(key), null)
  globalThis.window = { sessionStorage: fakeStorage({ failWrites: true }) }
  assert.equal(saveDraft(key, { content: ['big'] }), false) // quota: reported, not thrown
  globalThis.window = {}
  assert.equal(saveDraft(key, {}), false)
  delete globalThis.window
  // Stored only in sessionStorage, never localStorage, and never auth data.
  const code = read('./editorDrafts.js').split('\n').filter((l) => !l.trim().startsWith('//')).join('\n')
  assert.match(code, /window\.sessionStorage/)
  assert.doesNotMatch(code, /localStorage|accessToken|password|auth/i)
})

test('every failure mode keeps the draft and says so accurately', () => {
  const r = (status, error) => ({ response: { status, data: { error } } })
  assert.match(describeSaveError({}).message, /network problem/)
  const conflict = describeSaveError(r(409, { code: 'edit_conflict', message: 'Changed', details: { currentUpdatedAt: 't2', updatedBy: 'Ada' } }))
  assert.deepEqual(conflict.conflict, { currentUpdatedAt: 't2', updatedBy: 'Ada' })
  assert.match(describeSaveError(r(401, {})).message, /sign-in has expired.*still here/)
  assert.match(describeSaveError(r(413, {})).message, /larger than the server accepts/)
  assert.match(describeSaveError(r(429, {})).message, /Too many requests/)
  assert.match(describeSaveError(r(500, {})).message, /server error 500/)
  const v = describeSaveError(r(422, { message: 'Validation failed.', details: { learning_outcomes: ['Longer than maximum length 12.'] } }))
  assert.deepEqual(v.fieldErrors, { learningOutcomes: 'Longer than maximum length 12.' })
  for (const status of [400, 401, 403, 409, 413, 422, 429, 500]) {
    assert.ok(describeSaveError(r(status, {})).message.length > 10)
  }
})

test('learning outcomes: live count, the 12 limit and line length are checked before saving; blank lines ignored', () => {
  const thirteen = Array.from({ length: 13 }, (_, i) => `Outcome ${i + 1}`)
  assert.match(listFieldProblem(thirteen, { maxItems: 12, maxLength: 300, label: 'Learning outcomes' }), /at most 12 \(you have 13\)/)
  assert.equal(listFieldProblem([...thirteen.slice(0, 12), '', '  '], { maxItems: 12, maxLength: 300, label: 'L' }), null)
  assert.match(listFieldProblem(['x'.repeat(301)], { maxItems: 12, maxLength: 300, label: 'L' }), /item 1 is 301 characters/)
  assert.deepEqual(cleanLines([' a ', '', 'b', '   ']), ['a', 'b'])
  const payload = programFormToPayload({ title: 'C', learningOutcomes: ['First', '', ' Second '], skills: ['', 'Skill'], prerequisites: ['', 'Pre'] })
  assert.deepEqual(payload.learningOutcomes, ['First', 'Second'])
  assert.deepEqual(payload.skills, ['Skill'])
  assert.deepEqual(payload.prerequisites, ['Pre'])
  const editor = read('../pages/admin/AdminLearningProgramEditor.jsx')
  assert.doesNotMatch(editor, /'skills', e\.target\.value\.split\('\\n'\)\.slice/) // skills are no longer silently cut to 12
  assert.match(editor, /maxItems=\{LIMITS\.learningOutcomes\}/)
})

test('page editor: review never replaces the draft; saves never overwrite newer typing', () => {
  const src = read('../pages/admin/AdminPageEditor.jsx')
  const review = src.slice(src.indexOf('async function handleMarkReviewed'), src.indexOf('async function loadNewerVersion'))
  assert.doesNotMatch(review, /setForm|setBaseline|toForm/) // the production defect
  assert.match(review, /if \(dirty \|\| busyRef\.current\) return/)
  assert.match(src, /disabled=\{reviewing \|\| saving \|\| dirty \|\| !!conflict\}/)
  assert.match(src, /setForm\(\(current\) => \(sameContent\(comparable\(current\), comparable\(submitted\)\) \? savedForm : current\)\)/)
  assert.match(src, /useUnsavedChangesGuard\(dirty/)
  assert.match(src, /if \(busyRef\.current\) return false/) // no concurrent saves
  assert.doesNotMatch(src, /handleSave\('draft'\)/) // "Save" no longer unpublishes a live page
  assert.match(src, /Your changes were saved, but/) // partial success is reported as such
  const api = read('../api/pages.js')
  assert.match(api, /suppressAuthRedirect: true/) // an expired session never reloads the editor away
  assert.match(api, /expectedUpdatedAt/)
})

test('loading a revision fills only editable fields, keeps the route and drops deleted images', async () => {
  const { revisionToForm } = await import('./pageRevisions.js')
  const current = { title: 'Now', slug: 'cookies', internalName: '', subtitle: 'Now', content: [], heroMedia: { id: 3 }, effectiveDate: '2026-12-01', seoTitle: '', seoDescription: 'now', seoCanonical: '', seoOgMedia: null }
  const data = { title: 'Then', slug: 'hacked', status: 'draft', subtitle: 'Then', internal_name: 'Old', effective_date: '2025-01-01',
    hero_media_id: 9, seo: { description: 'then', ogImageMediaId: 8 },
    content: [{ type: 'paragraph', text: 'A' }, { type: 'image', media: { id: 7 }, alt: 'x' }] }
  const form = revisionToForm(data, { hero: true, ogImage: false, blocks: [1] }, current)
  assert.equal(form.slug, 'cookies') // route never restored
  assert.equal('status' in form, false) // status never restored
  assert.equal(form.title, 'Then')
  assert.equal(form.effectiveDate, '2025-01-01')
  assert.equal(form.heroMedia, null) // deleted image left empty
  assert.deepEqual(form.seoOgMedia, { id: 8 })
  assert.equal(form.content[1].media, null)
  assert.equal(form.content[1].alt, 'x')
  const panel = read('../components/cms/PageRevisionPanel.jsx')
  assert.match(panel, /disabled=\{dirty \|\| changed\.length === 0\}/) // not over unsaved work
  assert.match(panel, /Nothing changes on the site until you press Save/)
})

test('article editor: workflow actions never replace unsaved edits; drafts keep the saved workflow state', async () => {
  const { articleComparable, restoreArticleDraft } = await import('./articleEditorState.js')
  const saved = { title: 'A', content: [{ type: 'paragraph', text: 'x' }], status: 'in_review', scheduledAt: null, approvedAt: null, approvedByName: null }
  // A workflow change alone is not an unsaved edit...
  assert.ok(sameContent(articleComparable(saved), articleComparable({ ...saved, status: 'approved' })))
  // ...but a content change is.
  assert.ok(!sameContent(articleComparable(saved), articleComparable({ ...saved, title: 'B' })))
  // A recovered draft brings back content, never a stale status.
  const restored = restoreArticleDraft({ ...saved, title: 'Draft title', status: 'draft' }, { ...saved, status: 'approved', approvedByName: 'Ed' })
  assert.equal(restored.title, 'Draft title')
  assert.equal(restored.status, 'approved')
  assert.equal(restored.approvedByName, 'Ed')
  const editor = read('../pages/admin/AdminArticleEditor.jsx')
  assert.match(editor, /if \(dirty\) \{\s*toast\.error\('Save your changes first/) // workflow refused while dirty
  assert.match(editor, /setForm\(\(cur\) => \(sameContent\(cur, submitted\) \? savedForm : cur\)\)/) // no stale overwrite
  assert.doesNotMatch(editor, /setForm\(toForm\(saved\)\)/)
  assert.match(editor, /useUnsavedChangesGuard\(dirty/)
  assert.match(editor, /draftKey\(userId, 'article', id\)/)
  const panel = read('../components/cms/ArticleWorkflowPanel.jsx')
  assert.doesNotMatch(panel, /disabled=\{busy\}/) // every action honours disabledReason
  const api = read('../api/articles.js')
  assert.match(api, /expectedUpdatedAt \? \{ \.\.\.payload, expectedUpdatedAt \}/)
  assert.match(api, /apiClient\.put\(`\/articles\/\$\{slug\}`, body, EDITOR_REQUEST\)/)
})

test('course editor: one guard for details + curriculum, versioned saves, status kept on save', () => {
  const src = read('../pages/admin/AdminLearningProgramEditor.jsx')
  assert.match(src, /const dirty = formDirty \|\| curriculumDirty/)
  assert.match(src, /useUnsavedChangesGuard\(dirty/)
  assert.match(src, /draftKey\(userId, 'learning-program', id\)/)
  assert.match(src, /expectedVersion: overwrite \? null : version/) // curriculum version token
  assert.match(src, /inert=\{saving\}/) // no edits while a save that creates lesson ids is in flight
  assert.doesNotMatch(src, /setModules\(modulesToForm\(saved\)\)/) // a details save never resets the curriculum
  assert.doesNotMatch(src, /<select value=\{form\.status\}/) // no status menu that the buttons ignored
  assert.match(src, /handleSave\(\)\} disabled=\{saving \|\| !formDirty/) // "Save changes" keeps the saved status
  const api = read('../api/learning.js')
  assert.match(api, /expectedCurriculumVersion: expectedVersion/)
  assert.match(api, /toCurriculumPayload\(modules, options\), EDITOR_REQUEST\)/)
})

test('Studio record editors: one guard and safety copy; "Save changes" never takes a live record offline', () => {
  const hook = read('../hooks/useStudioEditorSafety.jsx')
  assert.match(hook, /useUnsavedChangesGuard\(dirty/)
  assert.match(hook, /clearDraft\(keyRef\.current\)/) // a successful save clears the safety copy
  assert.match(hook, /status: current\.status/) // a browser copy never restores the workflow status
  assert.doesNotMatch(hook, /token|password/i)

  const actions = read('../components/cms/PublishingActions.jsx')
  assert.match(actions, /onClick=\{\(\) => onSave\(undefined\)\}/) // existing record: keep the saved status
  assert.match(actions, /window\.confirm\(offlineConfirm \|\| `Take \$\{recordLabel\} offline\?/) // taking it offline is always confirmed
  assert.match(actions, /if \(isNew\)/) // "Save draft" only appears for a new record

  const withActions = ['Author', 'CirclePlan', 'Event', 'Job', 'LearningPath', 'Opportunity', 'Organization', 'Person', 'Product', 'Resource', 'Series', 'Topic']
  for (const name of withActions) {
    const src = read(`../pages/admin/Admin${name}Editor.jsx`)
    assert.match(src, /useStudioEditorSafety\(/, name)
    assert.match(src, /<PublishingActions/, name)
    assert.match(src, /safety\.markLoaded\(/, name)
    assert.match(src, /safety\.markSaved\(/, name)
    assert.match(src, /sameContent\(cur, submitted\)/, `${name}: a save never overwrites newer typing`)
    assert.doesNotMatch(src, /<select[^>]*value=\{form\.status\}/, `${name}: no ignored status select`)
  }
  const pageLike = ['Advertise', 'CommunityPage', 'Footer', 'HomepageBuilder', 'WomenHistory', 'MentorshipProgramEditor', 'SponsorEditor', 'Navigation']
  for (const name of pageLike) {
    const src = read(`../pages/admin/Admin${name}.jsx`)
    assert.match(src, /useStudioEditorSafety\(/, name)
    assert.match(src, /\{safety\.ui\}/, name)
  }
  assert.match(read('../pages/admin/AdminNavigation.jsx'), /safety\.markSaved\(\(prev\) => mergeMenus/) // one menu saved, others stay unsaved
  for (const name of ['Advertise', 'CommunityPage']) {
    assert.match(read(`../pages/admin/Admin${name}.jsx`), /Save your changes first: publishing or unpublishing applies to the saved page/, name)
  }
})

test('article revisions: only the writing is restored; status, slug, workflow and byline are kept; deleted images are dropped', async () => {
  const { revisionToArticleForm, restorableArticleValues } = await import('./articleRevisions.js')
  const current = { title: 'Now', slug: 'now-slug', status: 'published', authorSlug: 'ada', scheduledAt: null, topicSlugs: ['t'],
    content: [{ type: 'paragraph', text: 'new' }], heroMedia: { id: 4 }, seoOgMedia: { id: 5 }, seoTitle: 'Now SEO', aiInvolvement: 'none' }
  const old = { title: 'Then', slug: 'then-slug', status: 'draft', authorSlug: 'grace', topicSlugs: [], subtitle: 'Sub', excerpt: 'Ex', sources: [],
    content: [{ type: 'image', media: { id: 9 } }, { type: 'paragraph', text: 'old' }], heroMedia: { id: 7 }, seoOgMedia: { id: 8 },
    seoTitle: 'Then SEO', seoDescription: '', seoCanonical: '', aiInvolvement: 'generated' }
  const next = revisionToArticleForm(old, { hero: true, ogImage: false, blocks: [0] }, current)
  assert.equal(next.title, 'Then'); assert.equal(next.subtitle, 'Sub'); assert.equal(next.seoTitle, 'Then SEO')
  assert.deepEqual(next.content, [{ type: 'image', media: null }, { type: 'paragraph', text: 'old' }])
  assert.equal(next.heroMedia, null); assert.deepEqual(next.seoOgMedia, { id: 8 })
  for (const kept of ['slug', 'status', 'authorSlug', 'topicSlugs', 'scheduledAt', 'aiInvolvement']) assert.deepEqual(next[kept], current[kept], kept)
  assert.equal(restorableArticleValues({ heroMedia: { id: 3, mediaPath: '/x' } }).heroMedia, 3) // compared by id only
  const editor = read('../pages/admin/AdminArticleEditor.jsx')
  assert.match(editor, /<ArticleRevisionPanel[\s\S]*dirty=\{dirty\}/) // loading is refused while there are unsaved edits
})

test('record editors with the most writing send their version and show a conflict instead of overwriting', () => {
  const hook = read('../hooks/useStudioEditorSafety.jsx')
  assert.match(hook, /body\?\.code !== 'edit_conflict'/)
  assert.match(hook, /Your changes are still here and have not been saved/)
  const editors = {
    Person: 'updatePerson(id, payload, safety.version)', Author: 'updateAuthor(id, payload, safety.version)',
    Event: 'updateEvent(id, payload, safety.version)', Resource: 'updateResource(id, payload, safety.version)',
    Organization: 'updateOrganization(id, payload, safety.version)', LearningPath: 'saveAdminLearningPath(isNew ? null : id, { ...form, status }, safety.version)',
    Newsletter: 'updateNewsletterIssue(slugParam, payload, safety.version)',
  }
  for (const [name, call] of Object.entries(editors)) {
    const src = read(`../pages/admin/Admin${name}Editor.jsx`)
    assert.ok(src.includes(call), name)
    assert.match(src, /safety\.handleConflict\(err\)/, name)
    assert.match(src, /safety\.markSaved\([^)]*\), saved\.updatedAt\)|saved\.updatedAt\)/, name)
  }
  const client = read('../api/client.js')
  assert.match(client, /STUDIO_EDITOR_REQUEST = \{ suppressAuthRedirect: true, keepSessionOnAuthFailure: true \}/)
})

test('newsletter issues: "Save changes" keeps ready/draft; moving back to draft is explicit and confirmed', () => {
  const src = read('../pages/admin/AdminNewsletterEditor.jsx')
  assert.match(src, /nextStatus = nextStatus \|\| safety\.savedStatus \|\| 'draft'/)
  assert.match(src, /<PublishingActions[\s\S]*liveStatus="ready"[\s\S]*offlineConfirm=/)
  assert.doesNotMatch(src, /<select value=\{form\.status\}/)
  assert.match(src, /disabled=\{safety\.dirty \|\| saving\}/) // archive waits for a save
})
