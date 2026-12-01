import { useEffect, useId, useRef, useState } from 'react'
import { Download, ExternalLink, Headphones, Play } from 'lucide-react'
import { requestLearningAudioStream, requestLearningMaterialDownload } from '../../api/learning'
import { saveMediaPosition } from '../../api/learningEnrollments'
import { grantConsentCategory, hasConsent, onConsentChange } from '../../utils/consent'
import { PLAYBACK_RATES, audioPlayer, formatClock } from '../../utils/audioEmbed'
import MediaImage from '../ui/MediaImage'

// Learning expansion Phase 5: one audio item in a lesson.
//   upload   -> a protected MP3/M4A of this course, played by the browser's
//               own accessible <audio> controls (play/pause, seek, time,
//               volume) plus a speed menu. The source is a short-lived link
//               the server re-checks on every request; when it expires the
//               player asks for a new one and continues where it was.
//               Resume works for enrolled learners only (saved privately).
//   external -> Spotify / SoundCloud / Apple Podcasts player behind the same
//               consent gate as video, or an outbound "Listen" link.
// Nothing autoplays and listening never marks a lesson complete.

function ConsentGatedPlayer({ title, embedUrl }) {
  const player = audioPlayer(embedUrl)
  const [allowed, setAllowed] = useState(() => hasConsent('preferences'))
  const [clicked, setClicked] = useState(false)
  const frameRef = useRef(null)
  const noticeId = useId()
  useEffect(() => onConsentChange((snap) => setAllowed(snap.preferences)), [])
  useEffect(() => {
    if (clicked) frameRef.current?.focus()
  }, [clicked])
  if (!player) return null
  if (!allowed && !clicked) {
    return (
      <div role="group" aria-label={`Audio player: ${title}`} className="flex flex-col items-center justify-center gap-3 border border-taupe-200 bg-charcoal px-6 py-6 text-center text-ivory">
        <p id={noticeId} className="max-w-md text-sm">This audio is hosted by {player.label}. Playing it may set cookies.</p>
        <div className="flex flex-wrap items-center justify-center gap-2">
          <button type="button" onClick={() => setClicked(true)} aria-describedby={noticeId} className="inline-flex items-center gap-2 bg-ivory px-4 py-2 text-sm font-semibold text-charcoal">
            <Play size={16} aria-hidden="true" /> Load player
          </button>
          <button type="button" onClick={() => { setClicked(true); grantConsentCategory('preferences') }} className="bg-blush-100 px-4 py-2 text-sm font-semibold text-charcoal">
            Always allow players
          </button>
        </div>
      </div>
    )
  }
  return (
    <iframe
      ref={frameRef}
      title={`${title} (${player.label} player)`}
      src={embedUrl}
      height={player.height}
      loading="lazy"
      allow="encrypted-media"
      referrerPolicy="strict-origin-when-cross-origin"
      sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox"
      className="w-full border-0"
    />
  )
}

