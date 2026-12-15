// Regression guard for the AdminFooter "safety is not defined" crash (Batch B4b): every Studio
// editor that calls useStudioEditorSafety() must declare it once, inside a component, and render
// {safety.ui} exactly once from that same component — never from a module-level helper that has
// no access to the hook's result. Also pins the lint gate that would have caught it.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'

const SRC = new URL('../', import.meta.url)
const read = (rel) => readFileSync(new URL(rel, SRC), 'utf8')

function sourceFiles(dir = 'pages/', out = []) {
  for (const ent of readdirSync(new URL(dir, SRC), { withFileTypes: true })) {
    const rel = `${dir}${ent.name}`
    if (ent.isDirectory()) sourceFiles(`${rel}/`, out)
    else if (/\.jsx?$/.test(ent.name) && !/\.test\./.test(ent.name)) out.push(rel)
  }
  return out
}

// Name of the top-level function (declared at column 0) that encloses character offset `at`.
function enclosingTopLevelFunction(src, at) {
  const re = /^(?:export default |export )?function\s+(\w+)\s*\(/gm
  let name = null
  for (let m = re.exec(src); m && m.index < at; m = re.exec(src)) name = m[1]
  return name
}

const editors = sourceFiles().filter((f) => read(f).includes('useStudioEditorSafety('))

test('there are Studio editors protected by useStudioEditorSafety', () => {
  assert.ok(editors.length >= 20, `found only ${editors.length}`)
})

for (const file of editors) {
  test(`${file}: safety declared once in a component and its UI rendered once from that component`, () => {
    const src = read(file)
    const decls = [...src.matchAll(/const safety = useStudioEditorSafety\(/g)]
    assert.equal(decls.length, 1, 'exactly one useStudioEditorSafety() declaration')
    const uis = [...src.matchAll(/\{safety\.ui\}/g)]
    assert.equal(uis.length, 1, 'the safety dialog is rendered exactly once (not per field)')
    const owner = enclosingTopLevelFunction(src, decls[0].index)
    assert.match(owner || '', /^[A-Z]/, 'the hook is called inside a React component')
    assert.equal(enclosingTopLevelFunction(src, uis[0].index), owner, '{safety.ui} is rendered by the component that owns `safety`')
    for (const use of src.matchAll(/\bsafety\.(\w+)/g)) {
      assert.equal(enclosingTopLevelFunction(src, use.index), owner, `safety.${use[1]} used outside ${owner}`)
    }
  })
}

test('AdminFooter keeps load/save protection and renders the safety UI at the page top', () => {
  const src = read('pages/admin/AdminFooter.jsx')
  assert.match(src, /setFooter\(safety\.markLoaded\(loaded\)\)/)
  assert.match(src, /safety\.markSaved\(saved\)/)
  assert.match(src, /sameContent\(cur, submitted\) \? savedFooter : cur/)
  assert.match(src, /return \(\n {4}<div>\n {6}\{safety\.ui\}\n {6}<AdminPageHeader/)
  const helper = src.slice(src.indexOf('function labeledInput'), src.indexOf('function footerValidationError'))
  assert.ok(!helper.includes('safety'), 'labeledInput helper must not reference safety')
})

test('lint gate: undefined identifiers (including in JSX) are errors and run before every build', () => {
  const cfg = JSON.parse(read('../.oxlintrc.json'))
  assert.equal(cfg.rules['no-undef'], 'error')
  assert.equal(cfg.rules['react/jsx-no-undef'], 'error')
  assert.ok(cfg.env?.browser && cfg.env?.es2024, 'browser globals declared so no-undef has no false positives')
  const pkg = JSON.parse(read('../package.json'))
  assert.equal(pkg.scripts.prebuild, 'oxlint', 'npm run build (the deployment step) lints first')
})
