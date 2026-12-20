import { Suspense, lazy, useEffect, useMemo, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { ArrowRight, ChevronDown, Clock, Sparkles } from 'lucide-react'
import { fetchArticleBySlug, fetchArticleRecommendations, mapArticle, mapArticleRecommendations } from '../api/articles'
import { fetchPersonBySlug } from '../api/people'
import { readBootstrap, consumeBootstrap } from '../utils/bootstrap'
import { resolveImage, resolveMediaImage, resolveAltText, mapMediaRef } from '../utils/media'
import { buildArticleStructuredData } from '../utils/articleStructuredData'
import { formatDate } from '../utils/format'
import { resolveReadingTime } from '../utils/readingTime'
import { trackEvent } from '../utils/analytics'
import useSeo from '../hooks/useSeo'
import useBreadcrumbStructuredData from '../hooks/useBreadcrumbStructuredData'
import PageLoader from '../components/ui/PageLoader'
import Breadcrumb from '../components/ui/Breadcrumb'
import { HERO_CAPTION_CLASS, HERO_FIGURE_CLASS, HERO_FRAME_CLASS, HERO_WIDTH_CLASS, heroImageClass } from '../utils/editorialHero'
import MediaImage from '../components/ui/MediaImage'
import ShareBar from '../components/ui/ShareBar'
import ArticleContent, { CtaBlock } from '../components/article/ArticleContent'
import NewsletterForm from '../components/ui/NewsletterForm'
import { buildArticleToc } from '../utils/headingToc'
import { isDisplayableUpdate } from '../utils/articleProvenance'
import { CTA_PRESETS } from '../constants/ctaPresets'
import SourceReferences from '../components/article/SourceReferences'
import SponsorPlacementStrip from '../components/sponsors/SponsorPlacementStrip'
import AdPlacement from '../components/ads/AdPlacement'
import { planInArticleAds } from '../utils/adPlacement'
import useMediaQuery from '../hooks/useMediaQuery'
import ArticleCard from '../components/cards/ArticleCard'
import SaveButton from '../components/account/SaveButton'
import PersonCard from '../components/cards/PersonCard'
import LearningProgramCard from '../components/cards/LearningProgramCard'
import ResourceCard from '../components/cards/ResourceCard'
import GeneralPage from './GeneralPage'

// Comments load after the article, in their own chunk, below the article
// body: never part of the server first paint or the first React commit.
const CommentsSection = lazy(() => import('../components/comments/CommentsSection'))

const SITE_ORIGIN = 'https://womenshapingfutures.org'

// A ghost/text-only Save control for the lighter article byline row —
// same SaveButton component/behavior underneath, just restyled via its
// optional `className` prop so it reads as a lightweight action next to
// ShareBar rather than a bordered toolbar button.
const BYLINE_SAVE_BUTTON_CLASS =
  'inline-flex shrink-0 items-center gap-1.5 text-sm font-medium text-charcoal-600 transition-colors hover:text-burgundy-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy-500 disabled:cursor-not-allowed disabled:opacity-60'

// Subtle, non-alarming editorial transparency notice — shown only when an
// editor has explicitly enabled it (article.aiDisclosureRequired) and
// written the disclosure copy themselves. Never generated automatically;
// see AdminArticleEditor's "AI / editorial transparency" section.
function AiDisclosureNotice({ text }) {
  if (!text) return null
  return (
    <div className="mt-6 flex max-w-[720px] items-start gap-2 border border-taupe-200 bg-taupe-100/50 px-4 py-2.5 text-xs text-charcoal-600">
      <Sparkles size={14} className="mt-0.5 shrink-0 text-charcoal-600/60" />
      <p>
        <span className="font-semibold text-charcoal-600/90">Generative AI disclosure. </span>
        {text}
      </p>
    </div>
  )
}

// Phase 5.5: editor-written topic disclaimers (Topic.disclaimer) for the
// published topics this article is tagged with. Never generated.
function TopicDisclaimers({ items }) {
  if (!items?.length) return null
  return (
    <aside aria-label="Topic disclaimer" className="mt-6 max-w-[720px] space-y-1.5 border-l-2 border-taupe-300 pl-4 text-xs text-charcoal-600">
      {items.map((d) => <p key={d.slug}>{d.text}</p>)}
    </aside>
  )
}

// The detail-page hero must show the complete uploaded image (no crop),
// unlike card/thumbnail presentations which are allowed to crop to a fixed
// ratio for grid consistency. Backend variants are generated with Pillow's
// thumbnail() (see utils/media.js), which preserves the source aspect
// ratio, so the real ratio to render at is whichever generated variant's
// dimensions we can read — largest/most-hero-like first — falling back to
// 3:2 only when no variant metadata is available at all (e.g. mock mode).
// "In this article": H2/H3 links using the same ids the body headings get
// (utils/headingToc.js). Desktop: top of the sticky right column.
// Mobile/tablet: a collapsed native disclosure above the body.
function TocLinks({ entries }) {
  return (
    <ol className="space-y-2 text-sm">
      {entries.map((h) => (
        <li key={h.id} className={h.level === 3 ? 'pl-3' : ''}>
          <a href={`#${h.id}`} className={`block leading-snug transition-colors hover:text-burgundy-600 ${h.level === 3 ? 'text-[13px] text-charcoal-600' : 'text-charcoal'}`}>
            {h.text}
          </a>
        </li>
      ))}
    </ol>
  )
}

// End-of-article author card (the byline above stays the primary credit).
function AuthorCard({ author }) {
  if (!author) return null
  return (
    <section aria-label="About the author" className="mt-14 flex gap-5 rounded-card border border-taupe-200 bg-white p-6 sm:p-7">
      <MediaImage media={author.photoMedia} variant="thumbnail" mediaPath={author.photo} alt="" width={128} height={128} aspect={1} sizes="64px" className="h-16 w-16 shrink-0 rounded-full object-cover" />
      <div className="min-w-0">
        <p className="eyebrow">About the author</p>
        <p className="mt-1 font-serif text-xl font-semibold text-charcoal">
          <Link to={`/authors/${author.slug}`} className="hover:text-burgundy-600">
            {author.name}
          </Link>
        </p>
        {(author.headline || author.role) && <p className="text-sm text-charcoal-600">{author.headline || author.role}</p>}
        {author.shortBio && <p className="mt-3 text-[15px] leading-relaxed text-charcoal-600">{author.shortBio}</p>}
        {author.expertise?.length > 0 && (
          <ul aria-label="Areas of expertise" className="mt-3 flex flex-wrap gap-2">
            {author.expertise.slice(0, 4).map((area) => (
              <li key={area} className="bg-taupe-100 px-2.5 py-1 text-xs font-medium text-charcoal-600">{area}</li>
            ))}
          </ul>
        )}
        <Link to={`/authors/${author.slug}`} className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-burgundy-600 hover:text-burgundy-700">
          View full profile <ArrowRight size={14} aria-hidden="true" />
        </Link>
      </div>
    </section>
  )
}

// One closing CTA, only when the editor hasn't already placed one in the
// body (a cta / Simple CTA block), so a reader is never asked twice.
// Reviewed by / Fact checked by / Expert contribution: only structured,
// recorded relationships to public profiles (never inferred, never free text).
function ExpertProvenance({ experts }) {
  if (!experts?.length) return null
  return (
    <ul aria-label="Editorial review" className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
      {experts.map((e) => (
        <li key={`${e.role}-${e.kind}-${e.slug}`} className="flex items-start gap-3">
          <MediaImage media={mapMediaRef(e.photo)} variant="thumbnail" alt="" width={80} height={80} aspect={1} sizes="40px" className="h-10 w-10 shrink-0 rounded-full object-cover" />
          <div className="min-w-0 text-sm">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-burgundy-600">{e.label}</p>
            <p className="font-semibold text-charcoal">
              <Link to={e.href} className="hover:text-burgundy-600">{e.name}</Link>
            </p>
            {e.line && <p className="text-xs text-charcoal-600">{e.line}</p>}
            {e.credentials?.[0] && (
              <p className="text-xs text-charcoal-600/80">
                {e.credentials[0].name}
                {e.credentials[0].issuer ? `, ${e.credentials[0].issuer}` : ''}
              </p>
            )}
          </div>
        </li>
      ))}
    </ul>
  )
}

// Relevant Learning and career tools for this story's Topics (server-chosen).
function KeepBuilding({ learning, resources }) {
  if (!learning?.length && !resources?.length) return null
  return (
    <section aria-labelledby="keep-building" className="mt-14 border-t border-taupe-200 pt-8">
      <p id="keep-building" className="eyebrow mb-5">Keep building</p>
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
        {learning.map((program) => (
          <LearningProgramCard key={`l-${program.id}`} program={program} />
        ))}
        {resources.map((resource) => (
          <ResourceCard key={`r-${resource.id}`} resource={resource} />
        ))}
      </div>
    </section>
  )
}

const END_OF_ARTICLE_CTA = { type: 'cta', style: 'soft', align: 'left', ...CTA_PRESETS.find((p) => p.key === 'career-hub').fields }


function getMediaAspect(media) {
  const preferred = [
    media?.variants?.hero,
    media?.variants?.large,
    media?.variants?.medium,
    media?.variants?.card,
    ...Object.values(media?.variants || {}),
  ].find((variant) => variant?.width > 0 && variant?.height > 0)

  return preferred ? preferred.width / preferred.height : 3 / 2
}

// Valid schema.org Article structured data for a published public article —
// same script[data-X-structured-data] create/update/cleanup-on-unmount
// pattern as useEventStructuredData/useResourceStructuredData/
// useJobStructuredData. The actual data shape lives in the pure, DOM-free
// buildArticleStructuredData() (utils/articleStructuredData.js) so it can
// be unit-tested without a DOM; this hook only owns the <script> mechanics.
function useArticleStructuredData(article, canonicalUrl, imageUrl) {
  const siteName = useSelector((s) => s.site.settings?.site?.name) || 'Women Shaping Futures'
  const siteUrl = useSelector((s) => s.site.settings?.site?.url)
  const siteLogo = useSelector((s) => s.site.settings?.branding?.logo)
  const siteLogoUrl = siteLogo ? resolveMediaImage(siteLogo, { variant: 'card', width: 512, height: 512 }).src : undefined

  useEffect(() => {
    const data = buildArticleStructuredData(article, canonicalUrl, {
      imageUrl,
      siteName,
      siteUrl,
      siteLogoUrl,
      authorBaseUrl: `${SITE_ORIGIN}/authors`,
      entityBaseUrl: SITE_ORIGIN,
    })
    if (!data) return

    let el = document.head.querySelector('script[data-article-structured-data]')
    if (!el) {
      el = document.createElement('script')
      el.type = 'application/ld+json'
      el.setAttribute('data-article-structured-data', 'true')
      document.head.appendChild(el)
    }
    el.textContent = JSON.stringify(data)
    return () => el?.remove()
  }, [article, canonicalUrl, imageUrl, siteName, siteUrl, siteLogoUrl])
}

export default function ArticlePage() {
  const { slug } = useParams()
  // WSF SEO Phase 2D — a hard load of /{slug} already has this exact
  // Article (the same public_article_schema() dump its own API would
  // return — see spa_shell.py's render_article_shell) embedded in the
  // initial HTML. Starting `article` from it here, in the lazy
  // initializer, means there's no undefined->PageLoader flash to avoid on
  // that hard load at all. A plain SPA navigation to a different slug (or
  // back to one whose bootstrap was already consumed) never matches, so
  // this only ever helps the one hard-load case it's meant for — the
  // effect below is what actually does the "skip the duplicate fetch"
  // work on every run, since this initializer doesn't re-run when `slug`
  // changes under client-side navigation.
  const [article, setArticle] = useState(() => {
    const bootstrap = readBootstrap('article', slug)
    return bootstrap ? mapArticle(bootstrap.data) : undefined
  })
  const [relatedPerson, setRelatedPerson] = useState(null)
  // Every recommendation block on this page comes from ONE server selection
  // (backend services/article_recommendations.py): this Article is never
  // recommended to itself, and no story appears twice on the page. On a
  // hard load it arrives with the Article bootstrap; otherwise one request.
  const [recs, setRecs] = useState(() => {
    const bootstrap = readBootstrap('article', slug)
    return bootstrap?.recommendations ? mapArticleRecommendations(bootstrap.recommendations) : null
  })
  const related = recs?.related || []
  const moreFromAuthor = recs?.moreFromAuthor || []
  const nextArticle = recs?.upNext || null
  const popular = recs?.sidebar || []
  const relatedArticlesBySlug = useMemo(
    () => Object.fromEntries((recs?.bodyArticles || []).map((a) => [a.slug, a])),
    [recs],
  )
  // Reported by SponsorPlacementStrip itself (see its own
  // onAvailabilityChange docstring) — never independently re-fetched or
  // re-derived here. Used only to decide whether the sidebar column is
  // worth reserving layout space for at all.
  const [hasSponsorSidebar, setHasSponsorSidebar] = useState(false)

  useEffect(() => {
    let active = true
    setRelatedPerson(null)

    // Secondary requests (related person, related/content-block articles,
    // next/popular) stay exactly as they were — non-critical, always
    // fetched client-side — whether `data` came from the bootstrap or the
    // primary fetch below.
    function loadSecondary(data) {
      if (!data) return

      if (data.relatedPersonSlugs?.[0]) {
        fetchPersonBySlug(data.relatedPersonSlugs[0])
          .then((p) => active && setRelatedPerson(p))
          .catch(() => {})
      }

      if (data.skipRecommendations) return
      fetchArticleRecommendations(data.slug)
        .then((r) => active && setRecs(r))
        .catch(() => {})
    }

    const bootstrap = readBootstrap('article', slug)
    if (bootstrap) {
      // This exact Article was already resolved server-side for this hard
      // load (see the lazy initializer above) — consume the bootstrap
      // (safe to call even if an earlier StrictMode dev double-invoke
      // already did) and skip the otherwise-duplicate fetchArticleBySlug
      // call entirely. Never reached on a later SPA navigation: the tag
      // is gone and `readBootstrap` returns null, so that case falls
      // through to the normal fetch below exactly as it did before.
      consumeBootstrap('article')
      const data = mapArticle(bootstrap.data)
      setArticle(data)
      if (bootstrap.recommendations) {
        setRecs(mapArticleRecommendations(bootstrap.recommendations))
        loadSecondary({ ...data, skipRecommendations: true })
      } else {
        loadSecondary(data)
      }
      return () => {
        active = false
      }
    }

    setArticle(undefined)
    setRecs(null)
    fetchArticleBySlug(slug).then((data) => {
      if (!active) return
      setArticle(data)
      loadSecondary(data)
    })

    return () => {
      active = false
    }
  }, [slug])

  const canonicalUrl = `${SITE_ORIGIN}/${slug}`
  // The single effective canonical this page commits to everywhere it
  // appears (the <link rel="canonical">, og:url, and the JSON-LD url/
  // mainEntityOfPage.@id below) — an editor-supplied CMS canonical
  // override always wins over the womenshapingfutures.org/{slug}
  // fallback, and every one of those four places must agree.
  const effectiveCanonicalUrl = article?.seo?.canonical || canonicalUrl

  // Priority for the social-share image: an explicit SEO/OG image the
  // editor picked (article.seo.ogImage, resolved server-side from
  // seo.ogImageMediaId — see ArticleSchema.get_seo) wins over the hero
  // image — and its alt text must come from that SAME image, never
  // cross-matched with the hero's alt text when the explicit image has
  // none of its own (an editor leaving alt blank on the OG image is a
  // real "no alt" case, not a reason to borrow an unrelated photo's alt).
  const hasExplicitOgImage = !!article?.seo?.ogImage
  const socialImagePath = hasExplicitOgImage ? article.seo.ogImage : article?.heroImage || null
  const socialImageAlt = hasExplicitOgImage ? article.seo.ogImageAlt || undefined : article?.heroImageAlt || undefined
  const socialImageUrl = socialImagePath ? resolveImage(socialImagePath, { width: 1200, height: 630 }) : undefined

  useSeo(
    article
      ? {
          title: article.seo?.title || article.title,
          description: article.seo?.description || article.excerpt,
          canonical: effectiveCanonicalUrl,
          image: socialImageUrl,
          imageAlt: socialImageAlt,
          robots: article.seo?.robots,
          type: 'article',
        }
      : {},
  )

  useArticleStructuredData(article, effectiveCanonicalUrl, socialImageUrl)
  const toc = useMemo(() => buildArticleToc(article?.content), [article?.content])
  // AdSense Phase 4: where the in-article units may go, and whether the
  // desktop sidebar unit exists at all on this screen.
  const adPlan = useMemo(() => planInArticleAds(article?.content), [article?.content])
  const advertisingActive = useSelector((s) => Boolean(s.site.settings?.advertising?.active))
  const wideScreen = useMediaQuery('(min-width: 1280px)')
  // Fixed "Home > Stories > Article title" hierarchy, matching the
  // server's own breadcrumb (spa_shell.py's render_article_shell) —
  // deliberately independent of the visible <Breadcrumb> below, which
  // keeps its own existing topic-aware trail unchanged.
  useBreadcrumbStructuredData(article ? [{ label: 'Stories', to: '/topics' }, { label: article.title }] : null, effectiveCanonicalUrl)

  useEffect(() => {
    if (article) trackEvent('article_view', { articleSlug: article.slug, topicSlugs: article.topicSlugs })
  }, [article])

  if (article === undefined) return <PageLoader />
  // No Article at this slug: a published general Page may live here.
  if (article === null) return <GeneralPage slug={slug} />

  const author = article.author
  const coAuthors = article.coAuthors || []
  const topic = article.topic
  const heroAspect = getMediaAspect(article.heroMedia)
  // Shown only when an editor recorded a substantive update after publishing,
  // and never a future date (same rule as the server first paint).
  const showUpdated = isDisplayableUpdate(article.editorialUpdatedAt, article.publishDate)
  const tocEntries = toc.entries
  const hasToc = tocEntries.length > 0
  const hasSidebarContent = popular.length > 0 || hasSponsorSidebar || hasToc
  const sidebarAd = hasSidebarContent && wideScreen && advertisingActive
  const contentBlocks = article.content || []
  const hasInlineCta = contentBlocks.some((b) => b?.type === 'cta' || b?.type === 'button')
  const hasInlineNewsletter = contentBlocks.some((b) => b?.type === 'newsletterCta')

  return (
    <article>
      <div className="container-editorial pt-6">
        <Breadcrumb items={topic ? [{ label: 'Stories', to: '/topics' }, { label: topic.name, to: `/topics/${topic.slug}` }, { label: article.title }] : [{ label: article.title }]} />
      </div>

      {/* Aligned to the same centered max-w-[1064px] composition the
          article body/sidebar group below uses, so the header's left
          edge lines up with the body's left edge on desktop — the inner
          920px wrapper controls content width only and is no longer
          separately centered. */}
      <header className="container-editorial mt-8">
        <div className="mx-auto max-w-[1064px]">
          <div className="max-w-[920px]">
            {topic && (
              <Link to={`/topics/${topic.slug}`} className="eyebrow">
                {topic.name}
              </Link>
            )}
            <h1 className="mt-4 max-w-[820px] font-serif text-[2.75rem] font-semibold leading-[1.05] text-charcoal sm:text-[3.5rem] lg:text-[3.75rem]">
              {article.title}
            </h1>
            {article.subtitle && (
              <p className="mt-5 max-w-[640px] font-serif text-xl italic leading-relaxed text-charcoal-600 sm:text-2xl">{article.subtitle}</p>
            )}

            {article.isSponsored && (article.sponsorRecord || article.sponsor) && (
              <div className="mt-5 flex items-center gap-2 border border-dashed border-taupe-300 bg-blush-50 px-4 py-2 text-xs text-charcoal-600">
                <span className="font-semibold uppercase tracking-wide text-burgundy-600">
                  {article.sponsorRecord?.disclosureLabel || 'Sponsored'}
                </span>
                <span>
                  {article.sponsorRecord
                    ? article.sponsorRecord.publicName || article.sponsorRecord.organization?.name
                    : article.sponsor?.disclosure}
                </span>
              </div>
            )}

            {/* Byline + actions — a single light rule above and below, never
                a filled "toolbar" box. Author info first on every
                breakpoint; actions sit opposite on desktop and move
                cleanly beneath on mobile instead of compressing. */}
            <div className="mt-8 flex flex-col gap-5 border-y border-taupe-200 py-6 lg:flex-row lg:items-center lg:justify-between">
              <div className="flex min-w-0 items-center gap-3">
                {author && (
                  <MediaImage media={author.photoMedia} variant="thumbnail" mediaPath={author.photo} alt={resolveAltText(author.photoMedia, author.name)} width={96} height={96} aspect={1} sizes="48px" className="h-12 w-12 rounded-full object-cover" />
                )}
                <div className="min-w-0 text-sm">
                  <p className="font-semibold text-charcoal">
                    By{' '}
                    {author && (
                      <Link to={`/authors/${author.slug}`} className="hover:text-burgundy-600">
                        {author.name}
                      </Link>
                    )}
                    {coAuthors.map((c) => (
                      <span key={c.slug}>
                        {' '}
                        &amp;{' '}
                        <Link to={`/authors/${c.slug}`} className="hover:text-burgundy-600">
                          {c.name}
                        </Link>
                      </span>
                    ))}
                  </p>
                  {author?.role && <p className="text-xs text-charcoal-600/70">{author.role}</p>}
                  <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-charcoal-600">
                    <span>{formatDate(article.publishDate)}</span>
                    {showUpdated && (
                      <>
                        <span aria-hidden="true">&middot;</span>
                        <span>Updated {formatDate(article.editorialUpdatedAt)}</span>
                      </>
                    )}
                    <span aria-hidden="true">&middot;</span>
                    <span className="inline-flex items-center gap-1">
                      <Clock size={13} /> {resolveReadingTime(article)} min read
                    </span>
                  </p>
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-4">
                <SaveButton contentType="article" contentId={article.id} className={BYLINE_SAVE_BUTTON_CLASS} />
                <span aria-hidden="true" className="hidden h-5 w-px bg-taupe-300 sm:block" />
                <ShareBar title={article.title} url={canonicalUrl} trackEventName="article_share_click" trackPayload={{ articleSlug: article.slug }} />
              </div>
            </div>

            <ExpertProvenance experts={article.experts} />
            {article.aiDisclosureRequired && <AiDisclosureNotice text={article.aiDisclosureText} />}
            <TopicDisclaimers items={article.topicDisclaimers} />
          </div>
        </div>
      </header>

      {/* Hero — wider than the reading column but deliberately capped
          well short of the full container, so it reads as a considered
          editorial image rather than a dominating banner. */}
      <div className="container-editorial mt-6 md:mt-8">
        <div className={HERO_WIDTH_CLASS}>
          {/* Full-width editorial hero (utils/editorialHero.js): the frame
              spans the article grid; the image is centred at its natural
              proportions, capped by orientation, never cropped. */}
          <figure className={HERO_FIGURE_CLASS}>
            <div className={HERO_FRAME_CLASS}>
              <MediaImage
                media={article.heroMedia}
                variant="hero"
                mediaPath={article.heroImage}
                alt={resolveAltText(article.heroMedia, article.title)}
                width={1600}
                height={Math.round(1600 / heroAspect)}
                aspect={heroAspect}
                sizes="(min-width: 1064px) 1064px, 100vw"
                priority
                className={heroImageClass(heroAspect)}
              />
            </div>
            {(article.heroImageCaption || article.heroImageCredit) && (
              <figcaption className={HERO_CAPTION_CLASS}>
                {article.heroImageCaption}
                {article.heroImageCredit && <span className="ml-1 text-charcoal-600/70">— {article.heroImageCredit}</span>}
              </figcaption>
            )}
          </figure>
        </div>
      </div>

      {/* Reading column + sidebar, centered as one group within the site
          container. The `minmax(0,720px)` track caps the body at 720px
          even inside the wider container, so it never grows to fill the
          leftover width the way a plain two-column grid would — that
          leftover is exactly what used to read as "pushed left." When
          there's no sidebar content at all, this collapses to a single
          centered reading column with nothing reserved on the right; the
          `<aside>` itself stays mounted in both cases (SponsorPlacementStrip
          is never unmounted/remounted by this toggle) so its own fetch
          only ever runs once. */}
      {/* No top margin: the body's first block (mt-6) sets the ~24px gap
          below the caption; the mobile contents box and sidebar match it. */}
      <div className="container-editorial">
        <div className={hasSidebarContent ? `mx-auto max-w-[1064px] lg:grid lg:grid-cols-[minmax(0,720px)_280px] lg:gap-x-16${sidebarAd ? ' lg:grid-rows-[1fr_auto]' : ''}` : 'mx-auto max-w-reading'}>
          <div className={sidebarAd ? 'min-w-0 lg:row-span-2' : 'min-w-0'}>
            {hasToc && (
              <details className="group mb-8 mt-6 rounded-card border border-taupe-200 bg-white lg:hidden">
                <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-semibold text-charcoal [&::-webkit-details-marker]:hidden">
                  In this article
                  <ChevronDown size={18} aria-hidden="true" className="text-charcoal-600 transition-transform group-open:rotate-180" />
                </summary>
                <nav aria-label="In this article" className="border-t border-taupe-200 px-4 py-4">
                  <TocLinks entries={tocEntries} />
                </nav>
              </details>
            )}
            <ArticleContent
              variant="article"
              blocks={article.content}
              relatedArticlesBySlug={relatedArticlesBySlug}
              headingIdForBlock={(block, i) => toc.idByIndex.get(i)}
              afterBlock={(i) => {
                // AdSense Phase 4: in-article units between top-level blocks
                // (utils/adPlacement.js). Each renders only when the server
                // and the visitor's consent allow it; nothing otherwise.
                if (i === adPlan.inArticle1) return <AdPlacement kind="article" slug={article.slug} slot="inArticle1" />
                if (i === adPlan.inArticle2) return <AdPlacement kind="article" slug={article.slug} slot="inArticle2" />
                return null
              }}
            />
            <SourceReferences sources={article.sources} />
            {relatedPerson && (
              <div className="mt-14 rounded-card border border-taupe-200 bg-ivory p-6 sm:p-7">
                <p className="eyebrow mb-3">Featured in this story</p>
                <div className="max-w-[220px]">
                  <PersonCard person={relatedPerson} />
                </div>
              </div>
            )}
            <AuthorCard author={author} />
            <KeepBuilding learning={recs?.learning || []} resources={recs?.resources || []} />
            {!hasInlineCta && <CtaBlock block={END_OF_ARTICLE_CTA} />}

            {nextArticle && (
              <div className="mt-16 border-t-2 border-charcoal pt-8">
                <p className="eyebrow mb-3">Up next</p>
                <Link to={`/${nextArticle.slug}`} className="font-serif text-2xl font-semibold leading-snug text-charcoal transition-colors hover:text-burgundy-600 sm:text-3xl">
                  {nextArticle.title} &rarr;
                </Link>
                {(nextArticle.topic?.name || nextArticle.publishDate) && (
                  <p className="mt-3 text-sm text-charcoal-600">
                    {nextArticle.topic?.name}
                    {nextArticle.topic?.name && nextArticle.publishDate && <span aria-hidden="true"> &middot; </span>}
                    {nextArticle.publishDate && formatDate(nextArticle.publishDate)}
                  </p>
                )}
              </div>
            )}
            <Suspense fallback={null}>
              <CommentsSection slug={article.slug} />
            </Suspense>
          </div>

          {/* The wrapper is the sticky contents column's own box: a sticky
              element is bounded by its parent, so the column sticks only
              within this wrapper (grid row 1) and can never slide over the
              sidebar advertisement in row 2. Always mounted, like the aside. */}
          <div className={sidebarAd ? 'lg:col-start-2 lg:row-start-1' : undefined}>
          <aside className={hasSidebarContent ? 'mt-14 space-y-10 lg:mt-6 lg:sticky lg:top-28' : 'mt-14 space-y-10'}>
            {hasToc && (
              <nav aria-label="In this article" className="hidden border-l-2 border-burgundy-500 pl-5 lg:block">
                <p className="eyebrow mb-4">In this article</p>
                <TocLinks entries={tocEntries} />
              </nav>
            )}
            <SponsorPlacementStrip placementKey="article_sidebar" layout="stack" onAvailabilityChange={setHasSponsorSidebar} />
            {popular.length > 0 && (
              <div>
                <p className="eyebrow mb-4">More on WSF</p>
                {/* ArticleCard's own "compact" variant already supplies
                    the subtle divider between items (border-t, with
                    first:border-t-0 on the true first child) — rendered
                    as direct siblings here, unwrapped, so that first-child
                    rule still resolves against the real list position
                    rather than a single-item wrapper. */}
                {popular.map((a) => (
                  <ArticleCard key={a.id} article={a} variant="compact" />
                ))}
              </div>
            )}
          </aside>
          </div>
          {/* AdSense Phase 4: desktop sidebar unit (1280px and wider only;
              never rendered, so never requested, on smaller screens). Its own
              grid row below the sticky contents, so it never sticks, never
              covers the contents list and sits apart from navigation and
              membership buttons, at the end of the article. */}
          {sidebarAd && (
            <div className="lg:col-start-2 lg:row-start-2 lg:self-end">
              <AdPlacement kind="article" slug={article.slug} slot="sidebar" />
            </div>
          )}
        </div>
      </div>

      {related.length > 0 && (
        <div className="container-editorial mt-20 border-t border-taupe-200 py-16">
          <p className="eyebrow mb-6">Related reading</p>
          <div className="grid grid-cols-1 gap-x-8 gap-y-10 sm:grid-cols-3">
            {related.map((a) => (
              <ArticleCard key={a.id} article={a} />
            ))}
          </div>
        </div>
      )}

      {moreFromAuthor.length > 0 && (
        <div className="container-editorial border-t border-taupe-200 py-16">
          <p className="eyebrow mb-6">More from {author?.name}</p>
          <div className="grid grid-cols-1 gap-x-8 gap-y-10 sm:grid-cols-3">
            {moreFromAuthor.map((a) => (
              <ArticleCard key={a.id} article={a} />
            ))}
          </div>
        </div>
      )}

      {!hasInlineNewsletter && (
        <section aria-labelledby="article-newsletter-title" className="container-editorial pb-16">
          <div className="mx-auto max-w-[1064px] rounded-card bg-plum-600 px-6 py-10 text-center sm:px-10">
            <h2 id="article-newsletter-title" className="font-serif text-2xl font-semibold text-ivory sm:text-3xl">
              Get stories like this every week
            </h2>
            <p className="mx-auto mt-2 max-w-md text-sm text-ivory/85">WSF Weekly: one thoughtful email with the best of Women Shaping Futures.</p>
            <div className="mx-auto mt-6 flex max-w-md justify-center">
              <NewsletterForm variant="dark" source="article-end" />
            </div>
          </div>
        </section>
      )}
    </article>
  )
}
