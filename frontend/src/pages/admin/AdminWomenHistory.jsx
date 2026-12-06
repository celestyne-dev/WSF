import { useEffect, useState } from 'react'
import useStudioEditorSafety from '../../hooks/useStudioEditorSafety'
import { sameContent } from '../../utils/editorState'
import { Link } from 'react-router-dom'
import { toast } from 'react-toastify'
import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-react'
import { fetchHistoryAdmin, saveHistoryAdmin } from '../../api/history'
import MediaPicker from '../../components/cms/MediaPicker'
import { describeValidationDetails, HISTORY_FIELD_LABELS } from '../../utils/validationMessages'
import { removalNeedsReassignment } from '../../utils/womenHistory'
import { mapMediaRef } from '../../utils/media'

// Studio: Women Who Shaped History (backend app/services/women_history.py).
// Stories are ordinary articles: tick "Women Who Shaped History" in the
// article editor, then feature them here. Vocabulary entries keep a stable
// id; renaming is always safe, removing a used one needs a destination.
const VOCAB = [
  ['collections', 'Editorial collections', 'e.g. Champions of Education'],
  ['periods', 'Historical periods', 'e.g. 20th century'],
  ['impactAreas', 'Areas of impact', 'e.g. Girls’ education'],
]
const LABELS = { collections: 'collection', periods: 'period', impactAreas: 'area of impact' }
const field = 'w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none'

