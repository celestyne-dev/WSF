import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('after confirming the email, sign-in returns to the course (internal /learning/ paths only)', () => {
  const page = read('./VerifyEmailPage.jsx')
  assert.match(page, /params\.get\('next'\)/)
  assert.match(page, /\^\\\/learning\\\/\[a-z0-9\]\[a-z0-9-\]\*\(\\\?enroll=1\)\?\$/)
  assert.match(page, /state=\{next \? \{ from: next \} : undefined\}/)
  const register = read('./RegisterPage.jsx')
  assert.match(register, /returnTo: sanitizeReturnTo\(location\.state\?\.from\) \|\| undefined/)
})
