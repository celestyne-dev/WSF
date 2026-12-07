// Batch D6a: affiliate referral attribution in the browser (AFFILIATES.md).
//
// - A `?ref=CODE` link is remembered in PAGE MEMORY for this tab. Nothing is
//   written to the device.
// - Only if the visitor allowed Marketing cookies is it also kept in
//   localStorage (with the time it was followed), so it survives a reload or
//   a later visit. The server decides whether it is still inside the
//   agreement's attribution period. Withdrawing Marketing deletes it at once.
// - The most recent link wins (owner decision O35, pending approval). A code
//   TYPED at checkout always wins over a link.
// - No fingerprinting, no identifiers: only the public code and a time.
// - A referral never changes the price; the server ignores everything but
//   the code text, its source and the time it was followed.

import { hasConsent, onConsentChange } from './consent.js'

export const REFERRAL_STORAGE_KEY = 'wsf_referral'
export const REFERRAL_MAX_AGE_DAYS = 365 // a hard ceiling; the agreement's period is checked by the server
const CODE_RE = /^[A-Z0-9][A-Z0-9-]{2,30}[A-Z0-9]$/

let storage = typeof window !== 'undefined' ? safeLocalStorage() : null
let memory = null // { code, capturedAt }
let typed = null // { code } typed at checkout, or { removed: true }
let clock = () => new Date()
const listeners = new Set()

function safeLocalStorage() {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

export function _resetReferralForTests(fakeStorage = null, now = null) {
  storage = fakeStorage
  memory = null
  typed = null
  listeners.clear()
  clock = now ? () => now() : () => new Date()
}

export function normalizeReferralCode(raw) {
  const code = typeof raw === 'string' ? raw.trim().toUpperCase() : ''
  return CODE_RE.test(code) ? code : null
}

function emit() {
  for (const fn of listeners) {
    try { fn(currentReferral()) } catch { /* a listener's error never breaks attribution */ }
  }
}

export function onReferralChange(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

function readStored() {
  try {
    const raw = storage?.getItem(REFERRAL_STORAGE_KEY)
    if (!raw) return null
    const value = JSON.parse(raw)
    const code = normalizeReferralCode(value?.code)
    const at = new Date(value?.capturedAt)
    if (!code || Number.isNaN(at.getTime())) return null
    if (clock().getTime() - at.getTime() > REFERRAL_MAX_AGE_DAYS * 86400000) {
      storage.removeItem(REFERRAL_STORAGE_KEY)
      return null
    }
    return { code, capturedAt: at.toISOString() }
  } catch {
    return null
  }
}

function persist() {
  try {
    if (memory && hasConsent('marketing')) storage?.setItem(REFERRAL_STORAGE_KEY, JSON.stringify(memory))
    else storage?.removeItem(REFERRAL_STORAGE_KEY)
  } catch { /* storage unavailable: page memory only */ }
}

/** Remember a referral link's code (from a `ref` query value). Returns the
 * normalized code, or null when the value isn't a valid code. */
export function captureReferral(raw) {
  const code = normalizeReferralCode(raw)
  if (!code) return null
  memory = { code, capturedAt: clock().toISOString() } // the most recent link wins
  typed = null
  persist()
  emit()
  return code
}

export function captureFromSearch(search) {
  try {
    return captureReferral(new URLSearchParams(search || '').get('ref'))
  } catch {
    return null
  }
}

/** The link referral currently remembered (memory first, then consented storage). */
export function linkReferral() {
  if (memory) return memory
  if (hasConsent('marketing')) {
    memory = readStored()
    return memory
  }
  return null
}

/** A code typed at checkout replaces any link (or `null` removes both). */
export function setTypedReferral(raw) {
  if (raw === null) {
    typed = { removed: true }
  } else {
    const code = normalizeReferralCode(raw)
    typed = code ? { code } : null
  }
  emit()
  return typed
}

export function clearReferral() {
  memory = null
  typed = null
  try { storage?.removeItem(REFERRAL_STORAGE_KEY) } catch { /* nothing stored */ }
  emit()
}

/** What the checkout sends: a typed code, else the link, else nothing. */
export function currentReferral() {
  if (typed?.removed) return null
  if (typed?.code) return { code: typed.code, source: 'checkout_code' }
  const link = linkReferral()
  return link ? { code: link.code, source: 'link', capturedAt: link.capturedAt } : null
}

// Withdrawal of Marketing consent deletes the stored referral immediately
// (the page-memory copy for this tab stays until the tab closes).
export function handleConsentChange() {
  if (!hasConsent('marketing')) {
    try { storage?.removeItem(REFERRAL_STORAGE_KEY) } catch { /* ignore */ }
  } else if (memory) {
    persist()
  }
}

if (typeof window !== 'undefined') onConsentChange(handleConsentChange)