function VocabularyEditor({ name, title, placeholder, entries, usage, onChange, reassign, onReassign }) {
  const [draft, setDraft] = useState('')
  const move = (i, d) => {
    const next = [...entries]
    ;[next[i], next[i + d]] = [next[i + d], next[i]]
    onChange(next)
  }
  function remove(entry) {
    if (removalNeedsReassignment(usage, entry.id)) {
      const others = entries.filter((e) => e.id !== entry.id)
      const choice = window.prompt(
        `"${entry.label}" is used by ${usage[entry.id]} article(s). Type the name of the ${LABELS[name]} to move them to, or leave empty to remove it from them.`,
        others[0]?.label || '',
      )
      if (choice === null) return
      const target = others.find((e) => e.label.toLowerCase() === choice.trim().toLowerCase())
      if (choice.trim() && !target) return toast.error(`No ${LABELS[name]} called “${choice}”.`)
      onReassign({ ...reassign, [entry.id]: target ? target.id : '' })
    }
    onChange(entries.filter((e) => e !== entry))
    return undefined
  }
  return (
    <fieldset className="border border-taupe-200 bg-white p-5">
      <legend className="px-1 font-serif text-lg font-semibold text-charcoal">{title}</legend>
      <ul className="space-y-2">
        {entries.map((entry, i) => (
          <li key={entry.id || `new-${i}`} className="flex flex-wrap items-center gap-2">
            <input aria-label={`${LABELS[name]} name`} value={entry.label} onChange={(e) => onChange(entries.map((x) => (x === entry ? { ...x, label: e.target.value } : x)))} className={`${field} flex-1`} />
            <label className="flex items-center gap-1 text-xs text-charcoal-600">
              <input type="checkbox" checked={Boolean(entry.hidden)} onChange={(e) => onChange(entries.map((x) => (x === entry ? { ...x, hidden: e.target.checked } : x)))} /> Hidden
            </label>
            <span className="w-20 text-xs text-charcoal-600">{usage?.[entry.id] || 0} article(s)</span>
            <button type="button" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)} className="p-1 disabled:opacity-30"><ArrowUp size={14} /></button>
            <button type="button" aria-label="Move down" disabled={i === entries.length - 1} onClick={() => move(i, 1)} className="p-1 disabled:opacity-30"><ArrowDown size={14} /></button>
            <button type="button" aria-label={`Remove ${entry.label}`} onClick={() => remove(entry)} className="p-1 text-rose-700"><Trash2 size={14} /></button>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex gap-2">
        <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={placeholder} aria-label={`New ${LABELS[name]}`} className={`${field} flex-1`} />
        <button type="button" onClick={() => { if (draft.trim()) { onChange([...entries, { label: draft.trim(), hidden: false, description: '' }]); setDraft('') } }} className="btn-secondary !py-2 text-xs">
          <Plus size={13} /> Add
        </button>
      </div>
    </fieldset>
  )
}

export default function AdminWomenHistory() {
  const [data, setData] = useState(null)
  const [form, setForm] = useState(null)
  const safety = useStudioEditorSafety({ type: 'women-history', id: 'settings', isNew: false, form: form || undefined, setForm })
  const [reassign, setReassign] = useState({})
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let active = true
    fetchHistoryAdmin().then((d) => {
      if (!active) return
      setData(d)
      setForm(safety.markLoaded({ ...d.config, heroMedia: mapMediaRef(d.heroMedia) }))
    })
    return () => { active = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  if (!form) return <div className="h-40 animate-pulse bg-taupe-100" />
  const update = (key, value) => setForm((f) => ({ ...f, [key]: value }))
  const published = data.stories.filter((s) => s.status === 'published')

  async function save() {
    const submitted = form
    setSaving(true)
    try {
      const { heroMedia, ...rest } = form
      const res = await saveHistoryAdmin({ ...rest, heroMediaId: heroMedia?.id || null, reassign })
      setData(res)
      const savedForm = safety.markSaved({ ...res.config, heroMedia: mapMediaRef(res.heroMedia) })
      setForm((cur) => (sameContent(cur, submitted) ? savedForm : cur)) // Batch B4: never over newer edits
      setReassign({})
      toast.success('Saved.')
    } catch (err) {
      const details = err?.response?.data?.error?.details || err?.apiError?.details
      toast.error(describeValidationDetails(details, HISTORY_FIELD_LABELS) || err?.response?.data?.error?.message || 'Could not save.')
    } finally {
      setSaving(false)
    }
  }

  const storyOptions = (exclude = []) => published.filter((s) => !exclude.includes(s.slug))

  return (
    <div className="max-w-4xl space-y-8">
      {safety.ui}
      <header>
        <h1 className="font-serif text-3xl font-semibold text-charcoal">Women Who Shaped History</h1>
        <p className="mt-2 text-sm text-charcoal-600">
          Stories are ordinary articles: open an article, connect the women’s People profiles, tick
          “Women Who Shaped History” and choose its period, collections and areas of impact. Only published
          stories appear. Public page: <Link to={data.path} className="font-semibold text-burgundy-600 hover:underline">{data.path}</Link>
          {' '}(add it to the menu in Navigation).
        </p>
      </header>

      <section className="space-y-4 border border-taupe-200 bg-white p-5">
        <label className="flex items-center gap-2 text-sm font-semibold text-charcoal">
          <input type="checkbox" checked={form.visible} onChange={(e) => update('visible', e.target.checked)} /> Section is public
        </label>
        <p className="text-xs text-charcoal-600">While hidden, the page, its API, the sitemap entry and the homepage module all stay off.</p>
        {[['title', 'Title', 'input'], ['subtitle', 'Subtitle', 'input'], ['description', 'Introduction', 'textarea']].map(([key, label, kind]) => (
          <label key={key} className="block text-xs font-semibold uppercase tracking-wide text-charcoal-600">
            {label}
            {kind === 'textarea'
              ? <textarea rows={3} value={form[key]} onChange={(e) => update(key, e.target.value)} className={`${field} mt-1 normal-case`} />
              : <input value={form[key]} onChange={(e) => update(key, e.target.value)} className={`${field} mt-1 normal-case`} />}
          </label>
        ))}
        <MediaPicker label="Hero image (optional)" aspect={4 / 3} value={form.heroMedia} onChange={(m) => update('heroMedia', m)} />
        {form.heroMedia && (
          <div className="grid gap-3 sm:grid-cols-3">
            {[['heroAlt', 'Alt text'], ['heroCredit', 'Credit (required)'], ['heroLicense', 'Licence / permission']].map(([key, label]) => (
              <label key={key} className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
                {label}
                <input value={form[key]} onChange={(e) => update(key, e.target.value)} className={`${field} mt-1 normal-case`} />
              </label>
            ))}
          </div>
        )}
        <p className="text-xs text-charcoal-600">Use only licensed, public-domain or authorised images, and record where they came from.</p>
      </section>

      <section className="space-y-4 border border-taupe-200 bg-white p-5">
        <h2 className="font-serif text-lg font-semibold text-charcoal">Featured stories</h2>
        <label className="block text-xs font-semibold uppercase tracking-wide text-charcoal-600">
          Lead story
          <select value={form.featuredArticleSlugs[0] || ''} onChange={(e) => update('featuredArticleSlugs', e.target.value ? [e.target.value] : [])} className={`${field} mt-1 normal-case`}>
            <option value="">— None —</option>
            {storyOptions().map((s) => <option key={s.slug} value={s.slug}>{s.title}</option>)}
          </select>
        </label>
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Supporting stories (up to 6, in order)</p>
          <ol className="mt-2 space-y-1">
            {form.supportingArticleSlugs.map((slug, i) => (
              <li key={slug} className="flex items-center gap-2 text-sm">
                <span className="flex-1">{published.find((s) => s.slug === slug)?.title || slug}</span>
                <button type="button" aria-label="Move up" disabled={i === 0} onClick={() => { const n = [...form.supportingArticleSlugs]; [n[i], n[i - 1]] = [n[i - 1], n[i]]; update('supportingArticleSlugs', n) }} className="p-1 disabled:opacity-30"><ArrowUp size={14} /></button>
                <button type="button" aria-label="Remove" onClick={() => update('supportingArticleSlugs', form.supportingArticleSlugs.filter((x) => x !== slug))} className="p-1 text-rose-700"><Trash2 size={14} /></button>
              </li>
            ))}
          </ol>
          {form.supportingArticleSlugs.length < 6 && (
            <select value="" aria-label="Add a supporting story" onChange={(e) => e.target.value && update('supportingArticleSlugs', [...form.supportingArticleSlugs, e.target.value])} className={`${field} mt-2`}>
              <option value="">+ Add a published section story…</option>
              {storyOptions([...form.supportingArticleSlugs, ...form.featuredArticleSlugs]).map((s) => <option key={s.slug} value={s.slug}>{s.title}</option>)}
            </select>
          )}
          {published.length === 0 && <p className="mt-2 text-xs text-charcoal-600">No published section stories yet.</p>}
        </div>
      </section>

      {VOCAB.map(([name, title, placeholder]) => (
        <VocabularyEditor key={name} name={name} title={title} placeholder={placeholder} entries={form[name]} usage={data.usage?.[name]}
          onChange={(entries) => update(name, entries)} reassign={reassign[name] || {}}
          onReassign={(r) => setReassign((all) => ({ ...all, [name]: r }))} />
      ))}

      <section className="grid gap-4 border border-taupe-200 bg-white p-5 sm:grid-cols-2">
        <h2 className="font-serif text-lg font-semibold text-charcoal sm:col-span-2">Display and SEO</h2>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.display.showCollections} onChange={(e) => update('display', { ...form.display, showCollections: e.target.checked })} /> Show collections</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.display.showLatest} onChange={(e) => update('display', { ...form.display, showLatest: e.target.checked })} /> Show “Explore the stories”</label>
        <label className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Stories per page
          <input type="number" min={6} max={48} value={form.display.perPage} onChange={(e) => update('display', { ...form.display, perPage: Number(e.target.value) })} className={`${field} mt-1`} />
        </label>
        <span />
        <label className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">SEO title
          <input value={form.seo.title} maxLength={70} onChange={(e) => update('seo', { ...form.seo, title: e.target.value })} className={`${field} mt-1 normal-case`} />
        </label>
        <label className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">SEO description
          <input value={form.seo.description} maxLength={200} onChange={(e) => update('seo', { ...form.seo, description: e.target.value })} className={`${field} mt-1 normal-case`} />
        </label>
      </section>

      <button type="button" onClick={save} disabled={saving} className="btn-primary disabled:opacity-60">{saving ? 'Saving…' : 'Save'}</button>
    </div>
  )
}