function ProtectedPlayer({ block, lessonId, enrollmentId, savedPosition }) {
  const audioRef = useRef(null)
  const [src, setSrc] = useState(null)
  const [state, setState] = useState({ status: 'idle', message: '' })
  const [rate, setRate] = useState(1)
  const resumeAt = useRef(savedPosition || 0)
  const lastSaved = useRef(0)
  const retried = useRef(false)
  const speedId = useId()

  async function load(at) {
    setState({ status: 'loading', message: '' })
    try {
      const url = await requestLearningAudioStream(lessonId, block.materialId)
      // Never overwrite a saved position that arrived while the link was being fetched.
      if (at > 0) resumeAt.current = at
      setSrc(url)
      setState({ status: 'ready', message: '' })
    } catch (err) {
      const code = err?.response?.status
      setState({ status: 'denied', message: code === 401
        ? 'Sign in and enroll in this course to listen.'
        : err?.response?.data?.error?.message || 'This audio isn’t available right now.' })
    }
  }

  useEffect(() => {
    if (lessonId && block.materialId) load(savedPosition || 0)
    // The link is requested once per lesson view; later renewals happen on error.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lessonId, block.materialId])

  // The saved position usually arrives just after the player mounts: apply
  // it unless the learner has already started listening.
  useEffect(() => {
    const el = audioRef.current
    if (!savedPosition || savedPosition <= 0) return
    if (!el || el.currentTime < 1) resumeAt.current = savedPosition
    if (el && el.readyState >= 1 && el.currentTime < 1 && savedPosition < (el.duration || Infinity) - 2) el.currentTime = savedPosition
  }, [savedPosition])

  function persist(force = false) {
    const el = audioRef.current
    if (!el || !enrollmentId || !block.id) return
    const now = Date.now()
    if (!force && now - lastSaved.current < 15000) return
    lastSaved.current = now
    saveMediaPosition(enrollmentId, lessonId, block.id, el.ended ? 0 : el.currentTime, el.duration).catch(() => {})
  }

  function onLoadedMetadata() {
    const el = audioRef.current
    if (el && resumeAt.current > 0 && resumeAt.current < (el.duration || Infinity) - 2) el.currentTime = resumeAt.current
    if (el) el.playbackRate = rate
  }

  function onError() {
    // An expired or revoked link: ask once for a new one and continue from
    // the same moment. A second failure means access really ended.
    const el = audioRef.current
    if (retried.current) {
      setState({ status: 'denied', message: 'This audio is no longer available to you. Refresh the page or check your access to the course.' })
      return
    }
    retried.current = true
    load(el ? el.currentTime : resumeAt.current)
  }

  async function download() {
    try {
      window.location.assign(await requestLearningMaterialDownload(lessonId, block.materialId))
    } catch (err) {
      setState({ status: state.status, message: err?.response?.data?.error?.message || 'This download isn’t available.' })
    }
  }

  return (
    <div className="space-y-3">
      {state.status === 'denied' ? (
        <p className="border border-taupe-200 bg-cream p-4 text-sm text-charcoal-600" role="status">{state.message}</p>
      ) : (
        <>
          <audio
            ref={audioRef}
            controls
            preload="metadata"
            src={src || undefined}
            onLoadedMetadata={onLoadedMetadata}
            onTimeUpdate={() => persist(false)}
            onPause={() => persist(true)}
            onEnded={() => persist(true)}
            onError={src ? onError : undefined}
            className="w-full"
            aria-label={`Audio: ${block.title || 'Lesson audio'}`}
          >
            Your browser can’t play this audio.
          </audio>
          <div className="flex flex-wrap items-center gap-3 text-sm text-charcoal-600">
            <label htmlFor={speedId} className="inline-flex items-center gap-2">
              Speed
              <select id={speedId} value={rate} onChange={(e) => { const r = Number(e.target.value); setRate(r); if (audioRef.current) audioRef.current.playbackRate = r }} className="border border-taupe-200 bg-white px-2 py-1 text-sm">
                {PLAYBACK_RATES.map((r) => <option key={r} value={r}>{r}×</option>)}
              </select>
            </label>
            {savedPosition > 0 && enrollmentId && <span>Resumes at {formatClock(savedPosition)}</span>}
            {block.allowDownload && (
              <button type="button" onClick={download} className="inline-flex items-center gap-1.5 font-semibold text-burgundy-600 hover:underline">
                <Download size={15} aria-hidden="true" /> Download audio
              </button>
            )}
          </div>
          {state.status === 'loading' && !src && <p className="text-xs text-charcoal-600" role="status">Preparing audio…</p>}
        </>
      )}
    </div>
  )
}

export default function AudioBlock({ block, lessonId, enrollmentId, mediaPositions, Html, linkClass }) {
  const upload = block.source === 'upload'
  if (upload ? !block.materialId : !block.url) return null
  if (upload && block.material === null) {
    return <p className="my-6 border border-taupe-200 bg-cream p-4 text-sm text-charcoal-600">This audio is no longer available.</p>
  }
  const title = block.title || 'Lesson audio'
  const host = !upload && block.url ? (() => { try { return new URL(block.url).hostname.replace(/^www\./, '') } catch { return null } })() : null
  return (
    <section className="my-8 space-y-3" aria-label={`Audio: ${title}`}>
      <div className="flex flex-wrap items-start gap-4">
        {block.media?.mediaPath ? (
          <MediaImage media={block.media} alt="" className="h-16 w-16 shrink-0 object-cover" />
        ) : (
          <span className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-cream text-burgundy-600"><Headphones size={20} aria-hidden="true" /></span>
        )}
        <div className="min-w-0 flex-1">
          <h3 className="font-serif text-xl font-semibold text-charcoal">{title}</h3>
          {block.durationMinutes ? <p className="text-sm text-charcoal-600">{block.durationMinutes} min</p> : null}
        </div>
      </div>
      {upload ? (
        <ProtectedPlayer block={block} lessonId={lessonId} enrollmentId={enrollmentId} savedPosition={mediaPositions?.[block.id] || 0} />
      ) : block.embedUrl ? (
        <>
          <ConsentGatedPlayer title={title} embedUrl={block.embedUrl} />
          <a href={block.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-sm font-semibold text-burgundy-600 hover:underline">
            Open on {audioPlayer(block.embedUrl)?.label} <ExternalLink size={14} aria-hidden="true" />
          </a>
        </>
      ) : (
        <a href={block.url} target="_blank" rel="noopener noreferrer" className="btn-secondary inline-flex items-center gap-2">
          <Headphones size={16} aria-hidden="true" /> Listen on {host} <ExternalLink size={14} aria-hidden="true" />
        </a>
      )}
      {block.transcript && (
        <details className="border border-taupe-200 bg-cream p-3 text-sm text-charcoal">
          <summary className="cursor-pointer text-xs font-semibold text-charcoal">Transcript</summary>
          <p className="mt-2 whitespace-pre-line">{block.transcript}</p>
        </details>
      )}
      {block.notes && Html && <Html as="div" html={block.notes} className={`text-[1.0625rem] leading-relaxed text-charcoal ${linkClass || ''}`} />}
    </section>
  )
}
