import { Link } from 'react-router-dom'
import MediaImage from '../ui/MediaImage'
import { resolveAltText } from '../../utils/media'
import { isPortraitMedia } from '../../utils/mediaAspect'
import { formatShortDate } from '../../utils/format'
import { resolveReadingTime } from '../../utils/readingTime'

/**
 * variant: 'lead' | 'secondary' | 'horizontal' | 'compact' | 'grid'
 * posterAware (grid and horizontal): a portrait/square hero image (an
 * original 4:5 poster) is shown whole in a 4:5 frame on a soft blush ground
 * instead of being cropped (3:2 in the grid, square in the horizontal
 * thumbnail). Landscape images, and images whose dimensions are unknown,
 * keep the ordinary crop. Used by series archives built around posters.
 * Article URLs are flat: /{slug} — never /articles/{slug}.
 *
 * `article` must be a normalized object from api/articles.js — its
 * `author`/`topic` fields are already resolved there (mapArticle for real
 * mode, enrichMockArticle for mock mode). This component never looks
 * authors/topics up itself.
 */
export default function ArticleCard({ article, variant = 'grid', headingLevel = 2, posterAware = false }) {
  if (!article) return null
  const { author, topic } = article
  const href = `/${article.slug}`

  if (variant === 'lead') {
    // The homepage hero passes headingLevel={1}: its lead story is the page's H1.
    const LeadHeading = headingLevel === 1 ? 'h1' : 'h2'
    return (
      <article className="group relative">
        <Link to={href} className="block overflow-hidden rounded-media">
          <MediaImage
            media={article.heroMedia}
            variant="large"
            mediaPath={article.heroImage}
            alt={resolveAltText(article.heroMedia, article.title)}
            width={1400}
            height={933}
            // This variant is only ever used once, for the homepage's
            // selected lead article (see HeroModule) — genuinely the
            // page's LCP candidate, so it keeps `priority`. Roughly 2/3
            // of the content column on desktop (lg:col-span-2 of 3),
            // full width below that.
            sizes="(min-width: 1024px) 66vw, 100vw"
            priority
            className="aspect-[3/2] w-full object-cover transition-transform duration-500 ease-out group-hover:scale-[1.02]"
          />
        </Link>
        <div className="mt-5">
          {topic && (
            <Link to={`/topics/${topic.slug}`} className="eyebrow">
              {topic.name}
            </Link>
          )}
          <LeadHeading className="mt-2 font-serif text-3xl font-semibold leading-tight text-charcoal sm:text-4xl lg:text-[2.75rem]">
            <Link to={href} className="transition-colors hover:text-burgundy-600">
              {article.title}
            </Link>
          </LeadHeading>
          <p className="mt-3 max-w-xl text-base text-charcoal-600">{article.excerpt}</p>
          <div className="mt-4 flex items-center gap-2 text-sm text-charcoal-600">
            {author && <span className="font-medium text-charcoal">{author.name}</span>}
            <span aria-hidden="true">&middot;</span>
            <span>{formatShortDate(article.publishDate)}</span>
            <span aria-hidden="true">&middot;</span>
            <span>{resolveReadingTime(article)} min read</span>
          </div>
        </div>
      </article>
    )
  }

  if (variant === 'horizontal') {
    const poster = posterAware && isPortraitMedia(article.heroMedia)
    return (
      <article className="group flex gap-4 sm:gap-5">
        <Link to={href} className={poster
          ? 'block w-32 shrink-0 overflow-hidden rounded-media bg-blush-50 sm:w-40'
          : 'block w-32 shrink-0 overflow-hidden rounded-media sm:w-40'}>
          <MediaImage
            media={article.heroMedia}
            variant={poster ? 'card' : 'thumbnail'}
            mediaPath={article.heroImage}
            alt={resolveAltText(article.heroMedia, article.title)}
            width={400}
            height={poster ? 500 : 400}
            aspect={poster ? 4 / 5 : 1}
            sizes="(min-width: 640px) 160px, 128px"
            className={poster
              ? 'aspect-[4/5] w-full object-contain transition-transform duration-500 group-hover:scale-[1.02]'
              : 'aspect-square w-full object-cover transition-transform duration-500 group-hover:scale-105'}
          />
        </Link>
        <div className="flex flex-col justify-center">
          {topic && <span className="eyebrow">{topic.name}</span>}
          <h3 className="mt-1.5 font-serif text-lg font-semibold leading-snug text-charcoal sm:text-xl">
            <Link to={href} className="transition-colors hover:text-burgundy-600">
              {article.title}
            </Link>
          </h3>
          <div className="mt-2 text-xs text-charcoal-600">
            {author?.name} &middot; {formatShortDate(article.publishDate)}
          </div>
        </div>
      </article>
    )
  }

  if (variant === 'compact') {
    return (
      <article className="border-t border-taupe-200 py-4 first:border-t-0 first:pt-0">
        <h4 className="font-serif text-base font-semibold leading-snug text-charcoal">
          <Link to={href} className="transition-colors hover:text-burgundy-600">
            {article.title}
          </Link>
        </h4>
        <div className="mt-1.5 text-xs text-charcoal-600">{formatShortDate(article.publishDate)}</div>
      </article>
    )
  }

  // default grid card
  const poster = posterAware && isPortraitMedia(article.heroMedia)
  return (
    <article className="group flex flex-col">
      <Link to={href} className={poster ? 'block overflow-hidden rounded-media bg-blush-50' : 'block overflow-hidden rounded-media'}>
        <MediaImage
          media={article.heroMedia}
          variant={poster ? 'medium' : 'card'}
          mediaPath={article.heroImage}
          alt={resolveAltText(article.heroMedia, article.title)}
          width={800}
          height={poster ? 1000 : 533}
          sizes="(min-width: 1024px) 25vw, (min-width: 640px) 50vw, 100vw"
          className={poster
            ? 'aspect-[4/5] w-full object-contain transition-transform duration-500 group-hover:scale-[1.02]'
            : 'aspect-[3/2] w-full object-cover transition-transform duration-500 group-hover:scale-105'}
        />
      </Link>
      <div className="mt-4 flex flex-1 flex-col">
        {topic && (
          <Link to={`/topics/${topic.slug}`} className="eyebrow">
            {topic.name}
          </Link>
        )}
        <h3 className="mt-2 font-serif text-xl font-semibold leading-snug text-charcoal">
          <Link to={href} className="transition-colors hover:text-burgundy-600">
            {article.title}
          </Link>
        </h3>
        <p className="mt-2 line-clamp-2 text-sm text-charcoal-600">{article.excerpt}</p>
        <div className="mt-3 text-xs text-charcoal-600">
          {author?.name} &middot; {formatShortDate(article.publishDate)}
        </div>
      </div>
    </article>
  )
}
