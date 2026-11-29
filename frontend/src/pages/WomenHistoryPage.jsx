import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Search } from 'lucide-react'
import { fetchHistorySection, fetchHistoryStories } from '../api/history'
import useSeo from '../hooks/useSeo'
import Breadcrumb from '../components/ui/Breadcrumb'
import EmptyState from '../components/ui/EmptyState'
import FilterSelect from '../components/ui/FilterSelect'
import MediaImage from '../components/ui/MediaImage'
import PageLoader from '../components/ui/PageLoader'
import Pagination from '../components/ui/Pagination'
import NotFoundPage from './NotFoundPage'
import { historyQuery, storyPlaces, storyWomen } from '../utils/womenHistory'

// Women Who Shaped History (backend app/services/women_history.py). Every
// word and image here is CMS-managed; stories are ordinary published
// articles at their own flat URLs.
function StoryCard({ story, large = false }) {
  const place = storyPlaces(story)
  const women = storyWomen(story)
  const meta = [...story.periods.map((p) => p.label), ...story.impactAreas.map((a) => a.label)]
  return (
    <article className={`group flex h-full flex-col ${large ? 'lg:flex-row lg:gap-8' : ''}`}>
      {story.heroMedia && (
        <Link to={`/${story.slug}`} className={`block overflow-hidden bg-taupe-100 ${large ? 'lg:w-3/5' : ''}`} tabIndex={-1} aria-hidden="true">
          <MediaImage media={story.heroMedia} alt="" className="aspect-[16/10] w-full object-cover transition-transform duration-500 group-hover:scale-[1.02]" sizes={large ? '(min-width: 1024px) 60vw, 100vw' : '(min-width: 1024px) 33vw, 100vw'} />
        </Link>
      )}
      <div className={`flex flex-1 flex-col ${story.heroMedia ? (large ? 'mt-5 lg:mt-0' : 'mt-4') : ''}`}>
        {(women || place) && (
          <p className="eyebrow">{[women, place].filter(Boolean).join(' — ')}</p>
        )}
        <h3 className={`mt-2 font-serif font-semibold leading-snug text-charcoal ${large ? 'text-3xl sm:text-4xl' : 'text-xl'}`}>
          <Link to={`/${story.slug}`} className="transition-colors hover:text-burgundy-600">{story.title}</Link>
        </h3>
        {story.excerpt && <p className={`mt-3 text-charcoal-600 ${large ? 'text-base' : 'line-clamp-3 text-sm'}`}>{story.excerpt}</p>}
        {meta.length > 0 && (
          <ul className="mt-4 flex flex-wrap gap-2" aria-label="Period and area of impact">
            {meta.map((m) => <li key={m} className="bg-taupe-100 px-2 py-0.5 text-xs text-charcoal-600">{m}</li>)}
          </ul>
        )}
      </div>
    </article>
  )
}

