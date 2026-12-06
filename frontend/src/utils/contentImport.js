// Hardening Batch C6: pure helpers for the import dialogs (unit-tested).
import { newUid } from './curriculumOutline.js'

export const MAX_UPLOAD_BYTES = { markdown: 200_000, json: 2_000_000 }

// Append or replace. Replace is only allowed with an explicit confirmation.
export function applyImportedBlocks(current, imported, mode, confirmed) {
  if (mode === 'replace') {
    if (!confirmed) throw new Error('Replacing needs confirmation.')
    return [...imported]
  }
  return [...(current || []), ...imported]
}

export function canApplyImport(result) {
  return !!result && result.ok && (result.blocks || []).length > 0
}

// One-line preview of a block for the import summary.
export function blockPreview(block) {
  const strip = (v) => String(v || '').replace(/<[^>]*>/g, '').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#x27;|&#39;/g, "'").trim()
  const pick = block.text || block.title || block.label || (block.items || block.prompts || [])[0] || block.url || ''
  const text = strip(pick)
  return text.length > 90 ? `${text.slice(0, 89)}…` : text
}

// Server curriculum (admin API input shape) -> editor modules. A lesson or
// module whose id the server kept keeps what the import does not carry
// (free preview, video thumbnail); new ones get a client uid.
export function importedModulesToForm(imported, currentModules) {
  const lessonsById = new Map()
  const modulesById = new Map()
  for (const m of currentModules || []) {
    if (m.id != null) modulesById.set(m.id, m)
    for (const l of m.lessons || []) if (l.id != null) lessonsById.set(l.id, l)
  }
  return (imported || []).map((m) => {
    const before = m.id != null ? modulesById.get(m.id) : null
    const mod = {
      ...(m.id != null ? { id: m.id } : { _uid: newUid('m') }),
      title: m.title || '',
      description: m.description || '',
      // An imported module without "assessment" keeps the current one.
      assessment: 'assessment' in m ? m.assessment || null : before?.assessment || null,
      lessons: (m.lessons || []).map((l) => {
        const old = l.id != null ? lessonsById.get(l.id) : null
        return {
          ...(l.id != null ? { id: l.id } : { _uid: newUid('l') }),
          title: l.title || '',
          lessonType: l.lessonType || 'text',
          // A lesson of this course whose field is not in the file keeps the
          // editor's current value (omitted keeps; an explicit "" or [] clears).
          summary: 'summary' in l || !old ? l.summary || '' : old.summary || '',
          content: l.contentKept && old ? old.content || [] : Array.isArray(l.content) ? l.content : [],
          articleSlug: 'articleSlug' in l || !old ? l.articleSlug || null : old.articleSlug || null,
          resourceSlug: 'resourceSlug' in l || !old ? l.resourceSlug || null : old.resourceSlug || null,
          externalUrl: 'externalUrl' in l || !old ? l.externalUrl || '' : old.externalUrl || '',
          durationMinutes: l.durationMinutes ?? '',
          isPreview: !!old?.isPreview,
          transcript: l.transcript ?? old?.transcript ?? '',
          captionsUrl: l.captionsUrl ?? old?.captionsUrl ?? '',
          thumbnail: old?.thumbnail || null,
        }
      }),
    }
    return mod
  })
}

export function diffNeedsConfirmation(diff) {
  return !!diff && ((diff.lessonsRemoved || []).length > 0 || (diff.modulesRemoved || []).length > 0)
}

export function downloadText(filename, text, type = 'text/markdown') {
  const blob = new Blob([text], { type: `${type};charset=utf-8` })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function slugForFile(text, fallback = 'export') {
  const s = String(text || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60)
  return s || fallback
}

// Reads an uploaded file as text after checking its size first.
export function readTextFile(file, kind) {
  return new Promise((resolve, reject) => {
    if (!file) return reject(new Error('No file chosen.'))
    const limit = MAX_UPLOAD_BYTES[kind]
    if (file.size > limit) return reject(new Error(`The file is ${Math.ceil(file.size / 1000).toLocaleString()} KB; the limit is ${(limit / 1000).toLocaleString()} KB.`))
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || ''))
    reader.onerror = () => reject(new Error('The file could not be read.'))
    reader.readAsText(file)
  })
}
