import { useEffect, useState } from 'react'
import useStudioEditorSafety from '../../hooks/useStudioEditorSafety'
import PublishingActions from '../../components/cms/PublishingActions'
import { sameContent } from '../../utils/editorState'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { toast } from 'react-toastify'
import { Eye, AlertTriangle, X, Archive, Trash2 } from 'lucide-react'
import { fetchPersonBySlug, createPerson, updatePerson, deletePerson } from '../../api/people'
import { fetchOrganizations, fetchSeries } from '../../api/taxonomies'
import { fetchCountries } from '../../api/geography'
import { RESERVED_SLUGS } from '../../constants/routes'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import StatusBadge from '../../components/cms/StatusBadge'
import MediaPicker from '../../components/cms/MediaPicker'
import ArticleBlockEditor from '../../components/cms/ArticleBlockEditor'
import SourcesEditor from '../../components/cms/SourcesEditor'
import CredentialsEditor from '../../components/cms/CredentialsEditor'
import { blankCredential, credentialsToPayload, describeCredentialErrors, validateCredentials } from '../../utils/credentials'
import { blankSource, describeSourceErrors, sourcesToPayload, validateSources } from '../../utils/sources'
import PageLoader from '../../components/ui/PageLoader'
import EmptyState from '../../components/ui/EmptyState'
import PersonEvidenceEditor from '../../components/cms/PersonEvidenceEditor'
import { isPublicHttpUrl } from '../../utils/personEvidence'

// First evidence row whose source link the server would refuse, as the
// same "Awards, item 2: ..." message, so the editor sees it before saving.
function evidenceLinkError(form) {
  const groups = [['Achievements', form.achievements], ['Awards', form.awards], ['Career Timeline', form.careerTimeline]]
  for (const [label, items] of groups) {
    const index = (items || []).findIndex((item) => item?.sourceUrl && !isPublicHttpUrl(item.sourceUrl))
    if (index >= 0) return `${label}, item ${index + 1}: the source link must be a full public https:// address.`
  }
  return null
}

function slugify(text) {
  return text
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9\s-]/g, '')
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-')
}


function blankForm() {
  return {
    name: '',
    slug: '',
    pronouns: '',
    title: '',
    shortBio: '',
    bio: [],
    organizationId: '',
    industry: '',
    profession: '',
    location: '',
    countryCode: '',
    photoMedia: null,
    expertise: [],
    achievements: [],
    careerTimeline: [],
    awards: [],
    featuredQuote: '',
    website: '',
    socialLinkedin: '',
    socialTwitter: '',
    socialInstagram: '',
    seriesSlugs: [],
    sources: [],
    credentials: [],
    featured: false,
    status: 'draft',
    seoTitle: '',
    seoDescription: '',
    seoCanonical: '',
    seoOgMedia: null,
  }
}

function toForm(person) {
  return {
    name: person.name || '',
    slug: person.slug || '',
    pronouns: person.pronouns || '',
    title: person.title || '',
    shortBio: person.shortBio || '',
    bio: person.bio || [],
    organizationId: person.organizationId || '',
    industry: person.industry || '',
    profession: person.profession || '',
    location: person.location || '',
    countryCode: person.countryCode || '',
    photoMedia: person.photoMediaId ? { ...person.photoMedia, id: person.photoMediaId } : null,
    expertise: person.expertise || [],
    achievements: person.achievements || [],
    careerTimeline: person.careerTimeline || [],
    awards: person.awards || [],
    featuredQuote: person.featuredQuote || '',
    website: person.website || '',
    socialLinkedin: person.social?.linkedin || '',
    socialTwitter: person.social?.twitter || '',
    socialInstagram: person.social?.instagram || '',
    seriesSlugs: person.seriesSlugs || [],
    sources: (person.sources || []).map((s) => ({ ...blankSource(), ...s })),
    credentials: (person.credentials || []).map((c) => ({ ...blankCredential(), ...c })),
    featured: !!person.featured,
    status: person.status || 'draft',
    seoTitle: person.seo?.title || '',
    seoDescription: person.seo?.description || '',
    seoCanonical: person.seo?.canonical || '',
    // Rebuilt by mapPerson from the server-resolved seo.ogImage/ogImageAlt
    // (PersonSchema.get_seo) so MediaPicker shows the real picked image.
    seoOgMedia: person.seoOgMedia || null,
  }
}

