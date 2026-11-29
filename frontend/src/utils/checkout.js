// Pure checkout presentation logic (tested in checkout.test.js).

export const RECOVERY_MESSAGE = "If purchases are associated with this email address, we'll send you a secure link to access them."

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

// Field-level errors for the guest checkout form; {} when valid.
export function validateGuestCheckout(form, minimumAge) {
  const errors = {}
  if (!form.email || !EMAIL_RE.test(form.email.trim())) errors.email = 'Please enter a valid email address.'
  if (form.name && form.name.length > 200) errors.name = 'Please use at most 200 characters.'
  if (!form.termsAccepted) errors.termsAccepted = 'Please accept the Terms to continue.'
  if (!form.ageConfirmed) errors.ageConfirmed = `Please confirm that you are at least ${minimumAge || 16} years old.`
  return errors
}

// Backend field errors ({ email: ['...'] }) -> { email: '...' }.
export function fieldErrorsFrom(details) {
  const out = {}
  for (const [key, value] of Object.entries(details || {})) {
    out[key] = Array.isArray(value) ? value[0] : String(value)
  }
  return out
}

// What the confirmation page shows for a server-reported payment state.
// Success is only ever "paid", which the backend reports after verifying
// with Paystack — never from the redirect itself.
export function checkoutStatePresentation(state) {
  switch (state) {
    case 'paid':
      return { tone: 'success', title: 'Thank you for your purchase!', final: true }
    case 'pending':
    case 'processing':
      return { tone: 'pending', title: 'Confirming your payment…',
        message: 'This can take a moment. Please keep this page open — we\'ll update it automatically.', final: false }
    case 'review':
      return { tone: 'pending', title: 'Your payment is being reviewed',
        message: 'We received a response from the payment provider that needs a manual check. You haven\'t been charged twice, and we\'ll email you as soon as it\'s resolved.', final: true }
    case 'cancelled':
      return { tone: 'neutral', title: 'Payment cancelled',
        message: 'No payment was taken. You can try again whenever you\'re ready.', final: true }
    case 'failed':
      return { tone: 'error', title: 'Payment not completed',
        message: 'Your payment didn\'t go through and you haven\'t been charged. Please try again or use another payment method.', final: true }
    default:
      return { tone: 'pending', title: 'Checking your payment…', final: false }
  }
}

// Poll schedule for a pending payment: quick at first, then slower; gives
// up polling (but keeps the pending message) after ~2 minutes.
export function nextPollDelay(attempt) {
  if (attempt < 5) return 2000
  if (attempt < 15) return 5000
  return null
}
