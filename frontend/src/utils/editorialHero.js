// "Full-width editorial" article hero (shared with the server first paint in
// backend/app/services/first_paint.py — keep every class string and the
// orientation thresholds identical; a backend test compares them).
//
// The hero frame spans the article grid (1064px, the header + body grid,
// a little wider than the 720px text column) on a soft warm panel. The
// image sits centred inside at its natural proportions — never stretched,
// never cropped — capped in height by orientation and breakpoint, so
// portraits and squares get real presence and landscapes fill the frame.
// The width/height attributes give the ratio before load (no layout shift).
export const HERO_WIDTH_CLASS = 'mx-auto max-w-[1064px]'
export const HERO_FIGURE_CLASS = 'w-full'
export const HERO_FRAME_CLASS = 'w-full overflow-hidden rounded-media bg-taupe-100/70'
export const HERO_IMAGE_BASE_CLASS = 'mx-auto block h-auto w-auto max-w-full object-contain'
export const HERO_CAPTION_CLASS = 'mt-3 text-sm text-charcoal-600 [overflow-wrap:anywhere]'

// Max display heights (px): mobile / tablet (md, 768+) / desktop (lg, 1024+).
export const HERO_MAX_HEIGHTS = {
  landscape: { mobile: 320, tablet: 440, desktop: 520 },
  portrait: { mobile: 420, tablet: 520, desktop: 640 },
  square: { mobile: 400, tablet: 500, desktop: 620 },
}
export const HERO_ORIENTATION_CLASSES = {
  landscape: 'max-h-[320px] md:max-h-[440px] lg:max-h-[520px]',
  portrait: 'max-h-[420px] md:max-h-[520px] lg:max-h-[640px]',
  square: 'max-h-[400px] md:max-h-[500px] lg:max-h-[620px]',
}

// width / height. Within ~13% of square counts as square.
export const HERO_SQUARE_MIN = 0.87
export const HERO_SQUARE_MAX = 1.15

export function heroOrientation(aspect) {
  if (!(aspect > 0) || aspect >= HERO_SQUARE_MAX) return 'landscape'
  if (aspect <= HERO_SQUARE_MIN) return 'portrait'
  return 'square'
}

export function heroImageClass(aspect) {
  return `${HERO_IMAGE_BASE_CLASS} ${HERO_ORIENTATION_CLASSES[heroOrientation(aspect)]}`
}

// Displayed size of a hero of `aspect` in a frame of `frameWidth` px on a
// device ('mobile' | 'tablet' | 'desktop'), for tests and documentation.
export function heroDisplaySize(aspect, frameWidth, device) {
  const maxHeight = HERO_MAX_HEIGHTS[heroOrientation(aspect)][device]
  let width = Math.min(frameWidth, 1600)
  let height = width / aspect
  if (height > maxHeight) {
    height = maxHeight
    width = height * aspect
  }
  return { width: Math.round(width), height: Math.round(height) }
}
