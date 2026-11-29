// Shop product -> the Buy button (backend app/services/shop_checkout.py).
// Internal destinations reuse the resource/course checkout and its price;
// external keeps the existing purchase URL; anything else isn't sold online.
export function productPurchaseAction(purchase, { signedIn = false, available = true } = {}) {
  if (!available || !purchase) return null
  if (purchase.destination === 'external' && purchase.url) {
    return { kind: 'external', href: purchase.url, label: 'Buy now' }
  }
  const price = purchase.formatted
    || (purchase.prices || []).find((p) => p.currency === purchase.defaultCurrency)?.formatted
    || (purchase.prices || [])[0]?.formatted
  const label = price ? `Buy now — ${price}` : 'Buy now'
  if (purchase.destination === 'resource') {
    const guest = purchase.guestCheckout && !signedIn
    return { kind: 'internal', to: guest ? `/checkout/resources/${purchase.targetSlug}` : `/resources/${purchase.targetSlug}`, label }
  }
  if (purchase.destination === 'course') {
    const guest = purchase.guestCheckout && !signedIn
    return { kind: 'internal', to: guest ? `/checkout/courses/${purchase.targetSlug}` : `/learning/${purchase.targetSlug}`, label }
  }
  return null
}
