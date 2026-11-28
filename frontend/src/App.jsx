import { useState, useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  getAvailDates,
  getPreviewSpectrum,
  getPreviewMovie,
  getDaySummary,
  getCoverage,
  getVisitorCount,
  getAiSummary,
  getLimits,
  postQuery,
  postStage,
  getEphemeris,
  downloadUrl,
} from './api'
import geminiLogo from './assets/gemini.svg'

const MOVIE_FPS = 10 // frames per second for step (1 frame = 1/10 s)
const LWA_SOLAR_UTIL_URL = 'https://github.com/ovro-eovsa/lwa-solar-util'
const LWA_SOLAR_UTIL_NOTEBOOK_URL = 'https://github.com/ovro-eovsa/lwa-solar-util/tree/main/notebook'
const AWS_DATA_MIRROR_URL = 'https://registry.opendata.aws/ovrolwasolar/'
const SOLAR_RADIO_CLOUD_GUIDE_URL = 'https://pjzhang.cc/solarradiocloud/'
const DATA_POLICY_URL = 'https://ovsa.njit.edu/obsc/202609-PSP-perihelion-OVSA.html'
const POLICY_ACK_STORAGE_KEY = 'lwa-data-policy-ack-v1'
const POLICY_SEEN_STORAGE_KEY = 'lwa-data-policy-seen-v1'
const DATA_POLICY_ACKNOWLEDGEMENT =
  'Suggested acknowledgement for publications if data is used: The OVRO-LWA expansion project was supported by NSF under grant AST-1828784. EOVSA and OVRO-LWA solar operations are supported by NSF grant AGS-2436999 to NJIT.'
const SPEC_FITS_S3_BASE = 'https://ovro-lwa-solar.s3-us-west-2.amazonaws.com/spec_fits'

function specFitsS3Url(dateIso) {
  const yyyymmdd = dateIso.replace(/-/g, '')
  const yyyy = dateIso.slice(0, 4)
  return `${SPEC_FITS_S3_BASE}/${yyyy}/${yyyymmdd}.fits`
}