function Section({ title, description, children }) {
  return (
    <div className="border border-taupe-200 bg-white p-6">
      <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">{title}</p>
      {description && <p className="mt-0.5 text-xs text-charcoal-600/70">{description}</p>}
      <div className="mt-3 space-y-4">{children}</div>
    </div>
  )
}

function Field({ label, hint, children }) {
  return (
    <div>
      <label className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
        {label} {hint && <span className="normal-case text-charcoal-600/60">— {hint}</span>}
      </label>
      <div className="mt-1.5">{children}</div>
    </div>
  )
}

function ListEditor({ value, onChange, placeholder = 'Add an item and press Enter' }) {
  const [draft, setDraft] = useState('')

  function commit() {
    const text = draft.trim()
    if (text && !value.includes(text)) onChange([...value, text])
    setDraft('')
  }

  return (
    <div>
      <div className="space-y-1.5">
        {value.map((item) => (
          <div key={item} className="flex items-center justify-between gap-2 bg-taupe-100 px-2.5 py-1.5 text-xs text-charcoal-600">
            <span>{item}</span>
            <button type="button" onClick={() => onChange(value.filter((v) => v !== item))} aria-label={`Remove ${item}`} className="hover:text-rose-600">
              <X size={11} />
            </button>
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex gap-2">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              commit()
            }
          }}
          placeholder={placeholder}
          className="w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none"
        />
        <button type="button" onClick={commit} className="btn-secondary shrink-0 !px-3 !py-2 text-xs">
          Add
        </button>
      </div>
    </div>
  )
}

