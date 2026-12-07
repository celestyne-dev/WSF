"""Shop products -> where "Buy" goes (CMS-managed purchase destination).

A Shop Product is a catalogue entry, not a second payment system. Its
purchase destination is one of:
- "resource": the linked premium Resource's own checkout (its prices,
  checkout mode, delivery) — the Resource is the authoritative price;
- "course":   the LearningProgram linked to this Product, through the
  standalone course checkout (its price IS this Product's price);
- "external": the existing purchase URL (unchanged behaviour);
- "none":     informational / not sold online.
Existing products keep "external" (if they had a purchase URL) or "none":
nothing is silently turned into a Paystack product. Administrative Orders
are untouched and never create entitlements.
"""
from app.utils.responses import ApiError

DESTINATIONS = ("external", "resource", "course", "bundle", "none")


def _linked_course(product):
    from app.models.learning import LearningProgram

    if product.id is None:
        return []
    return LearningProgram.query.filter_by(product_id=product.id).all()


def destination_error(product):
    """None if the product's destination is valid, else a message."""
    dest = product.purchase_destination
    if dest not in DESTINATIONS:
        return "Choose a purchase destination."
    if dest == "external" and not product.purchase_url:
        return "An external destination needs a purchase URL."
    if dest == "resource":
        r = product.resource
        if r is None:
            return "Link a premium Resource to sell it through WSF checkout."
        if r.access_type != "premium":
            return "Only a premium Resource can be sold through WSF checkout."
    if dest == "bundle":
        from app.services.course_bundles import bundle_for_product

        bundle = bundle_for_product(product)
        if bundle is None or len(bundle.programs) < 2 or not bundle.prices:
            return "Set up the bundle first: at least two courses and a price."
    if dest == "course":
        courses = _linked_course(product)
        if len(courses) != 1:
            return "Link exactly one course (in its editor) to this Product to sell it through WSF checkout."
        if courses[0].access_type != "product":
            return "The linked course must use Product access."
    return None


def validate_destination(product):
    error = destination_error(product)
    if error:
        raise ApiError(error, 422, code="validation_error", errors={"purchaseDestination": [error]})


def public_purchase(product, viewer=None):
    """What the public product page needs to show the right button. Prices
    come from the checkout target, never from a second copy."""
    dest = product.purchase_destination
    if dest == "bundle":
        from app.services.course_bundles import bundle_for_product, public_payload

        return public_payload(bundle_for_product(product), viewer) or {"destination": "none"}
    if dest == "resource" and product.resource is not None:
        from app.services.guest_checkout import guest_checkout_available
        from app.services.pricing import public_pricing_payload, transaction_type_for

        r = product.resource
        if not r.is_publicly_visible() or r.access_type != "premium":
            return {"destination": "none"}
        pricing = public_pricing_payload(r, transaction_type_for(r))
        return {"destination": "resource", "targetSlug": r.slug, "guestCheckout": guest_checkout_available(r),
                **pricing}
    if dest == "course":
        from app.services.course_purchases import public_course_pricing

        courses = _linked_course(product)
        if len(courses) == 1 and courses[0].status == "published":
            pricing = public_course_pricing(courses[0])
            if pricing:
                return {"destination": "course", "targetSlug": courses[0].slug,
                        "guestCheckout": pricing["checkoutMode"] == "purchase_first", **pricing}
        return {"destination": "none"}
    if dest == "external" and product.purchase_url:
        return {"destination": "external", "url": product.purchase_url}
    return {"destination": "none"}


def studio_advisories(product):
    notes = []
    if product.purchase_destination in ("external", "none") and product.resource is not None \
            and product.resource.access_type == "premium":
        notes.append("This product is linked to a premium Resource and could be sold through WSF checkout "
                     "(purchase destination: Resource).")
    if product.purchase_destination in ("external", "none") and len(_linked_course(product)) == 1:
        notes.append("A course is linked to this product and could be sold through WSF checkout "
                     "(purchase destination: Course).")
    if product.purchase_destination == "resource" and product.resource is not None:
        notes.append("The price shown in the Shop comes from the linked Resource's prices; this product's own "
                     "price fields are not used for checkout.")
    if product.purchase_destination == "bundle":
        from app.services.course_bundles import bundle_for_product, bundle_ineligibility

        bundle = bundle_for_product(product)
        if bundle is not None:
            problem = bundle_ineligibility(bundle)
            if problem:
                notes.append(f"Not on sale: {problem}")
            notes.append("The bundle's own prices (per currency) are used at checkout; this product's price "
                         "fields are not.")
    error = destination_error(product)
    if error:
        notes.append(error)
    return notes
