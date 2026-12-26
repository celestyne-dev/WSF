// Editor-picked stories first (in the editor's order), then the rest in
// their existing order; picks missing from `items` are skipped.
export function orderWithPicks(items, picks) {
  if (!picks?.length) return items
  const bySlug = new Map(items.map((a) => [a.slug, a]))
  const first = picks.map((slug) => bySlug.get(slug)).filter(Boolean)
  return [...first, ...items.filter((a) => !picks.includes(a.slug))]
}
