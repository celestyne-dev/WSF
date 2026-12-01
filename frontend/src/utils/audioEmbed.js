// Learning expansion Phase 5: defence in depth for external audio. The
// backend builds embed URLs only for Spotify, SoundCloud and Apple Podcasts
// (app/services/audio_embed.py); the browser still refuses to iframe
// anything that is not https on one of those players' own hosts. Every
// other link is an outbound "Listen" link.

const AUDIO_PLAYER_HOSTS = {
  'open.spotify.com': { provider: 'spotify', label: 'Spotify', height: 152 },
  'w.soundcloud.com': { provider: 'soundcloud', label: 'SoundCloud', height: 166 },
  'embed.podcasts.apple.com': { provider: 'apple_podcasts', label: 'Apple Podcasts', height: 175 },
}

export function audioPlayer(embedUrl) {
  if (!embedUrl || typeof embedUrl !== 'string') return null
  try {
    const parsed = new URL(embedUrl)
    if (parsed.protocol !== 'https:' || parsed.username || parsed.password) return null
    const player = AUDIO_PLAYER_HOSTS[parsed.hostname]
    if (!player) return null
    if (player.provider === 'spotify' && !parsed.pathname.startsWith('/embed/')) return null
    return player
  } catch {
    return null
  }
}

export function isAllowedAudioEmbedUrl(url) {
  return audioPlayer(url) !== null
}

// -> {state: 'empty'|'embed_code'|'invalid'|'embed'|'link', label}
export function describeAudioLink(url) {
  const value = (url || '').trim()
  if (!value) return { state: 'empty', label: null }
  if (/<\s*iframe|<\s*script|<\s*embed/i.test(value)) return { state: 'embed_code', label: null }
  let parsed
  try {
    parsed = new URL(value)
  } catch {
    return { state: 'invalid', label: null }
  }
  if (parsed.protocol !== 'https:' || /\s/.test(value)) return { state: 'invalid', label: null }
  const host = parsed.hostname.toLowerCase().replace(/^www\./, '')
  if (host === 'open.spotify.com') return { state: 'embed', label: 'Spotify' }
  if (host === 'soundcloud.com' || host === 'm.soundcloud.com') return { state: 'embed', label: 'SoundCloud' }
  if (host === 'podcasts.apple.com') return { state: 'embed', label: 'Apple Podcasts' }
  return { state: 'link', label: host }
}

export function audioLinkHint(url) {
  const info = describeAudioLink(url)
  if (info.state === 'embed_code') return { tone: 'error', text: 'Paste the episode’s link, not its embed code. Embed code is never accepted.' }
  if (info.state === 'invalid') return { tone: 'error', text: 'Enter a full link starting with https://' }
  if (info.state === 'embed') return { tone: 'ok', text: `${info.label} link detected: its player loads on the page after the visitor allows it.` }
  if (info.state === 'link') return { tone: 'info', text: `Learners get a “Listen on ${info.label}” link (only Spotify, SoundCloud and Apple Podcasts play on the page). Only link to audio you are allowed to share.` }
  return null
}

export function formatClock(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return '0:00'
  const s = Math.floor(seconds)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = String(s % 60).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`
}

export const PLAYBACK_RATES = [0.75, 1, 1.25, 1.5, 1.75, 2]
