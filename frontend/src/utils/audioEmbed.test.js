import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { audioLinkHint, audioPlayer, describeAudioLink, formatClock, isAllowedAudioEmbedUrl } from './audioEmbed.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('only the three allowlisted audio player hosts may be framed', () => {
  assert.equal(isAllowedAudioEmbedUrl('https://open.spotify.com/embed/episode/4rOoJ6Egrf8K2IrywzwOMk'), true)
  assert.equal(isAllowedAudioEmbedUrl('https://w.soundcloud.com/player/?url=x'), true)
  assert.equal(isAllowedAudioEmbedUrl('https://embed.podcasts.apple.com/gb/podcast/x/id1'), true)
  assert.equal(audioPlayer('https://open.spotify.com/embed/show/abc').height, 152)
  for (const bad of ['http://open.spotify.com/embed/episode/x', 'https://open.spotify.com/episode/x', 'https://evil.example/embed',
    'javascript:alert(1)', 'https://user:pw@w.soundcloud.com/player/', '', null]) {
    assert.equal(isAllowedAudioEmbedUrl(bad), false, String(bad))
  }
})

test('editor hints: embed code refused, other hosts are links only', () => {
  assert.equal(describeAudioLink('<iframe src="x">').state, 'embed_code')
  assert.equal(describeAudioLink('http://x.example/a.mp3').state, 'invalid')
  assert.equal(describeAudioLink('https://soundcloud.com/a/b').label, 'SoundCloud')
  assert.equal(describeAudioLink('https://www.example.org/ep1').state, 'link')
  assert.match(audioLinkHint('https://example.org/ep1').text, /Listen on example\.org/)
})

test('clock formatting', () => {
  assert.equal(formatClock(0), '0:00')
  assert.equal(formatClock(95.7), '1:35')
  assert.equal(formatClock(3725), '1:02:05')
  assert.equal(formatClock(NaN), '0:00')
})

test('protected audio: native accessible controls, no autoplay, speed, transcript, opt-in download', () => {
  const src = read('../components/learning/AudioBlock.jsx')
  assert.match(src, /<audio[\s\S]*?controls[\s\S]*?preload="metadata"/)
  assert.doesNotMatch(src, /autoPlay|autoplay=/)
  assert.match(src, /requestLearningAudioStream\(lessonId, block\.materialId\)/)
  assert.match(src, /block\.allowDownload &&/)
  assert.match(src, /PLAYBACK_RATES\.map/)
  assert.match(src, /Transcript/)
  // External players sit behind the consent gate and are sandboxed.
  assert.match(src, /hasConsent\('preferences'\)/)
  assert.match(src, /sandbox="allow-scripts allow-same-origin/)
})

test('a late-arriving resume position is not overwritten by the initial link request', () => {
  const src = read('../components/learning/AudioBlock.jsx')
  assert.match(src, /if \(at > 0\) resumeAt\.current = at/)
  assert.doesNotMatch(src, /resumeAt\.current = at \?\? resumeAt\.current/)
})
