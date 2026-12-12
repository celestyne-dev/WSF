import { Link } from 'react-router-dom'
import { CATALOGUE_EMPTY_LINKS } from '../../constants/catalogueEmptyLinks'

// Related sections under an empty catalogue's EmptyState (see constants).
export default function CatalogueEmptyLinks({ catalogue }) {
  const links = CATALOGUE_EMPTY_LINKS[catalogue] || []
  if (!links.length) return null
  return (
    <nav aria-label="Related sections" className="mt-5 text-sm text-charcoal-600">
      <p>Meanwhile, explore:</p>
      <ul className="mt-2 flex flex-wrap justify-center gap-x-5 gap-y-1">
        {links.map((l) => (
          <li key={l.to}>
            <Link to={l.to} className="font-medium text-burgundy-600 hover:underline">{l.label}</Link>
          </li>
        ))}
      </ul>
    </nav>
  )
}
