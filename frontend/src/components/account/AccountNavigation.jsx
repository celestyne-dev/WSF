import { useEffect, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { LayoutGrid, UserRound, Bookmark, CalendarDays, GraduationCap, Users, Sparkles, ShieldCheck, FileLock2, LogOut, ShoppingBag, Building2, Link2 } from 'lucide-react'
import { fetchMyPartners } from '../../api/partnerPortal'
import { fetchAffiliateMe } from '../../api/affiliates'

const NAV_GROUPS = [
  {
    label: 'Account',
    items: [
      { to: '/account', label: 'Overview', end: true, icon: LayoutGrid },
      { to: '/account/profile', label: 'Profile', icon: UserRound },
      { to: '/account/saved', label: 'Saved', icon: Bookmark },
      { to: '/account/purchases', label: 'My purchases', icon: ShoppingBag },
    ],
  },
  {
    label: 'Activity',
    items: [
      { to: '/account/events', label: 'My Events', icon: CalendarDays },
      { to: '/account/learning', label: 'My Learning', icon: GraduationCap },
    ],
  },
  {
    label: 'Memberships',
    items: [
      { to: '/account/community', label: 'WSF Community', icon: Users },
      { to: '/account/membership', label: 'WSF Circle', icon: Sparkles },
    ],
  },
  {
    label: 'Settings',
    items: [
      { to: '/account/security', label: 'Security', icon: ShieldCheck },
      { to: '/account/privacy', label: 'Privacy & data', icon: FileLock2 },
    ],
  },
]

const ALL_ITEMS = NAV_GROUPS.flatMap((group) => group.items)

function currentSectionLabel(pathname) {
  return ALL_ITEMS.find((item) => item.to === pathname)?.label || 'Overview'
}

function NavItem({ item, onNavigate }) {
  const Icon = item.icon
  return (
    <NavLink
      to={item.to}
      end={item.end}
      onClick={onNavigate}
      className={({ isActive }) =>
        `flex items-center gap-2.5 border-l-2 px-3 py-2 text-sm font-medium transition-colors ${
          isActive
            ? 'border-burgundy-600 bg-blush-50 text-burgundy-600'
            : 'border-transparent text-charcoal-600 hover:border-taupe-300 hover:text-charcoal'
        }`
      }
    >
      <Icon size={16} className="shrink-0" aria-hidden="true" />
      {item.label}
    </NavLink>
  )
}

// Batch D3b: "Learning partner" appears only for members of a learning
// partner (the server decides membership; this only hides an empty link).
const PARTNER_ITEM = { to: '/account/partner', label: 'Learning partner', icon: Building2 }

function useIsPartnerMember() {
  const [member, setMember] = useState(false)
  useEffect(() => {
    let active = true
    fetchMyPartners().then((rows) => active && setMember(rows.length > 0)).catch(() => {})
    return () => { active = false }
  }, [])
  return member
}

// Batch D6a: "Affiliate" appears for affiliates, or while the programme is
// open to applications (never a partner right; a separate record).
const AFFILIATE_ITEM = { to: '/account/affiliate', label: 'Affiliate', icon: Link2 }

function useShowAffiliate() {
  const [show, setShow] = useState(false)
  useEffect(() => {
    let active = true
    fetchAffiliateMe().then((me) => active && setShow(!!(me?.affiliate || me?.programOpen))).catch(() => {})
    return () => { active = false }
  }, [])
  return show
}

function NavGroups({ onNavigate, partner, affiliate }) {
  const extra = [...(partner ? [PARTNER_ITEM] : []), ...(affiliate ? [AFFILIATE_ITEM] : [])]
  const groups = extra.length
    ? NAV_GROUPS.map((g) => (g.label === 'Activity' ? { ...g, items: [...g.items, ...extra] } : g))
    : NAV_GROUPS
  return (
    <>
      {groups.map((group) => (
        <div key={group.label} className="mb-5 last:mb-0">
          <p className="px-3 text-xs font-semibold uppercase tracking-wide text-charcoal-600/60">{group.label}</p>
          <ul className="mt-1.5 space-y-0.5">
            {group.items.map((item) => (
              <li key={item.to}>
                <NavItem item={item} onNavigate={onNavigate} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </>
  )
}

function SignOutButton({ onSignOut, className }) {
  return (
    <button type="button" onClick={onSignOut} className={className}>
      <LogOut size={16} className="shrink-0" aria-hidden="true" />
      Sign out
    </button>
  )
}

/**
 * Shared account navigation — a plain editorial rail on desktop/tablet
 * (sticky below the public header), collapsed into a native <details>
 * disclosure on mobile so eight nav items don't turn into a horizontal tab
 * strip. No new dependency: <details>/<summary> is keyboard-accessible
 * (focusable summary, Enter/Space toggles) out of the box.
 */
export default function AccountNavigation({ onSignOut }) {
  const location = useLocation()
  const partner = useIsPartnerMember()
  const affiliate = useShowAffiliate()
  const currentLabel = location.pathname.startsWith('/account/partner') ? PARTNER_ITEM.label
    : location.pathname.startsWith('/account/affiliate') ? AFFILIATE_ITEM.label : currentSectionLabel(location.pathname)

  return (
    <>
      <nav aria-label="Account" className="hidden lg:block lg:sticky lg:top-32 lg:max-h-[calc(100vh-9rem)] lg:self-start lg:overflow-y-auto">
        <NavGroups partner={partner} affiliate={affiliate} />
        <div className="mt-2 border-t border-taupe-200 pt-4">
          <SignOutButton
            onSignOut={onSignOut}
            className="flex w-full items-center gap-2.5 px-3 py-2 text-sm font-medium text-charcoal-600 transition-colors hover:text-burgundy-600"
          />
        </div>
      </nav>

      <details className="border border-taupe-200 bg-cream lg:hidden">
        <summary className="flex cursor-pointer select-none items-center justify-between px-4 py-3 text-sm font-semibold text-charcoal">
          <span>Account menu</span>
          <span className="text-charcoal-600">{currentLabel}</span>
        </summary>
        <div className="border-t border-taupe-200 px-2 py-3">
          <NavGroups partner={partner} affiliate={affiliate} />
          <div className="mt-2 border-t border-taupe-200 pt-3">
            <SignOutButton
              onSignOut={onSignOut}
              className="flex w-full items-center gap-2.5 px-3 py-2 text-sm font-medium text-charcoal-600 transition-colors hover:text-burgundy-600"
            />
          </div>
        </div>
      </details>
    </>
  )
}
