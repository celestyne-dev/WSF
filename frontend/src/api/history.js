import { apiClient } from './client'
import { mapArticle } from './articles'
import { mapMediaRef } from '../utils/media'

// Women Who Shaped History (backend app/api/v1/history.py). Story cards are
// ordinary public article cards plus the published women in the story and
// the section's labels; nothing here derives or completes facts.
export function mapStory(s) {
  if (!s) return null
  return {
    ...mapArticle(s),
    women: (s.women || []).map((w) => ({ name: w.name, slug: w.slug, country: w.country || null })),
    periods: s.periods || [],
    collections: s.collections || [],
    impactAreas: s.impactAreas || [],
  }
}

export async function fetchHistorySection() {
  try {
    const { data } = await apiClient.get('/history')
    return {
      ...data,
      hero: data.hero ? { ...data.hero, media: mapMediaRef(data.hero.media) } : null,
      featured: mapStory(data.featured),
      supporting: (data.supporting || []).map(mapStory),
    }
  } catch (err) {
    if (err?.response?.status === 404) return null
    throw err
  }
}

export async function fetchHistoryStories(params = {}) {
  const { data } = await apiClient.get('/history/stories', { params })
  return { items: (data.items || []).map(mapStory), pagination: data.pagination }
}

export async function fetchHistoryAdmin() {
  const { data } = await apiClient.get('/admin/history')
  return data
}

export async function saveHistoryAdmin(config) {
  const { data } = await apiClient.put('/admin/history', config)
  return data
}
