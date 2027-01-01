import { useEffect, useState } from 'react'
import { fetchSeriesBySlug, mapSeriesDetail } from '../../api/taxonomies'
import { fetchArticles, mapArticle } from '../../api/articles'
import ArticleCard from '../cards/ArticleCard'
import SectionHeading from '../ui/SectionHeading'
import { orderWithPicks } from '../../utils/editorialPicks'

export default function SeriesFeatureModule({ module }) {
  // Hard load of "/": the server already fetched both (module.initialData).
  const initialSeries = module.initialData?.series
  // `series: null` is the server's 404 answer (nothing to show).
  const seriesNotFound = Boolean(module.initialData) && module.initialData.series === null
  const initialArticles = module.initialData?.articles
  const [seriesItem, setSeriesItem] = useState(() => (initialSeries ? mapSeriesDetail(initialSeries) : seriesNotFound ? null : undefined))
  const [items, setItems] = useState(() => (initialArticles ? initialArticles.map(mapArticle) : []))
  // 'loading' | 'error' | 'success' for the nested articles fetch only —
  // the Series entity itself is already guarded below (!seriesItem). This
  // separately guards against a resolved Series with zero eligible
  // stories rendering an empty ArticleCard grid, without hiding the
  // module while that second fetch is still in flight or has failed.
  const [storiesStatus, setStoriesStatus] = useState(initialArticles ? 'success' : 'loading')

  useEffect(() => {
    if (!module.seriesSlug || seriesNotFound || (initialSeries && initialArticles)) return
    let active = true
    fetchSeriesBySlug(module.seriesSlug)
      .then((data) => {
        if (!active) return
        setSeriesItem(data)
        if (!data) return
        // Fallback only (the server normally resolves this module, picks
        // included): editor-featured stories of this series first.
        const limit = module.itemCount || 3
        const picks = Array.isArray(module.articleSlugs) ? module.articleSlugs : []
        fetchArticles({ series: module.seriesSlug, pageSize: picks.length ? 24 : limit, per_page: picks.length ? 24 : limit })
          .then((res) => {
            if (!active) return
            setItems(orderWithPicks(res.items, picks).slice(0, limit))
            setStoriesStatus('success')
          })
          .catch(() => active && setStoriesStatus('error'))
      })
      .catch(() => active && setSeriesItem(null))
    return () => {
      active = false
    }
  }, [module.seriesSlug, module.itemCount, module.articleSlugs, initialSeries, initialArticles, seriesNotFound])

  if (!module.seriesSlug || !seriesItem) return null
  if (storiesStatus === 'success' && items.length === 0) return null

  // Studio options: eyebrow, intro text (the module's subheading, else the
  // series description), background tone and the archive link label.
  // Full literal class strings: the server's first paint copies them
  // (backend first_paint.py CREAM_SECTION / BLUSH_SECTION).
  const sectionClass = module.tone === 'blush'
    ? 'border-t border-taupe-200 bg-blush-50 py-14 sm:py-16'
    : 'border-t border-taupe-200 bg-cream py-14 sm:py-16'
  return (
    <section className={sectionClass}>
      <div className="container-editorial">
        <SectionHeading
          eyebrow={module.eyebrow || 'Series'}
          heading={module.heading || seriesItem.name}
          subheading={module.subheading || seriesItem.description}
          viewAllHref={`/series/${seriesItem.slug}`}
          viewAllLabel={module.viewAllLabel || 'View series'}
        />
        <div className="mt-8 grid grid-cols-1 gap-x-8 gap-y-10 sm:grid-cols-3">
          {items.map((article) => (
            <ArticleCard key={article.id} article={article} posterAware />
          ))}
        </div>
      </div>
    </section>
  )
}

