// Pure helpers for Women Who Shaped History (unit-tested).

// The country/region line on a card, only from the women's own published
// profiles (never inferred). Several women in several countries -> joined.
export function storyPlaces(story) {
  const names = [...new Set((story?.women || []).map((w) => w.country?.name).filter(Boolean))]
  return names.join(' · ')
}

export function storyWomen(story) {
  return (story?.women || []).map((w) => w.name).join(', ')
}

// Only the filters the reader set, in the API's parameter names.
export function historyQuery({ q = '', collection = '', period = '', impact = '', country = '', continent = '', page = 1 } = {}) {
  const out = {}
  if (q.trim()) out.q = q.trim()
  for (const [k, v] of Object.entries({ collection, period, impact, country, continent })) if (v) out[k] = v
  if (page > 1) out.page = page
  return out
}

// Studio: a vocabulary entry can be removed only when no article uses it,
// or when the editor chose where those articles go.
export function removalNeedsReassignment(usage, id) {
  return (usage?.[id] || 0) > 0
}
