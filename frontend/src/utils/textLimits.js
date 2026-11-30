// Server column limits for image text (backend app/models/media.py and
// app/models/article.py). Keep in sync: the server returns a 422 field error
// above these, and never truncates a credit.
export const TEXT_LIMITS = { altText: 255, caption: 500, credit: 2000, copyrightSource: 255 }

export function remainingLabel(text, max) {
  const used = (text || '').length
  if (used >= max) return `Limit reached: ${max} characters. Shorten it rather than cut the source.`
  return `${used} / ${max} characters`
}
