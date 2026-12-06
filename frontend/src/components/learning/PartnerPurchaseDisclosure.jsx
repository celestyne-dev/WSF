// Batch D2: what a buyer is told before paying for a partner programme.
// Every value comes from the signed partner agreement via the server
// (course_purchases.public_course_pricing -> partner_checkout.disclosures);
// nothing here is composed or assumed.
import { safeHref } from '../../utils/partnerDisclosure'

export default function PartnerPurchaseDisclosure({ partner, compact = false }) {
  if (!partner) return null
  const refundHref = safeHref(partner.refundTermsUrl)
  return (
    <div className={`border border-taupe-200 bg-cream p-3 text-sm text-charcoal-700 ${compact ? '' : 'mb-3'}`} data-partner-disclosure>
      <p><strong>Provided by {partner.providerName}</strong>, a WSF learning partner.</p>
      {partner.purchasingArrangement && <p className="mt-1">{partner.purchasingArrangement}</p>}
      <ul className="mt-2 space-y-1 text-xs text-charcoal-600">
        {partner.supportContact && <li>Course support: {partner.supportContact}</li>}
        {refundHref && (
          <li>
            Refunds: <a href={refundHref} className="font-semibold text-burgundy-600 hover:underline" rel="noopener noreferrer"
              target={refundHref.startsWith('https://') ? '_blank' : undefined}>refund terms</a>
          </li>
        )}
        {partner.certificate
          ? <li>Certificate issued by {partner.certificate.issuer}. {partner.certificate.note}</li>
          : <li>No certificate is issued for this course.</li>}
        {partner.membershipNote && <li>{partner.membershipNote}</li>}
      </ul>
    </div>
  )
}