function formatDate(d) {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function parseDate(s) {
  const [y, m, d] = s.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export default function App() {
  const [availDates, setAvailDates] = useState([])
  const [selectedDate, setSelectedDate] = useState('')
  const [spectrumUrls, setSpectrumUrls] = useState([])
  const [movieUrl, setMovieUrl] = useState(null)
  const [loadingPreview, setLoadingPreview] = useState(false)
  const [queryStart, setQueryStart] = useState('')
  const [queryEnd, setQueryEnd] = useState('')
  const [queryCadence, setQueryCadence] = useState(120)
  const [queryDataType, setQueryDataType] = useState('lev1_mfs')
  const [queryResults, setQueryResults] = useState(null)
  const [queryLoading, setQueryLoading] = useState(false)
  const [stageLimits, setStageLimits] = useState({ max_files: 400, max_bytes: 3 * 1024 ** 3 })
  const [stageName, setStageName] = useState('')
  const [stageInstitute, setStageInstitute] = useState('')
  const [stageEmail, setStageEmail] = useState('')
  const [stageLoading, setStageLoading] = useState(false)
  const [stageDone, setStageDone] = useState(null)
  const [stageTurnstileToken, setStageTurnstileToken] = useState('')
  const [stageTurnstileError, setStageTurnstileError] = useState('')
  const [ephemeris, setEphemeris] = useState(null)
  const [ephemerisOpen, setEphemerisOpen] = useState(false)
  const turnstileContainerRef = useRef(null)
  const turnstileWidgetIdRef = useRef(null)
  const videoRef = useRef(null)
  const [movieTotalFrames, setMovieTotalFrames] = useState(0)
  const [movieCurrentFrame, setMovieCurrentFrame] = useState(0)
  const [moviePlaying, setMoviePlaying] = useState(false)
  const [movieSpeed, setMovieSpeed] = useState(1)
  const [movieSeeking, setMovieSeeking] = useState(false)
  const [seekPercent, setSeekPercent] = useState(0)
  const [daySummary, setDaySummary] = useState(null)
  const [visitorCount, setVisitorCount] = useState(null)
  const [coverageOpen, setCoverageOpen] = useState(false)
  const [coverageYear, setCoverageYear] = useState(null)
  const [coverageDataByYear, setCoverageDataByYear] = useState({})
  const [coverageLoading, setCoverageLoading] = useState(false)
  const [coverageError, setCoverageError] = useState('')
  const [aiSummaryOpen, setAiSummaryOpen] = useState(false)
  const [aiSummaryText, setAiSummaryText] = useState('')
  const [aiSummaryLoading, setAiSummaryLoading] = useState(false)
  const [aiSummaryError, setAiSummaryError] = useState('')
  // Show the policy once on the first visit in this browser; the seen flag is
  // written when the visitor dismisses or acknowledges it.
  const [dataPolicyOpen, setDataPolicyOpen] = useState(() => {
    try {
      return window.localStorage.getItem(POLICY_SEEN_STORAGE_KEY) !== '1'
    } catch {
      return false
    }
  })
  const [policyGate, setPolicyGate] = useState(null)

  // Initialize Cloudflare Turnstile widget
  useEffect(() => {
    let cancelled = false
    function initWidget() {
      if (cancelled) return
      if (window.turnstile && turnstileContainerRef.current) {
        const id = window.turnstile.render(turnstileContainerRef.current, {
          sitekey: import.meta.env.VITE_TURNSTILE_SITE_KEY,
          callback: (token) => {
            setStageTurnstileToken(token)
            setStageTurnstileError('')
          },
        })
        turnstileWidgetIdRef.current = id
      } else {
        setTimeout(initWidget, 500)
      }
    }
    initWidget()
    return () => {
      cancelled = true
      if (window.turnstile && turnstileWidgetIdRef.current) {
        window.turnstile.remove(turnstileWidgetIdRef.current)
        turnstileWidgetIdRef.current = null
      }
    }
  }, [])

  useEffect(() => {
    getAvailDates()
      .then(setAvailDates)
      .catch(() => setAvailDates([]))
  }, [])

  useEffect(() => {
    getVisitorCount()
      .then((data) => {
        if (typeof data.count === 'number') setVisitorCount(data.count)
      })
      .catch(() => setVisitorCount(null))
  }, [])

  useEffect(() => {
    getLimits()
      .then((data) => {
        if (typeof data.max_files === 'number' && typeof data.max_bytes === 'number') setStageLimits(data)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (!selectedDate) return
    setLoadingPreview(true)
    Promise.all([getPreviewSpectrum(selectedDate), getPreviewMovie(selectedDate)])
      .then(([spec, mov]) => {
        setSpectrumUrls(spec.urls || [])
        setMovieUrl(mov.url || null)
      })
      .catch(() => {
        setSpectrumUrls([])
        setMovieUrl(null)
      })
      .finally(() => setLoadingPreview(false))
  }, [selectedDate])

  useEffect(() => {
    const sorted = [...availDates].sort()
    if (sorted.length > 0) {
      setSelectedDate(sorted[sorted.length - 1])
    } else {
      const yesterday = new Date()
      yesterday.setDate(yesterday.getDate() - 1)
      setSelectedDate(formatDate(yesterday))
    }
  }, [availDates])

  // When preview date changes, set query range to that day in UTC (00:00:00 – 23:59:59)
  useEffect(() => {
    if (!selectedDate) return
    setQueryStart(`${selectedDate} 00:00:00`)
    setQueryEnd(`${selectedDate} 23:59:59`)
    // Load per-day product counts for badges
    getDaySummary(selectedDate)
      .then(setDaySummary)
      .catch(() => setDaySummary(null))
  }, [selectedDate])

  // Load AI summary for the currently selected day on page load/date change.
  useEffect(() => {
    if (!selectedDate) return
    setAiSummaryLoading(true)
    setAiSummaryError('')
    getAiSummary(selectedDate)
      .then((res) => setAiSummaryText(res.summary || 'template text'))
      .catch((err) => {
        setAiSummaryText('')
        setAiSummaryError(err.message || 'Failed to load AI summary')
      })
      .finally(() => setAiSummaryLoading(false))
  }, [selectedDate])

  function changeDay(offset) {
    if (!selectedDate) return
    const d = parseDate(selectedDate)
    d.setDate(d.getDate() + offset)
    setSelectedDate(formatDate(d))
  }

  // Parse "YYYY-MM-DD HH:MM:SS" as UTC for validation
  function parseUtcTime(s) {
    if (!s || typeof s !== 'string') return null
    const normalized = s.trim().replace('T', ' ').slice(0, 19)
    if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(normalized)) {
      return new Date(normalized + 'Z').getTime()
    }
    return NaN
  }
  const queryStartMs = parseUtcTime(queryStart)
  const queryEndMs = parseUtcTime(queryEnd)
  const durationNegative = queryStartMs != null && queryEndMs != null && queryStartMs >= queryEndMs
  const SEVEN_DAYS_MS = 7 * 24 * 60 * 60 * 1000
  const durationTooLong = queryStartMs != null && queryEndMs != null && (queryEndMs - queryStartMs) > SEVEN_DAYS_MS
  const queryDisabled = queryLoading || durationNegative || durationTooLong || !queryStart?.trim() || !queryEnd?.trim() || Number.isNaN(queryStartMs) || Number.isNaN(queryEndMs)
  const queryDisabledTooltip = durationNegative ? 'duration < 0' : durationTooLong ? 'time too long' : ''

  function hasPolicyAck() {
    try {
      return window.localStorage.getItem(POLICY_ACK_STORAGE_KEY) === '1'
    } catch {
      return false
    }
  }

  function rememberPolicyAck() {
    try {
      window.localStorage.setItem(POLICY_ACK_STORAGE_KEY, '1')
    } catch {
      // private mode or storage disabled: the gate still works, it just asks again
    }
  }

  function rememberPolicySeen() {
    try {
      window.localStorage.setItem(POLICY_SEEN_STORAGE_KEY, '1')
    } catch {
      // ignore: without storage the notice simply reappears next visit
    }
  }

  // Run an action only after the visitor has acknowledged the data policy once.
  function requirePolicyAck(action, actionLabel) {
    if (hasPolicyAck()) {
      action()
      return
    }
    setPolicyGate({ action, actionLabel })
  }

  function closePolicyDialog() {
    rememberPolicySeen()
    setDataPolicyOpen(false)
    setPolicyGate(null)
  }

  // First-visit notice: acknowledging also satisfies the download/staging gate.
  function acknowledgePolicyNotice() {
    rememberPolicyAck()
    rememberPolicySeen()
    setDataPolicyOpen(false)
  }

  function confirmPolicyAndContinue() {
    rememberPolicyAck()
    const pending = policyGate
    setPolicyGate(null)
    if (pending && typeof pending.action === 'function') pending.action()
  }

  // Open a URL in a new tab. A synthetic anchor click is used instead of
  // window.open because popup blockers reject window.open from a deferred
  // handler, while a plain anchor navigation is honoured.
  function openDownloadLink(url) {
    const link = document.createElement('a')
    link.href = url
    link.target = '_blank'
    link.rel = 'noreferrer'
    document.body.appendChild(link)
    link.click()
    link.remove()
  }

  function handleGatedDownload(event, url, actionLabel) {
    if (hasPolicyAck()) {
      // let the anchor's own navigation happen
      return
    }
    event.preventDefault()
    setPolicyGate({ action: () => openDownloadLink(url), actionLabel })
  }

  function handleQuery(e) {
    e.preventDefault()
    if (!queryStart || !queryEnd || queryDisabled) return
    setQueryLoading(true)
    setStageDone(null)
    postQuery({
      start_time: queryStart.trim().replace('T', ' ').slice(0, 19),
      end_time: queryEnd.trim().replace('T', ' ').slice(0, 19),
      data_type: queryDataType,
      cadence: queryCadence || null,
    })
      .then((res) => {
        const limit = res.max_files ?? 400
        if (res.truncated) {
          window.alert(
            `Time range too large: more than ${limit} files match. Narrow the range or increase the cadence.`
          )
        } else if (res.file_count > limit) {
          window.alert('Too many files in one request')
        }
        setQueryResults(res)
      })
      .catch((err) => setQueryResults({ error: err.message, file_count: 0, total_size_bytes: 0, stage_available: false }))
      .finally(() => setQueryLoading(false))
  }

  function formatBytes(n) {
    if (n >= 1e9) return (n / 1e9).toFixed(2) + ' GB'
    if (n >= 1e6) return (n / 1e6).toFixed(2) + ' MB'
    if (n >= 1e3) return (n / 1e3).toFixed(2) + ' KB'
    return n + ' B'
  }

  function handleStage(e) {
    e.preventDefault()
    if (!stageName.trim() || !stageInstitute.trim() || !stageEmail.trim() || !queryResults?.stage_available) return
    if (!stageTurnstileToken) {
      setStageTurnstileError('Please complete the verification.')
      return
    }
    setStageLoading(true)
    setStageTurnstileError('')
    postStage({
      start_time: queryResults.start_time,
      end_time: queryResults.end_time,
      data_type: queryDataType,
      cadence: queryCadence || null,
      name: stageName.trim(),
      institute: stageInstitute.trim(),
      email: stageEmail.trim(),
      turnstile_token: stageTurnstileToken,
    })
      .then(setStageDone)
      .catch((err) => { setStageDone({ error: err.message }) })
      .finally(() => setStageLoading(false))
  }

  function loadEphemeris() {
    if (ephemeris) return
    getEphemeris().then(setEphemeris).catch(() => setEphemeris({ error: 'Failed to load' }))
  }

  const dailySpec = spectrumUrls.length > 0 ? spectrumUrls[0] : null
  const hourlySpecs = spectrumUrls.slice(1)
  const sortedAvail = [...availDates].sort()

  function movieStepFrames(delta) {
    const v = videoRef.current
    if (!v || !isFinite(v.duration)) return
    const frameTime = 1 / MOVIE_FPS
    let t = v.currentTime + delta * frameTime
    t = Math.max(0, Math.min(v.duration, t))
    v.currentTime = t
    setMovieCurrentFrame(Math.round(t * MOVIE_FPS))
  }

  function moviePlayPause() {
    const v = videoRef.current
    if (!v) return
    if (v.paused) {
      v.playbackRate = movieSpeed
      v.play()
      setMoviePlaying(true)
    } else {
      v.pause()
      setMoviePlaying(false)
    }
  }

  function movieSetSpeed(val) {
    const s = Math.max(0.25, Math.min(4, Number(val) || 1))
    setMovieSpeed(s)
    const v = videoRef.current
    if (v && !v.paused) v.playbackRate = s
  }
  const minDate = sortedAvail.length > 0 ? sortedAvail[0] : undefined
  const maxDate = sortedAvail.length > 0 ? sortedAvail[sortedAvail.length - 1] : undefined

  function openCoverage() {
    if (!selectedDate) return
    const year = Number(selectedDate.slice(0, 4)) || new Date().getUTCFullYear()
    setCoverageYear(year)
    setCoverageOpen(true)
    if (!coverageDataByYear[year]) {
      setCoverageLoading(true)
      setCoverageError('')
      getCoverage(year)
        .then((res) => {
          const map = {}
          if (Array.isArray(res.days)) {
            res.days.forEach((d) => {
              if (d && typeof d.date === 'string') {
                map[d.date] = d
              }
            })
          }
          setCoverageDataByYear((prev) => ({ ...prev, [year]: map }))
        })
        .catch((err) => setCoverageError(err.message || 'Failed to load coverage'))
        .finally(() => setCoverageLoading(false))
    }
  }

  function changeCoverageYear(delta) {
    const year = (coverageYear || new Date().getUTCFullYear()) + delta
    setCoverageYear(year)
    if (!coverageDataByYear[year]) {
      setCoverageLoading(true)
      setCoverageError('')
      getCoverage(year)
        .then((res) => {
          const map = {}
          if (Array.isArray(res.days)) {
            res.days.forEach((d) => {
              if (d && typeof d.date === 'string') {
                map[d.date] = d
              }
            })
          }
          setCoverageDataByYear((prev) => ({ ...prev, [year]: map }))
        })
        .catch((err) => setCoverageError(err.message || 'Failed to load coverage'))
        .finally(() => setCoverageLoading(false))
    }
  }

  function coverageLevelForDate(year, monthIndex, day) {
    const y = String(year).padStart(4, '0')
    const m = String(monthIndex + 1).padStart(2, '0')
    const d = String(day).padStart(2, '0')
    const dateStr = `${y}-${m}-${d}`
    const yearMap = coverageDataByYear[year]
    const rec = yearMap ? yearMap[dateStr] : null
    const todayStr = new Date().toISOString().slice(0, 10) // UTC YYYY-MM-DD
    const isFuture = dateStr > todayStr
    if (!rec) return isFuture ? 'future' : 'none'
    const specCount = (rec.n_spec_daily || 0) + (rec.n_spec_daily_fits || 0)
    const imgCount = (rec.n_img_lev1_mfs || 0) + (rec.n_img_lev1_fch || 0)
    if (specCount <= 0 && imgCount <= 0) return isFuture ? 'future' : 'none'
    if (specCount > 0 && imgCount <= 0) return 'spec_only'
    if (imgCount > 0 && imgCount < 300) return 'few_images'
    if (imgCount >= 300) return 'many_images'
    return 'none'
  }

  return (
    <div className="min-h-screen p-4 md:p-6 max-w-7xl mx-auto">
      <header className="mb-4 flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
        <h1 className="text-2xl md:text-3xl font-bold text-white">
          OVRO LWA Solar Data Portal
        </h1>
        <div className="flex flex-col items-start gap-2 sm:items-end">
          <button
            type="button"
            onClick={() => setDataPolicyOpen(true)}
            title="Data policy and suggested acknowledgement for publications"
            className="inline-flex items-center gap-1.5 rounded-md bg-amber-400 px-3 py-1.5 text-xs font-bold text-gray-900 shadow-sm transition hover:bg-amber-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-200"
          >
            <span aria-hidden="true">📋</span>
            Data policy
          </button>
          <div className="text-xs text-slate-400 sm:text-right">
            <span
              role="img"
              aria-label="wave"
              className="mr-1"
            >
              👋
            </span>
            {visitorCount !== null
              ? `Welcome as ${visitorCount.toLocaleString()} visitor`
              : 'Welcome'}
            {' · '}
            <a
              href="visitors.html"
              className="text-amber-300 underline decoration-dotted underline-offset-2 hover:text-amber-200"
            >
              visitor statistics
            </a>
            {' · '}
            <a
              href="timeline.html"
              className="text-amber-300 underline decoration-dotted underline-offset-2 hover:text-amber-200"
            >
              data timeline
            </a>
          </div>
        </div>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8">
        {/* Left block: date selection + spectrum preview */}
        <div className="flex flex-col gap-4">
          <div className="rounded border border-gray-600 bg-gray-800/50 p-3">
            <div className="mb-1 flex items-center justify-between gap-2">
              <label className="block text-sm text-gray-300">Date (UTC)</label>
              <button
                type="button"
                className="rounded bg-blue-700 px-3 py-1 text-xs font-medium text-white hover:bg-blue-600"
                onClick={openCoverage}
              >
                Data coverage
              </button>
            </div>
            <div className="flex flex-wrap items-end gap-2">
              <div className="relative inline-flex items-center">
                <input
                  type="date"
                  className="date-input-emoji bg-gray-800 text-white rounded px-3 py-2 border border-gray-600 pr-8"
                  value={selectedDate}
                  min={minDate}
                  max={maxDate}
                  onChange={(e) => setSelectedDate(e.target.value)}
                />
                <span className="pointer-events-none absolute right-2 text-lg" aria-hidden>📅</span>
              </div>
              <button
                type="button"
                className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded"
                onClick={() => changeDay(-1)}
              >
                -1 Day
              </button>
              <button
                type="button"
                className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded"
                onClick={() => changeDay(1)}
              >
                +1 Day
              </button>
            </div>
            {minDate && maxDate && (
              <p className="text-xs text-gray-500 mt-1">Data available from {minDate} to {maxDate}</p>
            )}
          </div>

          <div>
            <h2 className="text-xl font-semibold text-white mb-2">Preview</h2>
            {loadingPreview && <p className="text-gray-400">Loading…</p>}
            {!loadingPreview && !dailySpec && !movieUrl && spectrumUrls.length === 0 && selectedDate && (
              <p className="text-gray-400">No previews available for this day.</p>
            )}
            <div className="mb-2 flex flex-wrap items-center gap-3">
              <h3 className="text-lg text-gray-200">Daily spectrogram</h3>
              {dailySpec && selectedDate && (
                <a
                  href={specFitsS3Url(selectedDate)}
                  onClick={(e) => handleGatedDownload(e, specFitsS3Url(selectedDate), 'download the daily spectrum FITS file')}
                  className="inline-block rounded bg-blue-600 px-3 py-1 text-sm text-white hover:bg-blue-700"
                  target="_blank"
                  rel="noreferrer"
                >
                  download .fits
                </a>
              )}
            </div>
            {dailySpec && (
              <div>
                <img
                  src={dailySpec}
                  alt="Daily spectrum"
                  className="max-w-full rounded border border-gray-600"
                />
              </div>
            )}
            {daySummary && (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-gray-300">
                <span className="text-gray-400">Data available:</span>
                {daySummary.n_spec_daily_fits > 0 && (
                  <span className="inline-flex items-center rounded-full bg-gray-700 px-2 py-0.5 text-gray-100">
                    <span className="mr-1 inline-block h-2 w-2 rounded-full bg-green-400" />
                    {daySummary.n_spec_daily_fits} spec fits
                  </span>
                )}
                {daySummary.n_img_lev1_mfs > 0 && (
                  <span className="inline-flex items-center rounded-full bg-gray-700 px-2 py-0.5 text-gray-100">
                    <span className="mr-1 inline-block h-2 w-2 rounded-full bg-green-400" />
                    {daySummary.n_img_lev1_mfs} lev1 mfs hdf
                  </span>
                )}
                {daySummary.n_img_lev1_fch > 0 && (
                  <span className="inline-flex items-center rounded-full bg-gray-700 px-2 py-0.5 text-gray-100">
                    <span className="mr-1 inline-block h-2 w-2 rounded-full bg-green-400" />
                    {daySummary.n_img_lev1_fch} lev1 fch hdf
                  </span>
                )}
              </div>
            )}
            <div className="mt-3">
              <button
                type="button"
                className="inline-flex items-start gap-2 rounded-lg border border-sky-500 bg-sky-500/10 px-4 py-2 text-left hover:bg-sky-500/20"
                onClick={() => setAiSummaryOpen(true)}
              >
                <img src={geminiLogo} alt="Gemini" className="mt-0.5 h-4 w-4 shrink-0" />
                <span className="leading-tight">
                  <span className="block text-lg font-semibold text-sky-300">AI summary</span>
                  <span className="block text-xs text-gray-400">Powered by gemini-3.5-flash</span>
                </span>
              </button>
            </div>
            {!dailySpec && selectedDate && !loadingPreview && <p className="text-gray-500">No daily spectrum.</p>}
          </div>
        </div>

        {/* Right block: daily movie */}
        <div>
            <h3 className="text-lg text-gray-200 mb-2">Daily movie</h3>
            {movieUrl && (
              <>
                <video
                  ref={videoRef}
                  key={selectedDate}
                  src={movieUrl}
                  className="w-full rounded border border-gray-600 bg-black"
                  onLoadedMetadata={(e) => {
                    const v = e.target
                    const dur = v.duration
                    if (isFinite(dur) && dur > 0) {
                      setMovieTotalFrames(Math.round(dur * MOVIE_FPS))
                      const midTime = dur / 2
                      v.currentTime = midTime
                      setMovieCurrentFrame(Math.round(midTime * MOVIE_FPS))
                      setSeekPercent(50)
                    } else {
                      setMovieTotalFrames(0)
                      setMovieCurrentFrame(0)
                      setSeekPercent(0)
                    }
                    setMoviePlaying(false)
                  }}
                  onTimeUpdate={(e) => {
                    const v = e.target
                    if (isFinite(v.duration)) {
                      setMovieCurrentFrame(Math.round(v.currentTime * MOVIE_FPS))
                      if (!movieSeeking) setSeekPercent((v.currentTime / v.duration) * 100)
                    }
                  }}
                  onPlay={() => setMoviePlaying(true)}
                  onPause={() => setMoviePlaying(false)}
                  onEnded={() => setMoviePlaying(false)}
                />
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={0.1}
                  value={seekPercent}
                  className="mt-1.5 h-2 w-full cursor-pointer appearance-none rounded-lg bg-gray-700 accent-gray-500"
                  onMouseDown={() => setMovieSeeking(true)}
                  onMouseUp={() => setMovieSeeking(false)}
                  onTouchStart={() => setMovieSeeking(true)}
                  onTouchEnd={() => setMovieSeeking(false)}
                  onChange={(e) => {
                    const p = Number(e.target.value)
                    setSeekPercent(p)
                    const v = videoRef.current
                    if (v && isFinite(v.duration)) {
                      v.currentTime = (p / 100) * v.duration
                      setMovieCurrentFrame(Math.round(v.currentTime * MOVIE_FPS))
                    }
                  }}
                />
                <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 rounded border border-gray-600 bg-gray-800/80 px-2 py-1.5 text-sm text-gray-200">
                  <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    className="rounded bg-gray-600 px-2 py-0.5 hover:bg-gray-500"
                    onClick={moviePlayPause}
                  >
                    {moviePlaying ? 'Stop' : 'Play'}
                  </button>
                  <label className="flex items-center gap-1">
                    speed
                    <input
                      type="number"
                      min="0.25"
                      max="4"
                      step="0.25"
                      className="w-14 rounded border border-gray-600 bg-gray-900 px-1 py-0.5 text-right"
                      value={movieSpeed}
                      onChange={(e) => movieSetSpeed(e.target.value)}
                    />
                    x1
                  </label>
                  <button
                    type="button"
                    className="rounded bg-gray-600 px-2 py-0.5 hover:bg-gray-500"
                    onClick={() => movieStepFrames(-10)}
                    title="Previous 10 frames"
                  >
                    &lt;&lt;
                  </button>
                  <button
                    type="button"
                    className="rounded bg-gray-600 px-2 py-0.5 hover:bg-gray-500"
                    onClick={() => movieStepFrames(-1)}
                    title="Previous frame"
                  >
                    &lt;
                  </button>
                  <button
                    type="button"
                    className="rounded bg-gray-600 px-2 py-0.5 hover:bg-gray-500"
                    onClick={() => movieStepFrames(1)}
                    title="Next frame"
                  >
                    &gt;
                  </button>
                  <button
                    type="button"
                    className="rounded bg-gray-600 px-2 py-0.5 hover:bg-gray-500"
                    onClick={() => movieStepFrames(10)}
                    title="Next 10 frames"
                  >
                    &gt;&gt;
                  </button>
                  </div>
                  <div className="flex items-center gap-3">
                    <span>Total <span className="font-mono">[{movieTotalFrames}]</span></span>
                    <span>Current <span className="font-mono">[{movieCurrentFrame}]</span></span>
                  </div>
                </div>
              </>
            )}
            {!movieUrl && selectedDate && !loadingPreview && <p className="text-gray-500">No movie for this date.</p>}
        </div>
      </div>

      {coverageOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3">
          <div className="max-h-[90vh] w-full max-w-5xl overflow-auto rounded-lg border border-gray-700 bg-gray-900 p-4 shadow-xl">
            <div className="mb-3 flex items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-white">Data coverage</h2>
                <p className="text-xs text-gray-400">
                  Calendar colors: red × = no data, gray = future, orange = spectrum only, yellow = &lt; 300 images, green = ≥ 300 images.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  className="rounded bg-gray-800 px-2 py-1 text-sm text-gray-200 hover:bg-gray-700"
                  onClick={() => changeCoverageYear(-1)}
                >
                  {coverageYear ? coverageYear - 1 : '«'}
                </button>
                <span className="text-sm font-medium text-white">
                  {coverageYear ?? new Date().getUTCFullYear()}
                </span>
                <button
                  type="button"
                  className="rounded bg-gray-800 px-2 py-1 text-sm text-gray-200 hover:bg-gray-700"
                  onClick={() => changeCoverageYear(1)}
                >
                  {coverageYear ? coverageYear + 1 : '»'}
                </button>
                <button
                  type="button"
                  className="rounded bg-gray-700 px-2 py-1 text-xs text-gray-200 hover:bg-gray-600"
                  onClick={() => setCoverageOpen(false)}
                >
                  Close
                </button>
              </div>
            </div>
            {coverageError && (
              <p className="mb-2 text-sm text-red-400">{coverageError}</p>
            )}
            {coverageLoading && (
              <p className="mb-2 text-sm text-gray-300">Loading…</p>
            )}
            {!coverageLoading && (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
                {Array.from({ length: 12 }).map((_, monthIdx) => {
                  const year = coverageYear ?? new Date().getUTCFullYear()
                  const first = new Date(Date.UTC(year, monthIdx, 1))
                  const daysInMonth = new Date(Date.UTC(year, monthIdx + 1, 0)).getUTCDate()
                  const startDow = first.getUTCDay() // 0=Sun
                  const blanks = Array.from({ length: startDow })
                  const days = Array.from({ length: daysInMonth }, (_, i) => i + 1)
                  const monthName = first.toLocaleString('en-US', { month: 'long', timeZone: 'UTC' })
                  return (
                    <div key={monthIdx} className="rounded border border-gray-700 bg-gray-950/60 p-2">
                      <div className="mb-1 text-center text-xs font-semibold text-gray-200">
                        {monthName}
                      </div>
                      <div className="mb-1 grid grid-cols-7 text-center text-[10px] text-gray-400">
                        <span>Su</span><span>Mo</span><span>Tu</span><span>We</span><span>Th</span><span>Fr</span><span>Sa</span>
                      </div>
                      <div className="grid grid-cols-7 gap-0.5 text-center text-[10px]">
                        {blanks.map((_, i) => (
                          <div key={`b-${i}`} />
                        ))}
                        {days.map((day) => {
                          const level = coverageLevelForDate(year, monthIdx, day)
                          let cls = 'coverage-none'
                          if (level === 'future') cls = 'bg-gray-800 text-gray-300'
                          else if (level === 'spec_only') cls = 'bg-orange-500 text-gray-900'
                          else if (level === 'few_images') cls = 'bg-yellow-400 text-gray-900'
                          else if (level === 'many_images') cls = 'bg-green-500 text-gray-900'
                          const y = String(year).padStart(4, '0')
                          const m = String(monthIdx + 1).padStart(2, '0')
                          const d = String(day).padStart(2, '0')
                          const dateStr = `${y}-${m}-${d}`
                          return (
                            <button
                              key={day}
                              type="button"
                              className={`flex h-6 w-6 items-center justify-center rounded ${cls}`}
                              onClick={() => {
                                setSelectedDate(dateStr)
                                setCoverageOpen(false)
                              }}
                            >
                              {day}
                            </button>
                          )
                        })}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>
      )}

      {aiSummaryOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3">
          <div className="w-full max-w-2xl rounded-lg border border-gray-700 bg-gray-900 p-4 shadow-xl">
            <div className="mb-2 flex items-center justify-between gap-3">
              <h2 className="text-lg font-semibold text-white">
                AI Summary ({selectedDate || 'N/A'})
              </h2>
              <button
                type="button"
                className="rounded bg-gray-700 px-2 py-1 text-xs text-gray-200 hover:bg-gray-600"
                onClick={() => setAiSummaryOpen(false)}
              >
                Close
              </button>
            </div>
            {aiSummaryLoading && (
              <p className="text-sm text-gray-300">Loading AI summary…</p>
            )}
            {!aiSummaryLoading && aiSummaryError && (
              <p className="text-sm text-red-400">{aiSummaryError}</p>
            )}
            {!aiSummaryLoading && !aiSummaryError && (
              <div className="max-h-[60vh] overflow-auto rounded border border-gray-700 bg-gray-950/70 p-3 text-sm text-gray-200 [&_a]:text-sky-400 [&_a]:underline [&_code]:rounded [&_code]:bg-gray-800 [&_code]:px-1 [&_h2]:mt-4 [&_h2]:mb-2 [&_h2]:border-b [&_h2]:border-gray-700 [&_h2]:pb-1 [&_h2]:text-base [&_h2]:font-semibold [&_h2]:text-sky-200 [&_h2:first-child]:mt-0 [&_li]:ml-4 [&_li]:list-disc [&_p]:mb-2 [&_strong]:text-gray-100 [&_table]:my-2 [&_table]:w-full [&_table]:border-collapse [&_table]:text-left [&_td]:border [&_td]:border-gray-600 [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-gray-600 [&_th]:bg-gray-800 [&_th]:px-2 [&_th]:py-1 [&_th]:text-gray-200 [&_tr:nth-child(even)]:bg-gray-900/50">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {aiSummaryText || 'template text'}
                </ReactMarkdown>
              </div>
            )}
          </div>
        </div>
      )}

      {(dataPolicyOpen || policyGate) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3">
          <div className="w-full max-w-2xl rounded-lg border border-amber-400/60 bg-gray-900 p-4 shadow-xl">
            <div className="mb-3 flex items-start justify-between gap-3">
              <h2 className="text-lg font-semibold text-white">
                {policyGate ? 'Data policy — before you continue' : 'Data policy and acknowledgement'}
              </h2>
              <button
                type="button"
                className="rounded bg-gray-700 px-2 py-1 text-xs text-gray-200 hover:bg-gray-600"
                onClick={closePolicyDialog}
              >
                {policyGate ? 'Cancel' : 'Close'}
              </button>
            </div>
            <p className="mb-3 text-sm text-gray-200">{DATA_POLICY_ACKNOWLEDGEMENT}</p>
            <p className="mb-3 text-sm text-gray-200">
              Please also follow the full data policy before redistributing or publishing these data.
            </p>
            <a
              href={DATA_POLICY_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded bg-amber-500/20 px-3 py-1.5 text-sm font-semibold text-amber-200 hover:bg-amber-500/30"
            >
              Full OVSA data policy ↗
            </a>
            {policyGate && (
              <div className="mt-4 border-t border-gray-700 pt-3">
                <p className="mb-3 text-sm text-amber-200">
                  You are about to {policyGate.actionLabel}. If you continue, these data are provided
                  on the understanding that you will include the acknowledgement above in any
                  publication and follow the data policy.
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    className="rounded bg-amber-400 px-3 py-1.5 text-sm font-bold text-gray-900 hover:bg-amber-300"
                    onClick={confirmPolicyAndContinue}
                  >
                    I understand — continue
                  </button>
                  <button
                    type="button"
                    className="rounded bg-gray-700 px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-600"
                    onClick={closePolicyDialog}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
            {!policyGate && (
              <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-gray-700 pt-3">
                <button
                  type="button"
                  className="rounded bg-amber-400 px-3 py-1.5 text-sm font-bold text-gray-900 hover:bg-amber-300"
                  onClick={acknowledgePolicyNotice}
                >
                  I understand
                </button>
                <button
                  type="button"
                  className="rounded bg-gray-700 px-3 py-1.5 text-sm text-gray-200 hover:bg-gray-600"
                  onClick={closePolicyDialog}
                >
                  Close
                </button>
              </div>
            )}
            <p className="mt-3 text-xs text-gray-400">
              Questions:{' '}
              <a href="mailto:peijinzhang8@gmail.com" className="text-blue-400 hover:underline">
                Peijin Zhang
              </a>{' '}
              (peijinzhang8@gmail.com)
            </p>
          </div>
        </div>
      )}

      {hourlySpecs.length > 0 && (
        <section className="mb-8">
          <h3 className="text-lg text-gray-200 mb-2">Hourly spectrograms</h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
            {hourlySpecs.map((url, i) => (
              <a
                key={i}
                href={url}
                onClick={(e) => handleGatedDownload(e, url, 'open an hourly spectrogram image')}
                target="_blank"
                rel="noreferrer"
                className="block"
              >
                <img
                  src={url}
                  alt={`Hourly ${i + 1}`}
                  className="w-full rounded border border-gray-600 hover:border-blue-500"
                />
              </a>
            ))}
          </div>
        </section>
      )}

      <section className="mb-8 max-w-2xl">
        <div className="rounded border border-gray-600 bg-gray-800/50 p-4">
          <h2 className="text-xl font-semibold text-white mb-2">Data query</h2>
          <p className="text-sm text-gray-400 mb-1">All times in UTC, 24-hour format.</p>
          <p className="text-sm text-gray-400 mb-3">
            Downloads are staged per request: up to {stageLimits.max_files} files and{' '}
            {formatBytes(stageLimits.max_bytes)}. Larger selections cannot be staged here — for a larger dataset,
            please submit an{' '}
            <a
              href="https://forms.gle/xPo7G3fwGwQhEmdLA"
              className="text-blue-400 hover:underline"
              target="_blank"
              rel="noreferrer"
            >
              OVSA data request
            </a>
            .
          </p>
          <form onSubmit={handleQuery} className="flex flex-col gap-4 mb-3">
            <div>
              <label className="block text-sm text-gray-300 mb-1">Start time (UTC, 24h)</label>
              <input
                type="text"
                className="bg-gray-800 text-white rounded px-3 py-2 border border-gray-600 w-full max-w-xs font-mono"
                placeholder="YYYY-MM-DD HH:MM:SS"
                value={queryStart}
                onChange={(e) => setQueryStart(e.target.value)}
              />
            </div>
            <div>
              <label className="block text-sm text-gray-300 mb-1">End time (UTC, 24h)</label>
              <input
                type="text"
                className="bg-gray-800 text-white rounded px-3 py-2 border border-gray-600 w-full max-w-xs font-mono"
                placeholder="YYYY-MM-DD HH:MM:SS"
                value={queryEnd}
                onChange={(e) => setQueryEnd(e.target.value)}
              />
            </div>
            <div>
              <label className="block text-sm text-gray-300 mb-1">Cadence (s)</label>
              <input
                type="number"
                min="1"
                className="bg-gray-800 text-white rounded px-3 py-2 border border-gray-600 w-20"
                value={queryCadence}
                onChange={(e) => setQueryCadence(Number(e.target.value) || 120)}
              />
            </div>
            <div>
              <label className="block text-sm text-gray-300 mb-1">Data type</label>
              <select
                className="bg-gray-800 text-white rounded px-3 py-2 border border-gray-600"
                value={queryDataType}
                onChange={(e) => setQueryDataType(e.target.value)}
              >
                <option value="lev1_mfs">lev1 mfs</option>
                <option value="lev1_fch">lev1 fch</option>
              </select>
            </div>
            <button
              type="submit"
              className="inline-flex items-center self-start bg-green-600 hover:bg-green-700 text-white text-sm px-4 py-2 rounded disabled:opacity-50"
              disabled={queryDisabled}
              title={queryDisabledTooltip}
            >
              {queryLoading ? 'Querying…' : 'Query'}
            </button>
          </form>
          {queryResults && (
            <>
              {queryResults.error && <p className="text-red-400 mb-2">{queryResults.error}</p>}
              {!queryResults.error && (
                <p className="text-gray-300 mb-1">
                  {queryResults.file_count ?? 0} file(s), total {formatBytes(queryResults.total_size_bytes ?? 0)}
                </p>
              )}
              {!queryResults.error && (() => {
                const maxFiles = queryResults.max_files ?? stageLimits.max_files
                const maxBytes = queryResults.max_bytes ?? stageLimits.max_bytes
                const reasons = []
                if ((queryResults.total_size_bytes ?? 0) >= maxBytes) {
                  reasons.push(`total size ${formatBytes(queryResults.total_size_bytes)} vs the ${formatBytes(maxBytes)} limit`)
                }
                if ((queryResults.file_count ?? 0) > maxFiles) {
                  reasons.push(`${queryResults.file_count} files vs the ${maxFiles}-file limit`)
                }
                if (queryResults.truncated || reasons.length === 0) return null
                return (
                  <p className="text-amber-300 mb-1">
                    The requested total size exceeds the limit of {formatBytes(maxBytes)} ({maxFiles} files) per
                    request — {reasons.join('; ')}. Please modify your request and resubmit the query. If a larger
                    dataset is required, please submit a data request via{' '}
                    <a
                      href="https://forms.gle/xPo7G3fwGwQhEmdLA"
                      className="text-blue-400 hover:underline"
                      target="_blank"
                      rel="noreferrer"
                    >
                      this form
                    </a>
                    .
                  </p>
                )
              })()}
              {!queryResults.error && queryResults.truncated && (
                <p className="text-amber-300 mb-1">
                  Time range too large: only the start of the range was counted (limit{' '}
                  {queryResults.max_files ?? 400} files per staged request). Narrow the time
                  range or increase the cadence to download.
                </p>
              )}
            </>
          )}
        </div>

        {dailySpec && selectedDate && (
          <a
            href={specFitsS3Url(selectedDate)}
            onClick={(e) => handleGatedDownload(e, specFitsS3Url(selectedDate), 'download the daily spectrum FITS file')}
            className="mt-4 inline-block rounded bg-blue-600 px-3 py-1.5 text-sm text-white hover:bg-blue-700"
            target="_blank"
            rel="noreferrer"
          >
            download daily spectrum (.fits)
          </a>
        )}

        {queryResults?.stage_available && (
          <div className="mt-4 rounded border border-gray-600 bg-gray-800/50 p-4">
            <h3 className="text-lg text-gray-200 mb-3">Stage</h3>
            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-1 text-sm text-gray-300 mb-3">
              <dt>Start time (UTC):</dt>
              <dd className="font-mono">{queryResults.start_time}</dd>
              <dt>End time (UTC):</dt>
              <dd className="font-mono">{queryResults.end_time}</dd>
              <dt>Number of files:</dt>
              <dd>{queryResults.file_count}</dd>
              <dt>Total size:</dt>
              <dd>{formatBytes(queryResults.total_size_bytes)}</dd>
            </dl>
            <p className="text-sm text-gray-400 mb-3">
              The data is available for staging. After staging is ready, we will email you the download link from ovsa.operations.noreply@gmail.com — please check your spam.
            </p>
            {!stageDone ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  requirePolicyAck(() => handleStage(e), 'request a staged data download')
                }}
                className="flex flex-col gap-3"
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-w-lg">
                  <div>
                    <label htmlFor="stage-name" className="block text-sm text-gray-300 mb-1">Name</label>
                    <input
                      id="stage-name"
                      type="text"
                      placeholder="Your name"
                      className="bg-gray-800 text-white rounded px-3 py-2 border border-gray-600 w-full"
                      value={stageName}
                      onChange={(e) => setStageName(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label htmlFor="stage-institute" className="block text-sm text-gray-300 mb-1">Institute</label>
                    <input
                      id="stage-institute"
                      type="text"
                      placeholder="Your institute"
                      className="bg-gray-800 text-white rounded px-3 py-2 border border-gray-600 w-full"
                      value={stageInstitute}
                      onChange={(e) => setStageInstitute(e.target.value)}
                      required
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label htmlFor="stage-email" className="block text-sm text-gray-300 mb-1">Email</label>
                    <input
                      id="stage-email"
                      type="email"
                      placeholder="your@email.com"
                      className="bg-gray-800 text-white rounded px-3 py-2 border border-gray-600 w-full max-w-md"
                      value={stageEmail}
                      onChange={(e) => setStageEmail(e.target.value)}
                      required
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  className="self-start bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded disabled:opacity-50"
                  disabled={!stageName.trim() || !stageInstitute.trim() || !stageEmail.trim() || stageLoading}
                >
                  {stageLoading ? 'Staging…' : 'Stage'}
                </button>
                <div
                  ref={turnstileContainerRef}
                  className="cf-turnstile"
                />
                {stageTurnstileError && (
                  <p className="text-sm text-red-400">{stageTurnstileError}</p>
                )}
              </form>
            ) : stageDone.error ? (
              <p className="text-red-400">{stageDone.error}</p>
            ) : (
              <p className="text-gray-300">
                Ready. <a href={stageDone.download_url} className="text-blue-400 hover:underline" target="_blank" rel="noreferrer">Download zip</a> at {stageDone.download_url}
              </p>
            )}
          </div>
        )}
        <p className="mt-4 pt-3 border-t border-gray-600 text-sm text-gray-400">
          Working with downloaded data? See the{' '}
          <a
            href={LWA_SOLAR_UTIL_URL}
            className="text-blue-400 hover:underline"
            target="_blank"
            rel="noreferrer"
          >
            lwa-solar-util guide
          </a>
          {' '}and{' '}
          <a
            href={LWA_SOLAR_UTIL_NOTEBOOK_URL}
            className="text-blue-400 hover:underline"
            target="_blank"
            rel="noreferrer"
          >
            example notebooks
          </a>
          .
        </p>
        <p className="mt-3 pt-3 border-t border-gray-600 text-sm text-gray-400">
          Easier access with cloud based data mirror:{' '}
          <a
            href={AWS_DATA_MIRROR_URL}
            className="text-blue-400 hover:underline"
            target="_blank"
            rel="noreferrer"
          >
            AWS repository
          </a>
          {' · '}
          <a
            href={SOLAR_RADIO_CLOUD_GUIDE_URL}
            className="text-blue-400 hover:underline"
            target="_blank"
            rel="noreferrer"
          >
            quick guide
          </a>
          .
        </p>
      </section>

      <section>
        <button
          type="button"
          className="text-gray-300 hover:text-white mb-2"
          onClick={() => { setEphemerisOpen(!ephemerisOpen); loadEphemeris(); }}
        >
          {ephemerisOpen ? '▼' : '▶'} OVRO Sun Ephemeris
        </button>
        {ephemerisOpen && (
          <div className="bg-gray-800/50 rounded p-4 border border-gray-600 text-sm">
            {!ephemeris && <p className="text-gray-400">Loading…</p>}
            {ephemeris?.error && <p className="text-red-400">{ephemeris.error}</p>}
            {ephemeris && !ephemeris.error && (
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <dt className="text-gray-400">Current UTC</dt>
                <dd>{ephemeris.current_time_utc}</dd>
                <dt className="text-gray-400">Sun (alt / az)</dt>
                <dd>{ephemeris.alt_deg}° / {ephemeris.az_deg}°</dd>
                <dt className="text-gray-400">Sunrise 0° (UTC)</dt>
                <dd>{ephemeris.sunrise_utc}</dd>
                <dt className="text-gray-400">Sunset 0° (UTC)</dt>
                <dd>{ephemeris.sunset_utc}</dd>
                <dt className="text-gray-400">Sun above 12° (UTC)</dt>
                <dd>{ephemeris.sun_12up_utc ?? 'N/A'}</dd>
                <dt className="text-gray-400">Sun below 12° (UTC)</dt>
                <dd>{ephemeris.sun_12down_utc ?? 'N/A'}</dd>
              </dl>
            )}
          </div>
        )}
      </section>

      <footer className="mt-10 pt-6 border-t border-gray-700 text-sm text-gray-400 space-y-3">
        <p>
          <span className="text-gray-300">Acknowledgement and data policy:</span>{' '}
          <button
            type="button"
            onClick={() => setDataPolicyOpen(true)}
            className="text-amber-300 hover:underline"
          >
            open the data policy
          </button>
          {' · '}
          <a
            href={DATA_POLICY_URL}
            target="_blank"
            rel="noreferrer"
            className="text-blue-400 hover:underline"
          >
            full OVSA data policy ↗
          </a>
        </p>
        <p>
        If you have any questions, please do not hesitate to reach out to{' '}
        <a href="mailto:peijinzhang8@gmail.com" className="text-blue-400 hover:underline">
          Peijin Zhang
        </a>
        {' '}(peijinzhang8@gmail.com).
        </p>
      </footer>
    </div>
  )
}
