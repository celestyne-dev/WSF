// The real width/height ratio of a media reference, or null when unknown.
// Prefers a generated variant (each keeps the source aspect, see the
// backend's thumbnail()), then the original's own dimensions.
export function mediaAspect(media) {
  const variants = media?.variants && typeof media.variants === 'object' ? media.variants : {}
  const found = [variants.hero, variants.large, variants.medium, variants.card, ...Object.values(variants), media]
    .find((v) => v?.width > 0 && v?.height > 0)
  return found ? found.width / found.height : null
}

// Portrait or square artwork (an original 4:5 poster, say): shown whole,
// never cropped into a landscape frame.
export const PORTRAIT_MAX_ASPECT = 1.05
export function isPortraitMedia(media) {
  const ratio = mediaAspect(media)
  return ratio !== null && ratio <= PORTRAIT_MAX_ASPECT
}