export default function WomenHistoryPage() {
  const [section, setSection] = useState(undefined)
  const [stories, setStories] = useState(null)
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('q') || '')
  const filters = useMemo(() => ({
    q: params.get('q') || '', collection: params.get('collection') || '', period: params.get('period') || '',
    impact: params.get('impact') || '', continent: params.get('continent') || '', country: params.get('country') || '',
    page: Number(params.get('page')) || 1,
  }), [params])

  useSeo(section ? {
    title: section.seo?.title || `${section.title} | Women Shaping Futures`,
    description: section.seo?.description || section.description,
    canonical: `https://womenshapingfutures.org${section.path}`,
  } : { title: 'Women Who Shaped History | Women Shaping Futures' })

  useEffect(() => {
    let active = true
    fetchHistorySection().then((s) => active && setSection(s)).catch(() => active && setSection(null))
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!section) return undefined
    let active = true
    fetchHistoryStories(historyQuery(filters))
      .then((res) => active && setStories(res))
      .catch(() => active && setStories({ items: [], pagination: null, error: true }))
    return () => { active = false }
  }, [section, filters])

  function setFilter(key, value) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key === 'continent') next.delete('country')
    next.delete('page')
    setParams(next)
  }

  if (section === undefined) return <PageLoader />
  if (section === null) return <NotFoundPage />

  const countries = (section.regions || []).find((r) => r.region === filters.continent)?.countries
    || (section.regions || []).flatMap((r) => r.countries)
  const filtered = Boolean(filters.q || filters.collection || filters.period || filters.impact || filters.continent || filters.country)

  return (
    <div>
      <header className="relative border-b border-taupe-200 bg-cream">
        <div className="container-editorial grid gap-10 py-12 sm:py-16 lg:grid-cols-2 lg:items-center">
          <div>
            <Breadcrumb items={[{ label: 'Home', to: '/' }, { label: section.title }]} />
            <h1 className="mt-4 font-serif text-4xl font-semibold leading-tight text-charcoal sm:text-5xl">{section.title}</h1>
            {section.subtitle && <p className="mt-3 text-lg text-burgundy-600">{section.subtitle}</p>}
            {section.description && <p className="mt-5 max-w-xl text-base text-charcoal-600">{section.description}</p>}
          </div>
          {section.hero?.media && (
            <figure>
              <MediaImage media={section.hero.media} alt={section.hero.alt || ''} className="aspect-[4/3] w-full object-cover" sizes="(min-width: 1024px) 50vw, 100vw" priority />
              {(section.hero.credit || section.hero.license) && (
                <figcaption className="mt-2 text-xs text-charcoal-600">{[section.hero.credit, section.hero.license].filter(Boolean).join(' · ')}</figcaption>
              )}
            </figure>
          )}
        </div>
      </header>

      <div className="container-editorial py-12 sm:py-16">
        {section.featured && (
          <section aria-labelledby="history-featured" className="border-b border-taupe-200 pb-12">
            <h2 id="history-featured" className="sr-only">Featured story</h2>
            <StoryCard story={section.featured} large />
          </section>
        )}

        {section.supporting.length > 0 && (
          <section aria-labelledby="history-supporting" className="border-b border-taupe-200 py-12">
            <h2 id="history-supporting" className="font-serif text-2xl font-semibold text-charcoal">More remarkable women</h2>
            <div className="mt-8 grid grid-cols-1 gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
              {section.supporting.map((s) => <StoryCard key={s.slug} story={s} />)}
            </div>
          </section>
        )}

        {section.display?.showCollections !== false && section.collections.length > 0 && (
          <section aria-labelledby="history-collections" className="border-b border-taupe-200 py-12">
            <h2 id="history-collections" className="font-serif text-2xl font-semibold text-charcoal">Editorial collections</h2>
            <ul className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {section.collections.map((c) => (
                <li key={c.id}>
                  <button type="button" onClick={() => setFilter('collection', c.id)} aria-pressed={filters.collection === c.id}
                    className={`h-full w-full border p-5 text-left transition-colors ${filters.collection === c.id ? 'border-burgundy-600 bg-blush-50' : 'border-taupe-200 bg-white hover:border-burgundy-500/40'}`}>
                    <span className="block font-serif text-lg font-semibold text-charcoal">{c.label}</span>
                    {c.description && <span className="mt-1 block text-sm text-charcoal-600">{c.description}</span>}
                    <span className="mt-3 block text-xs font-semibold uppercase tracking-wide text-burgundy-600">{c.count} {c.count === 1 ? 'story' : 'stories'}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        {section.display?.showLatest !== false && (
          <section aria-labelledby="history-explore" className="pt-12">
            <h2 id="history-explore" className="font-serif text-2xl font-semibold text-charcoal">Explore the stories</h2>
            <form className="mt-6 flex flex-wrap items-end gap-4" role="search" onSubmit={(e) => { e.preventDefault(); setFilter('q', search.trim()) }}>
              <label className="flex flex-1 flex-col gap-1 text-xs font-semibold uppercase tracking-wide text-charcoal-600 sm:min-w-[16rem]">
                Search
                <span className="relative">
                  <Search size={15} aria-hidden="true" className="absolute left-3 top-1/2 -translate-y-1/2 text-charcoal-600" />
                  <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="A name or a story"
                    className="w-full border border-taupe-300 bg-white py-2 pl-9 pr-3 text-sm font-normal normal-case text-charcoal" />
                </span>
              </label>
              {section.collections.length > 0 && (
                <FilterSelect label="Collection" value={filters.collection} onChange={(v) => setFilter('collection', v)} options={section.collections.map((c) => ({ value: c.id, label: c.label }))} />
              )}
              {section.periods.length > 0 && (
                <FilterSelect label="Period" value={filters.period} onChange={(v) => setFilter('period', v)} options={section.periods.map((p) => ({ value: p.id, label: p.label }))} />
              )}
              {section.impactAreas.length > 0 && (
                <FilterSelect label="Area of impact" value={filters.impact} onChange={(v) => setFilter('impact', v)} options={section.impactAreas.map((a) => ({ value: a.id, label: a.label }))} />
              )}
              {section.regions.length > 0 && (
                <>
                  <FilterSelect label="Continent" value={filters.continent} onChange={(v) => setFilter('continent', v)} options={section.regions.map((r) => ({ value: r.region, label: r.region }))} />
                  <FilterSelect label="Country" value={filters.country} onChange={(v) => setFilter('country', v)} options={countries.map((c) => ({ value: c.code, label: c.name }))} />
                </>
              )}
              <button type="submit" className="btn-primary !py-2">Search</button>
            </form>

            <div className="mt-10" aria-live="polite">
              {stories === null ? (
                <div className="h-40 animate-pulse bg-taupe-100" />
              ) : stories.items.length === 0 ? (
                <EmptyState
                  title={filtered ? 'No stories match these filters' : 'Stories are on their way'}
                  description={filtered ? 'Try another collection, period or place, or clear the search.' : 'Our editors are preparing the first stories for this section.'}
                  action={filtered ? <button type="button" onClick={() => { setSearch(''); setParams(new URLSearchParams()) }} className="mt-4 text-sm font-semibold text-burgundy-600 hover:underline">Clear all filters</button> : null}
                />
              ) : (
                <>
                  <div className="grid grid-cols-1 gap-x-8 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
                    {stories.items.map((s) => <StoryCard key={s.slug} story={s} />)}
                  </div>
                  <Pagination pagination={stories.pagination} onPageChange={(p) => { const next = new URLSearchParams(params); next.set('page', String(p)); setParams(next); window.scrollTo({ top: 0 }) }} />
                </>
              )}
            </div>
          </section>
        )}
      </div>
    </div>
  )
}
