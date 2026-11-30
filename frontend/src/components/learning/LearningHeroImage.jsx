import MediaImage from '../ui/MediaImage'

// Course and learning-path hero image with the Media Library metadata the
// editor stored: alt text (empty when none was written, so screen readers
// skip a purely decorative cover rather than hear the course title twice),
// plus the caption and credit when present. Nothing is invented: a missing
// caption or credit simply isn't shown. Long attributions wrap.
export default function LearningHeroImage({ media, width, height, aspect, className = 'w-full rounded-media object-cover' }) {
  if (!media) return null
  const caption = media.caption?.trim()
  const credit = media.credit?.trim()
  return (
    <figure className="w-full">
      <MediaImage media={media} variant="medium" alt={media.altText || ''} width={width} height={height} aspect={aspect} priority className={className} />
      {(caption || credit) && (
        <figcaption className="mt-2 text-xs leading-relaxed text-charcoal-600 [overflow-wrap:anywhere]">
          {caption}
          {caption && credit && ' '}
          {credit && <span className="text-charcoal-600/80">{caption ? '— ' : ''}{credit}</span>}
        </figcaption>
      )}
    </figure>
  )
}
