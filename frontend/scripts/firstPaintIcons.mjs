// The lucide-react icons the server first paint mirrors (backend
// app/services/first_paint.py), with the exact props each component passes.
// Shared by gen-first-paint-icons.mjs and the contract test.
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import * as L from 'lucide-react'

export const specs = {
  search: ['Search', { size: 20, 'aria-hidden': 'true' }],
  search16: ['Search', { size: 16, className: 'text-charcoal-600' }],
  quote26Person: ['Quote', { className: 'mx-auto mb-3 text-burgundy-500/50', size: 26 }],
  globe18: ['Globe', { size: 18 }],
  factFileText: ['FileText', { size: 18, 'aria-hidden': 'true', className: 'mt-0.5 shrink-0 text-plum-600' }],
  factLayers: ['Layers', { size: 18, 'aria-hidden': 'true', className: 'mt-0.5 shrink-0 text-plum-600' }],
  factClock: ['Clock', { size: 18, 'aria-hidden': 'true', className: 'mt-0.5 shrink-0 text-plum-600' }],
  factGauge: ['Gauge', { size: 18, 'aria-hidden': 'true', className: 'mt-0.5 shrink-0 text-plum-600' }],
  factListChecks: ['ListChecks', { size: 18, 'aria-hidden': 'true', className: 'mt-0.5 shrink-0 text-plum-600' }],
  factAward: ['Award', { size: 18, 'aria-hidden': 'true', className: 'mt-0.5 shrink-0 text-plum-600' }],
  factBookOpen: ['BookOpen', { size: 18, 'aria-hidden': 'true', className: 'mt-0.5 shrink-0 text-plum-600' }],
  outcomeCheck18: ['Check', { size: 18, 'aria-hidden': 'true', className: 'mt-0.5 shrink-0 text-plum-600' }],
  route14: ['Route', { size: 14, 'aria-hidden': 'true' }],
  contentsPlayCircle: ['PlayCircle', { size: 17, 'aria-hidden': 'true', className: 'shrink-0 text-plum-600' }],
  contentsHeadphones: ['Headphones', { size: 17, 'aria-hidden': 'true', className: 'shrink-0 text-plum-600' }],
  contentsFileText: ['FileText', { size: 17, 'aria-hidden': 'true', className: 'shrink-0 text-plum-600' }],
  contentsListChecks: ['ListChecks', { size: 17, 'aria-hidden': 'true', className: 'shrink-0 text-plum-600' }],
  contentsClipboardCheck: ['ClipboardCheck', { size: 17, 'aria-hidden': 'true', className: 'shrink-0 text-plum-600' }],
  contentsPenLine: ['PenLine', { size: 17, 'aria-hidden': 'true', className: 'shrink-0 text-plum-600' }],
  shoppingBag16: ['ShoppingBag', { size: 16 }],
  clock15: ['Clock', { size: 15 }],
  infinity16Plum: ['Infinity', { size: 16, 'aria-hidden': 'true', className: 'text-plum-600' }],
  user: ['User', { size: 20, 'aria-hidden': 'true' }],
  chevronDown: ['ChevronDown', { size: 14, 'aria-hidden': 'true', className: 'transition-transform' }],
  menu: ['Menu', { size: 26, 'aria-hidden': 'true' }],
  arrowRight16: ['ArrowRight', { size: 16, className: 'transition-transform group-hover:translate-x-0.5' }],
  arrowRight16Plain: ['ArrowRight', { size: 16 }],
  arrowUpRight18: ['ArrowUpRight', { size: 18, className: 'transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5' }],
  quote32: ['Quote', { size: 32, className: 'mt-4 text-blush-200/70' }],
  clock12: ['Clock', { size: 12, 'aria-hidden': 'true' }],
  clock13: ['Clock', { size: 13 }],
  mapPin13: ['MapPin', { size: 13, 'aria-hidden': 'true' }],
  mapPin13Plain: ['MapPin', { size: 13 }],
  globe13: ['Globe2', { size: 13 }],
  calendarClock12: ['CalendarClock', { size: 12, 'aria-hidden': 'true' }],
  chevronRight12: ['ChevronRight', { size: 12 }],
  chevronDown18Toc: ['ChevronDown', { size: 18, 'aria-hidden': 'true', className: 'text-charcoal-600 transition-transform group-open:rotate-180' }],
  sparkles14: ['Sparkles', { size: 14, className: 'mt-0.5 shrink-0 text-charcoal-600/60' }],
  mail11: ['Mail', { size: 11 }],
  lock11: ['Lock', { size: 11 }],
  sparkles11: ['Sparkles', { size: 11 }],
  externalLink11: ['ExternalLink', { size: 11 }],
  check18Resource: ['Check', { size: 18, className: 'mt-0.5 shrink-0 text-plum-600', 'aria-hidden': 'true' }],
  'pathway:briefcase': ['Briefcase', { size: 20, 'aria-hidden': 'true' }],
  'pathway:graduation-cap': ['GraduationCap', { size: 20, 'aria-hidden': 'true' }],
  'pathway:users': ['Users', { size: 20, 'aria-hidden': 'true' }],
  'pathway:book-open': ['BookOpen', { size: 20, 'aria-hidden': 'true' }],
  'pathway:lightbulb': ['Lightbulb', { size: 20, 'aria-hidden': 'true' }],
  'pathway:compass': ['Compass', { size: 20, 'aria-hidden': 'true' }],
  'pathway:calendar': ['Calendar', { size: 20, 'aria-hidden': 'true' }],
  'pathway:sparkles': ['Sparkles', { size: 20, 'aria-hidden': 'true' }],
  'pathway:heart-handshake': ['HeartHandshake', { size: 20, 'aria-hidden': 'true' }],
  'pathway:rocket': ['Rocket', { size: 20, 'aria-hidden': 'true' }],
  'pathway:target': ['Target', { size: 20, 'aria-hidden': 'true' }],
  'pathway:megaphone': ['Megaphone', { size: 20, 'aria-hidden': 'true' }],
  'pathway:globe': ['Globe', { size: 20, 'aria-hidden': 'true' }],
  'pathway:award': ['Award', { size: 20, 'aria-hidden': 'true' }],
}

export function renderFirstPaintIcons() {
  const out = {}
  for (const [key, [name, props]] of Object.entries(specs)) out[key] = renderToStaticMarkup(createElement(L[name], props))
  return out
}
