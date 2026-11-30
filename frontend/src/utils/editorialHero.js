// Article hero layout (shared with the server first paint in
// backend/app/services/first_paint.py — keep the class strings identical).
//
// Every hero keeps its natural proportions (no cropping of faces, heads or
// historical detail) and is capped in height: 300px on phones, 380px on
// tablets (md, 768px+), 450px on desktop (lg, 1024px+). The width follows
// the height, so portraits are centred at their own width instead of
// stretching to the container; landscape and square images shrink the
// same way, and wide images simply fill the 1120px column. The width/height
// attributes give the browser the ratio before loading (no layout shift).
export const HERO_FIGURE_CLASS = 'mx-auto w-fit min-w-[min(100%,22rem)] max-w-full'
export const HERO_IMAGE_CLASS = 'mx-auto block h-auto w-auto max-w-full max-h-[300px] md:max-h-[380px] lg:max-h-[450px] rounded-media object-contain'
// The caption never widens the figure: it wraps at the photo's width, and
// long credits/URLs break instead of overflowing.
export const HERO_CAPTION_CLASS = 'mt-3 w-0 min-w-full text-sm text-charcoal-600 [overflow-wrap:anywhere]'
export const HERO_MAX_HEIGHTS = { mobile: 300, tablet: 380, desktop: 450 }

// Displayed size for a hero of `aspect` (width / height) in a column of
// `columnWidth` px at a given max height (used by tests and documentation).
export function heroDisplaySize(aspect, columnWidth, maxHeight) {
  let width = Math.min(columnWidth, 1600)
  let height = width / aspect
  if (height > maxHeight) {
    height = maxHeight
    width = height * aspect
  }
  return { width: Math.round(width), height: Math.round(height) }
}