export default function AdminPersonEditor() {
  const { id } = useParams()
  const navigate = useNavigate()
  const isNew = !id

  const [organizations, setOrganizations] = useState([])
  const [series, setSeries] = useState([])
  const [countries, setCountries] = useState([])
  const [form, setForm] = useState(undefined)
  const safety = useStudioEditorSafety({ type: 'person', id, isNew, form, setForm })
  const [notFound, setNotFound] = useState(false)
  const [slugTouched, setSlugTouched] = useState(!isNew)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [loadError, setLoadError] = useState(null)

  useEffect(() => {
    let active = true
    Promise.all([fetchOrganizations({ pageSize: 200 }), fetchSeries(), fetchCountries(), isNew ? Promise.resolve(null) : fetchPersonBySlug(id)])
      .then(([orgRes, seriesList, countryList, existing]) => {
        if (!active) return
        setOrganizations(orgRes.items)
        setSeries(seriesList)
        setCountries([...countryList].sort((a, b) => a.name.localeCompare(b.name)))
        if (isNew) {
          setForm(blankForm())
        } else if (existing) {
          setForm(safety.markLoaded(toForm(existing), existing.updatedAt))
        } else {
          setNotFound(true)
        }
      })
      .catch(() => active && setLoadError('Something went wrong loading the person editor. Please try again.'))
    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, isNew])

  function updateField(field, value) {
    setForm((prev) => {
      const next = { ...prev, [field]: value }
      if (field === 'name' && !slugTouched) {
        next.slug = slugify(value)
      }
      return next
    })
  }

  function toggleSeries(slug) {
    setForm((prev) => ({
      ...prev,
      seriesSlugs: prev.seriesSlugs.includes(slug) ? prev.seriesSlugs.filter((s) => s !== slug) : [...prev.seriesSlugs, slug],
    }))
  }

  function validateSlug(slug) {
    if (!slug) return 'Slug is required.'
    if (RESERVED_SLUGS.includes(slug)) return `"${slug}" is a reserved system route and cannot be used as a person slug.`
    return null
  }

  const hasNoBio = form && !form.shortBio && form.bio.length === 0

  async function handleSave(nextStatus) {
    // Batch B4: no status = keep the saved one ("Save changes").
    nextStatus = nextStatus || safety.savedStatus || 'draft'
    const submitted = form
    const slugError = validateSlug(form.slug)
    if (slugError) {
      setErrors({ slug: slugError })
      toast.error(slugError)
      return
    }
    if (nextStatus === 'published' && hasNoBio) {
      toast.error('Add a short introduction or biography before publishing this profile.')
      return
    }
    const sourcesError = validateSources(form.sources, 'A profile')
    if (sourcesError) {
      toast.error(sourcesError)
      return
    }
    const credentialsError = validateCredentials(form.credentials, 'A profile')
    if (credentialsError) {
      toast.error(credentialsError)
      return
    }
    const evidenceError = evidenceLinkError(form)
    if (evidenceError) {
      toast.error(evidenceError)
      return
    }
    if (form.website && !isPublicHttpUrl(form.website)) {
      setErrors({ website: 'Use a full https:// address.' })
      toast.error('Website: use a full https:// address.')
      return
    }
    setErrors({})
    setSaving(true)

    const payload = {
      name: form.name,
      slug: form.slug,
      pronouns: form.pronouns || null,
      title: form.title || null,
      shortBio: form.shortBio || null,
      bio: form.bio,
      organizationId: form.organizationId || null,
      industry: form.industry || null,
      profession: form.profession || null,
      location: form.location || null,
      countryCode: form.countryCode || null,
      photoMediaId: form.photoMedia?.id || null,
      expertise: form.expertise,
      achievements: form.achievements,
      careerTimeline: form.careerTimeline,
      awards: form.awards,
      featuredQuote: form.featuredQuote || null,
      website: form.website || null,
      social: {
        linkedin: form.socialLinkedin || null,
        twitter: form.socialTwitter || null,
        instagram: form.socialInstagram || null,
      },
      seriesSlugs: form.seriesSlugs,
      sources: sourcesToPayload(form.sources),
      credentials: credentialsToPayload(form.credentials),
      featured: form.featured,
      status: nextStatus,
      seo: {
        title: form.seoTitle || null,
        description: form.seoDescription || null,
        canonical: form.seoCanonical || null,
        ogImageMediaId: form.seoOgMedia?.id || null,
      },
    }

    try {
      const saved = isNew ? await createPerson(payload) : await updatePerson(id, payload, safety.version)
      toast.success(`Profile ${nextStatus === 'published' ? 'published' : 'saved'} as ${nextStatus}.`)
      if (isNew) navigate(`/admin/people/${saved.slug}`)
      else {
        const savedForm = safety.markSaved(toForm(saved), saved.updatedAt)
        setForm((cur) => (sameContent(cur, submitted) ? savedForm : { ...cur, status: savedForm.status }))
      }
    } catch (err) {
      safety.handleConflict(err) // keeps the edits; shows load-newer / keep-mine
      const message =
        describeSourceErrors(err?.response?.data?.error?.details?.sources) ||
        describeCredentialErrors(err?.response?.data?.error?.details?.credentials) ||
        err?.response?.data?.error?.message ||
        err?.apiError?.message ||
        'Something went wrong saving this profile. Please try again.'
      toast.error(message)
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete() {
    if (!window.confirm(`Delete ${form.name}? This can't be undone.`)) return
    try {
      await deletePerson(id)
      toast.success('Profile deleted.')
      navigate('/admin/people')
    } catch (err) {
      const message = err?.response?.data?.error?.message || 'This person is referenced elsewhere and can\'t be deleted. Try archiving instead.'
      toast.error(message)
    }
  }

  if (loadError) return <EmptyState title="Couldn't load the person editor" description={loadError} />
  if (notFound) return <EmptyState title="Person not found" description="This profile may have been deleted or the URL is incorrect." />
  if (form === undefined) return <PageLoader />

  return (
    <div>
      {safety.ui}
      <AdminPageHeader
        title={isNew ? 'New Person' : `Edit: ${form.name || 'Untitled'}`}
        description="Public URL: womenshapingfutures.org/people/{slug}"
        actions={
          <>
            <StatusBadge status={form.status} />
            {!isNew && form.slug && (
              <a href={`/people/${form.slug}`} target="_blank" rel="noreferrer" className="btn-secondary !px-4 !py-2 text-xs">
                <Eye size={14} /> Preview
              </a>
            )}
          </>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <Section title="Basic information">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Full name">
                <input value={form.name} onChange={(e) => updateField('name', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
              <Field label="Pronouns" hint="optional">
                <input value={form.pronouns} onChange={(e) => updateField('pronouns', e.target.value)} placeholder="she/her" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
            </div>
            <Field label="Slug" hint={`public URL: womenshapingfutures.org/people/${form.slug || 'your-slug'}`}>
              <input
                value={form.slug}
                onChange={(e) => {
                  setSlugTouched(true)
                  updateField('slug', slugify(e.target.value))
                }}
                className={`w-full border px-3 py-2.5 text-sm focus:outline-none ${errors.slug ? 'border-rose-500' : 'border-taupe-300 focus:border-burgundy-500'}`}
              />
              {errors.slug && <p className="mt-1 text-xs text-rose-600">{errors.slug}</p>}
            </Field>
            <Field label="Professional title / headline">
              <input value={form.title} onChange={(e) => updateField('title', e.target.value)} placeholder="Founder & CEO" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Short introduction" hint="a one or two sentence summary shown on cards and as the meta description fallback">
              <textarea rows={2} value={form.shortBio} onChange={(e) => updateField('shortBio', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Featured quote" hint="optional">
              <textarea rows={2} value={form.featuredQuote} onChange={(e) => updateField('featuredQuote', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
          </Section>

          <Section title="Biography" description="The full profile story — this is what publishes on the public profile page.">
            <ArticleBlockEditor blocks={form.bio} onChange={(bio) => updateField('bio', bio)} />
          </Section>

          <Section title="Media">
            <MediaPicker label="Portrait" aspect={0.8} value={form.photoMedia} onChange={(media) => updateField('photoMedia', media)} />
          </Section>

          <Section title="Professional information">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Organization" hint="optional">
                <select value={form.organizationId} onChange={(e) => updateField('organizationId', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm">
                  <option value="">— None —</option>
                  {organizations.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Industry / field" hint="optional">
                <input value={form.industry} onChange={(e) => updateField('industry', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
            </div>
            <Field label="Profession / designation" hint="e.g. Founder & CEO — optional">
              <input value={form.profession} onChange={(e) => updateField('profession', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Areas of expertise">
              <ListEditor value={form.expertise} onChange={(v) => updateField('expertise', v)} />
            </Field>
          </Section>

          <Section
            title="Sources & references"
            description="Optional independent references about this person — official biographies, news coverage, award pages, reports. Shown publicly as an editorial reference list; never presented as identity verification."
          >
            {form.sources.length === 0 && (
              <p className="text-xs text-charcoal-600/70">Adding independent references can strengthen this profile&apos;s credibility.</p>
            )}
            <SourcesEditor sources={form.sources} onChange={(sources) => updateField('sources', sources)} />
          </Section>

          <Section
            title="Evidence: achievements, awards & career"
            description="Factual claims about this person. Attach a source to any claim — it shows as a small “Source →” link on the profile. Sources are optional but strongly recommended for firsts, appointments and awards."
          >
            <Field label="Achievements">
              <PersonEvidenceEditor kind="achievements" items={form.achievements} onChange={(v) => updateField('achievements', v)} sources={form.sources} />
            </Field>
            <Field label="Awards">
              <PersonEvidenceEditor kind="awards" items={form.awards} onChange={(v) => updateField('awards', v)} sources={form.sources} />
            </Field>
            <Field label="Career timeline">
              <PersonEvidenceEditor kind="career_timeline" items={form.careerTimeline} onChange={(v) => updateField('careerTimeline', v)} sources={form.sources} />
            </Field>
          </Section>

          <Section
            title="Credentials & qualifications"
            description="Optional degrees, certifications, licences, fellowships or other qualifications this person holds. Shown publicly as stated — never presented as verified."
          >
            <p className="text-xs text-charcoal-600/70">Add only credentials that the profile or reliable public references support.</p>
            <CredentialsEditor credentials={form.credentials} onChange={(credentials) => updateField('credentials', credentials)} />
          </Section>

          <Section title="Geography" description="Women Shaping Futures profiles women from every region — search any country.">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Country">
                <select value={form.countryCode} onChange={(e) => updateField('countryCode', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm">
                  <option value="">— None —</option>
                  {countries.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="City / location" hint="optional">
                <input value={form.location} onChange={(e) => updateField('location', e.target.value)} placeholder="Nairobi, Kenya" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
            </div>
          </Section>

          <Section title="Editorial relationships" description="Named editorial groupings live in Series — e.g. Women Doing Incredible Things, Founder Stories.">
            <div className="flex flex-wrap gap-2">
              {series.map((s) => (
                <button
                  key={s.slug}
                  type="button"
                  onClick={() => toggleSeries(s.slug)}
                  className={`px-2.5 py-1 text-xs font-medium ${form.seriesSlugs.includes(s.slug) ? 'bg-plum-600 text-ivory' : 'bg-taupe-100 text-charcoal-600'}`}
                >
                  {s.name}
                </button>
              ))}
              {series.length === 0 && <p className="text-xs text-charcoal-600/70">No series exist yet — add one from the Series admin section.</p>}
            </div>
          </Section>

          <Section title="Social / links">
            <Field label="Website" hint="optional">
              <div className="flex items-center gap-3">
                <input
                  value={form.website}
                  onChange={(e) => updateField('website', e.target.value)}
                  placeholder="https://…"
                  aria-invalid={Boolean(form.website && !isPublicHttpUrl(form.website))}
                  className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none"
                />
                {isPublicHttpUrl(form.website) && (
                  <a href={form.website} target="_blank" rel="noopener noreferrer" className="shrink-0 text-xs font-semibold text-burgundy-600 hover:underline" aria-label="Open website (opens in a new tab)">
                    Open ↗
                  </a>
                )}
              </div>
              {(errors.website || (form.website && !isPublicHttpUrl(form.website))) && (
                <p className="mt-1 text-xs text-rose-600">Use a full https:// address.</p>
              )}
            </Field>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <Field label="LinkedIn" hint="username">
                <input value={form.socialLinkedin} onChange={(e) => updateField('socialLinkedin', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
              <Field label="Twitter / X" hint="username">
                <input value={form.socialTwitter} onChange={(e) => updateField('socialTwitter', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
              <Field label="Instagram" hint="username">
                <input value={form.socialInstagram} onChange={(e) => updateField('socialInstagram', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
            </div>
          </Section>

          <Section title="SEO">
            <Field label="SEO title" hint="falls back to the person's name">
              <input value={form.seoTitle} onChange={(e) => updateField('seoTitle', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Meta description" hint="falls back to the short introduction">
              <textarea rows={2} value={form.seoDescription} onChange={(e) => updateField('seoDescription', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Canonical URL" hint="only set this if the profile is republished from elsewhere">
              <input value={form.seoCanonical} onChange={(e) => updateField('seoCanonical', e.target.value)} placeholder="https://…" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <MediaPicker label="Social / OG image" aspect={1.91 / 1} value={form.seoOgMedia} onChange={(media) => updateField('seoOgMedia', media)} />
          </Section>
        </div>

        <div className="space-y-4">
          <div className="border border-taupe-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Status</p>
            <label className="mt-3 flex items-center gap-2 text-sm text-charcoal-600">
              <input type="checkbox" checked={form.featured} onChange={(e) => updateField('featured', e.target.checked)} />
              Featured
            </label>

            {hasNoBio && (
              <div className="mt-4 flex gap-2 border border-amber-300 bg-amber-50 p-3 text-xs text-amber-800">
                <AlertTriangle size={16} className="shrink-0" />
                <span>Add a short introduction or biography before publishing.</span>
              </div>
            )}

            <div className="mt-4 space-y-2">
              <PublishingActions isNew={isNew} savedStatus={safety.savedStatus} dirty={safety.dirty} saving={saving} onSave={handleSave} liveStatus="published" publishLabel="Publish" endAction={null} recordLabel="this profile" />
              {!isNew && form.status !== 'archived' && (
                <button type="button" onClick={() => handleSave('archived')} disabled={saving} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
                  <Archive size={13} /> Archive
                </button>
              )}
              {!isNew && (
                <button type="button" onClick={handleDelete} className="w-full py-2 text-xs font-semibold text-rose-600 hover:underline">
                  <Trash2 size={13} className="mr-1 inline" /> Delete profile
                </button>
              )}
            </div>
          </div>

          <Link to="/admin/people" className="block text-center text-xs font-semibold text-charcoal-600 hover:text-burgundy-600">
            &larr; Back to all people
          </Link>
        </div>
      </div>
    </div>
  )
}
