import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { fetchSeriesBySlug } from '../api/taxonomies'
import { fetchArticles } from '../api/articles'
import useSeo from '../hooks/useSeo'
import useBreadcrumbStructuredData from '../hooks/useBreadcrumbStructuredData'
import { resolveImage, resolveAltText } from '../utils/media'
import Breadcrumb from '../components/ui/Breadcrumb'
import MediaImage from '../components/ui/MediaImage'
import ArticleCard from '../components/cards/ArticleCard'
import ArticleContent from '../components/article/ArticleContent'
import SourceReferences from '../components/article/SourceReferences'
import ProfilePreviewList from '../components/article/ProfilePreviewList'
import EmptyState from '../components/ui/EmptyState'
import PageLoader from '../components/ui/PageLoader'
import Pagination from '../components/ui/Pagination'
import NotFoundPage from './NotFoundPage'

const PAGE_SIZE = 12

export default function SeriesDetailPage() {
  const { slug } = useParams()
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number.parseInt(params.get('page') || '1', 10) || 1)
  const topicFilter = params.get('topic') || ''
  const [seriesItem, setSeriesItem] = useState(undefined)
  const [articles, setArticles] = useState([])
  const [pagination, setPagination] = useState(null)
  const [storiesLoaded, setStoriesLoaded] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    let active = true
    setSeriesItem(undefined)
    setError(null)
    fetchSeriesBySlug(slug)
      .then((data) => active && setSeriesItem(data))
      .catch(() => active && setError('Something went wrong loading this series. Please try again.'))
    return () => {
      active = false
    }
  }, [slug])

  // The stories list: the existing public /articles list (series + optional
  // topic filter), paginated like every other public archive (?page=).
  useEffect(() => {
    if (!seriesItem) return undefined
    let active = true
    setStoriesLoaded(false)
    const query = { series: slug, page, per_page: PAGE_SIZE, pageSize: PAGE_SIZE }
    if (topicFilter) query.topic = topicFilter
    fetchArticles(query)
      .then((res) => {
        if (!active) return
        setArticles(res.items)
        setPagination(res.pagination || null)
      })
      .catch(() => active && setArticles([]))
      .finally(() => active && setStoriesLoaded(true))
    return () => {
      active = false
    }
  }, [seriesItem, slug, page, topicFilter])

  function updateParams(changes, { scroll = false } = {}) {
    const next = new URLSearchParams(params)
    Object.entries(changes).forEach(([key, value]) => (value ? next.set(key, String(value)) : next.delete(key)))
    setParams(next)
    if (scroll) window.scrollTo({ top: 0 })
  }

  // An empty archive (no published story, no editorial body) is reachable
  // but not indexed, matching the server (services/series_archive.py).
  const emptyArchive = Boolean(seriesItem) && storiesLoaded && !topicFilter && page === 1 && articles.length === 0
    && !(seriesItem.content?.length > 0) && !seriesItem.featuredArticle

  useSeo(
    seriesItem
      ? {
          title: seriesItem.seo?.title || `${seriesItem.name} | Women Shaping Futures`,
          description: seriesItem.seo?.description || seriesItem.description,
          canonical: seriesItem.seo?.canonical || `https://womenshapingfutures.org/series/${seriesItem.slug}`,
          robots: seriesItem.seo?.robots || (emptyArchive ? 'noindex, follow' : undefined),
          image: seriesItem.coverMedia ? resolveImage(seriesItem.coverMedia, { width: 1200, height: 630 }) : undefined,
        }
      : {},
  )

  useBreadcrumbStructuredData(
    seriesItem ? [{ label: 'Series', to: '/series' }, { label: seriesItem.name }] : null,
    seriesItem ? seriesItem.seo?.canonical || `https://womenshapingfutures.org/series/${seriesItem.slug}` : null,
  )

  if (error) return <div className="container-editorial py-20"><EmptyState title="Couldn't load this series" description={error} /></div>
  if (seriesItem === undefined) return <PageLoader />
  if (seriesItem === null) return <NotFoundPage />

  // GEO Phase 4C — see TopicDetailPage: the featured story is shown once,
  // in "Start here" (first unfiltered page), and dropped from the list.
  const featured = seriesItem.featuredArticle
  const showFeatured = Boolean(featured) && page === 1 && !topicFilter
  const stories = featured ? articles.filter((a) => a.slug !== featured.slug) : articles
  const hasDepth = seriesItem.content?.length > 0 || !!featured || seriesItem.people?.length > 0
  const topics = seriesItem.topics || []
  const activeTopic = topics.find((t) => t.slug === topicFilter)

  return (
    <div>
      {/* An editorial split hero rather than a shallow object-cover banner:
          the old layout forced every uploaded image (portrait, landscape,
          square) into a wide shallow box and cropped it to fit. Text now
          gets its own readable column instead of sitting on top of the
          image, and the image gets its own panel sized to show the full
          composition via object-contain — no new CMS field, no crop. */}
      <div className="border-b border-taupe-200">
        <div className="container-editorial py-14 lg:py-16">
          <div className="grid grid-cols-1 items-center gap-10 lg:mx-auto lg:max-w-[1220px] lg:grid-cols-[1fr_1.15fr] lg:gap-14">
            <div>
              <Breadcrumb items={[{ label: 'Series', to: '/series' }, { label: seriesItem.name }]} />
              <p className="eyebrow mt-5">Series</p>
              <h1 className="mt-2 font-serif text-4xl font-semibold leading-tight text-charcoal sm:text-5xl">{seriesItem.name}</h1>
              {seriesItem.subtitle && <p className="mt-2 font-serif text-xl italic text-charcoal-600">{seriesItem.subtitle}</p>}
              <p className="mt-4 max-w-md text-lg leading-relaxed text-charcoal-600">{seriesItem.description}</p>
              {seriesItem.sponsor && (
                <p className="mt-4 text-xs uppercase tracking-wide text-charcoal-600/70">Presented in partnership with {seriesItem.sponsor.name}</p>
              )}
            </div>
            {/* A fixed-height panel only at lg+ (mobile sizes to the
                image's own natural height instead, per spec, so nothing
                is ever cropped); `object-contain` lets a portrait image
                show in full, letterboxed in the panel's own background,
                while a landscape image naturally fills more of it. */}
            <div className="relative flex items-center justify-center overflow-hidden bg-cream lg:h-[520px]">
              <MediaImage
                media={seriesItem.coverMedia}
                variant="hero"
                mediaPath={seriesItem.coverImage}
                alt={resolveAltText(seriesItem.coverMedia, seriesItem.name)}
                width={1000}
                height={1000}
                aspect={1}
                tone="plum"
                sizes="(min-width: 1024px) 45vw, 100vw"
                priority
                className="h-auto w-full object-contain lg:h-full"
              />
            </div>
          </div>
        </div>
      </div>

      <div className={`container-editorial ${articles.length || hasDepth ? 'py-14' : 'py-10'}`}>
        {seriesItem.content?.length > 0 && (
          <div className="max-w-reading">
            <ArticleContent blocks={seriesItem.content} />
          </div>
        )}

        {showFeatured && (
          <section aria-labelledby="series-start-here" className="mt-12 bg-blush-50 p-6 sm:p-8 lg:max-w-4xl">
            <h2 id="series-start-here" className="font-serif text-2xl font-semibold text-charcoal">
              Start here
            </h2>
            <div className="mt-5">
              <ArticleCard article={featured} variant="horizontal" posterAware />
            </div>
          </section>
        )}

        <ProfilePreviewList id="series-people" heading="People in this series" items={seriesItem.people} basePath="/people" metaKey="title" />

        <section aria-labelledby="series-stories" className={hasDepth ? 'mt-14' : ''}>
          <h2 id="series-stories" className={hasDepth || topics.length > 1 ? 'mb-6 font-serif text-2xl font-semibold text-charcoal' : 'sr-only'}>
            {activeTopic ? `Stories about ${activeTopic.name}` : 'Latest stories in this series'}
          </h2>
          {topics.length > 1 && (
            <div role="group" aria-label="Filter stories by topic" className="mb-8 flex flex-wrap gap-2">
              {[{ slug: '', name: 'All stories' }, ...topics].map((t) => {
                const active = t.slug === topicFilter
                return (
                  <button
                    key={t.slug || 'all'}
                    type="button"
                    aria-pressed={active}
                    onClick={() => updateParams({ topic: t.slug, page: null })}
                    className={`rounded-full border px-4 py-1.5 text-sm font-medium transition-colors ${active ? 'border-plum-600 bg-plum-600 text-ivory' : 'border-taupe-300 bg-ivory text-charcoal hover:border-burgundy-500/40'}`}
                  >
                    {t.name}
                  </button>
                )
              })}
            </div>
          )}
          {!storiesLoaded ? (
            <PageLoader />
          ) : stories.length ? (
            <div className="grid grid-cols-1 gap-x-8 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
              {stories.map((a) => (
                <ArticleCard key={a.id} article={a} posterAware />
              ))}
            </div>
          ) : showFeatured ? null : (
            <EmptyState title={topicFilter ? 'No stories on this topic yet' : 'No stories published yet'} />
          )}
          <Pagination pagination={pagination} onPageChange={(p) => updateParams({ page: p > 1 ? p : null }, { scroll: true })} />
        </section>

        {topics.length > 0 && (
          <section aria-labelledby="series-related" className="mt-16 border-t border-taupe-200 pt-10">
            <h2 id="series-related" className="font-serif text-2xl font-semibold text-charcoal">Explore related coverage</h2>
            <ul className="mt-5 flex flex-wrap gap-x-6 gap-y-3">
              {topics.map((t) => (
                <li key={t.slug}>
                  <Link to={`/topics/${t.slug}`} className="font-medium text-burgundy-600 underline-offset-4 hover:underline">{t.name}</Link>
                </li>
              ))}
              <li>
                <Link to="/topics" className="font-medium text-burgundy-600 underline-offset-4 hover:underline">All topics</Link>
              </li>
            </ul>
          </section>
        )}

        {seriesItem.sources?.length > 0 && (
          <div className="max-w-reading">
            <SourceReferences sources={seriesItem.sources} id="series-sources" />
          </div>
        )}
      </div>
    </div>
  )
}
