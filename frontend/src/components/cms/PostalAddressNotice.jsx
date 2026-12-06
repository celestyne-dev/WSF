import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchEmailCompliance } from '../../api/newsletter'

// Hardening Batch C3: the organisation's postal address belongs in the
// footer of every marketing email. WSF never invents it. While it is blank
// this notice appears wherever newsletter marketing is prepared or exported,
// with a direct link to the setting. Transactional email (password resets,
// receipts, verification) is never blocked by it.
export default function PostalAddressNotice({ status: given, context = 'export' }) {
  const [fetched, setFetched] = useState(null)
  useEffect(() => {
    if (given !== undefined) return undefined
    let active = true
    fetchEmailCompliance()
      .then((data) => active && setFetched(data))
      .catch(() => {}) // the notice is advisory; a failed check shows nothing
    return () => {
      active = false
    }
  }, [given])
  const status = given !== undefined ? given : fetched
  if (!status || status.postalAddressSet) return null
  return (
    <div role="status" data-postal-address-notice className="border border-amber-300 bg-amber-50 p-3 text-xs text-charcoal">
      <p className="font-semibold">No postal address is set for WSF emails</p>
      <p className="mt-1">
        {context === 'export'
          ? 'Don’t send this newsletter (or any marketing from an exported list) until the organisation’s real postal address is set: it must appear in the email footer alongside a working unsubscribe link.'
          : 'Newsletter marketing should not be sent until the organisation’s real postal address is set.'}{' '}
        Password resets, receipts, verification and other transactional emails keep working; their footer simply leaves the address out.
      </p>
      <Link to={status.settingsPath || '/admin/settings#postal-address'} className="mt-1 inline-block font-semibold text-burgundy-600 hover:underline">
        Set the postal address (Settings → Site Identity)
      </Link>
    </div>
  )
}
