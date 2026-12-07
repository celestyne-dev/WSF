"""Batch D3b: aggregate reporting for a learning partner (D3.7).

Counts and sums only, per programme and per currency (KES and USD are never
added together). Nothing here returns a learner's name, email, contact
details, attempts, submissions, reflections or other history; there is no
per-learner row at all. Rates are integer percentages (no floating point) and
are withheld for cohorts smaller than SMALL_COHORT, so a rate can't single
out one or two people. Any future sharing of identifiable learner data needs
a separately approved lawful arrangement (owner decision), not a flag here.
"""
import datetime as dt

from sqlalchemy import case, func

from app.extensions import db
from app.models.finance import PartnerSale, SaleAdjustment, Settlement
from app.models.learning import LearningProgram
from app.models.learning_enrollment import LearningEnrollment
from app.models.partners import LearningProgramReview
from app.services.finance_payloads import amount
from app.services.partners import SUPPORTED_CURRENCIES

SMALL_COHORT = 5
TREND_MONTHS = 12


def organization_programs(partner):
    """Programmes the partner reports on: its own partner-authored courses
    and any published course WSF lists under its organization."""
    return LearningProgram.query.filter(
        LearningProgram.provider_organization_id == partner.organization_id,
        db.or_(LearningProgram.review_status.isnot(None), LearningProgram.status == "published"),
    ).order_by(LearningProgram.title).all()


def _rate(part, whole):
    if whole < SMALL_COHORT:
        return None
    return (part * 100) // whole


def _enrollment_counts(program_ids):
    if not program_ids:
        return {}
    rows = db.session.query(
        LearningEnrollment.learning_program_id,
        func.count(LearningEnrollment.id),
        func.sum(case((LearningEnrollment.completed_at.isnot(None), 1), else_=0)),
        func.sum(case(((LearningEnrollment.status == "active") & LearningEnrollment.completed_at.is_(None), 1),
                      else_=0)),
    ).filter(LearningEnrollment.learning_program_id.in_(program_ids)) \
        .group_by(LearningEnrollment.learning_program_id).all()
    return {pid: {"enrolled": int(total or 0), "completed": int(done or 0), "inProgress": int(active or 0)}
            for pid, total, done, active in rows}


def _month_start(today, back):
    year, month = today.year, today.month - back
    while month <= 0:
        month += 12
        year -= 1
    return dt.datetime(year, month, 1, tzinfo=dt.timezone.utc)


def _trend(program_ids, today=None):
    today = today or dt.datetime.now(dt.timezone.utc)
    months = [_month_start(today, back) for back in range(TREND_MONTHS - 1, -1, -1)]
    out = [{"month": m.strftime("%Y-%m"), "enrolled": 0, "completed": 0} for m in months]
    if not program_ids:
        return out
    index = {row["month"]: row for row in out}
    since = months[0]
    for column, key in ((LearningEnrollment.enrolled_at, "enrolled"), (LearningEnrollment.completed_at, "completed")):
        bucket = func.to_char(func.timezone("UTC", column), "YYYY-MM")
        rows = db.session.query(bucket, func.count(LearningEnrollment.id)).filter(
            LearningEnrollment.learning_program_id.in_(program_ids), column.isnot(None), column >= since,
        ).group_by(bucket).all()
        for month, count in rows:
            if month in index:
                index[month][key] = int(count)
    return out


def _finance(partner, program_ids):
    """Per programme and currency: verified sales, refunds, chargebacks and
    the partner's derived earnings; plus recorded settlements per currency
    (payments minus recoveries)."""
    per_program = {}
    if program_ids:
        sales = db.session.query(
            PartnerSale.learning_program_id, PartnerSale.currency, func.count(PartnerSale.id),
            func.coalesce(func.sum(PartnerSale.charged_minor), 0),
        ).filter(PartnerSale.partner_id == partner.id, PartnerSale.learning_program_id.in_(program_ids)) \
            .group_by(PartnerSale.learning_program_id, PartnerSale.currency).all()
        for pid, cur, count, charged in sales:
            per_program.setdefault(pid, {})[cur] = {"sales": int(count), "chargedMinor": int(charged), "refundsMinor": 0,
                                                    "chargebacksMinor": 0, "earningsMinor": 0}
        adjustments = db.session.query(
            PartnerSale.learning_program_id, SaleAdjustment.currency, SaleAdjustment.kind,
            func.coalesce(func.sum(SaleAdjustment.amount_minor), 0),
        ).join(PartnerSale, PartnerSale.id == SaleAdjustment.sale_id) \
            .filter(PartnerSale.partner_id == partner.id, PartnerSale.learning_program_id.in_(program_ids)) \
            .group_by(PartnerSale.learning_program_id, SaleAdjustment.currency, SaleAdjustment.kind).all()
        for pid, cur, kind, total in adjustments:
            row = per_program.get(pid, {}).get(cur)
            if row is None:
                continue
            if kind == "refund":
                row["refundsMinor"] += int(total)
            elif kind == "chargeback":
                row["chargebacksMinor"] += int(total)  # recorded; a won dispute shows in earnings, not here
        from app.services.partner_sales import desired_partner_total

        for sale in PartnerSale.query.filter(PartnerSale.partner_id == partner.id,
                                             PartnerSale.learning_program_id.in_(program_ids)).all():
            row = per_program.get(sale.learning_program_id, {}).get(sale.currency)
            if row is not None:
                row["earningsMinor"] += desired_partner_total(sale)
    payouts = {}
    for cur, kind, total in db.session.query(Settlement.currency, Settlement.kind,
                                             func.coalesce(func.sum(Settlement.amount_minor), 0)).filter(
            Settlement.party_type == "partner", Settlement.party_id == partner.id) \
            .group_by(Settlement.currency, Settlement.kind).all():
        payouts[cur] = payouts.get(cur, 0) + (int(total) if kind == "settlement" else -int(total))
    formatted = {}
    for pid, by_cur in per_program.items():
        formatted[pid] = [{"currency": cur, **row, **{k[:-5] + "Formatted": amount(v, cur)["formatted"]
                                                       for k, v in row.items() if k.endswith("Minor")}}
                          for cur, row in sorted(by_cur.items())]
    paid = [{"currency": cur, "paidMinor": int(payouts.get(cur, 0)),
             "paidFormatted": amount(int(payouts.get(cur, 0)), cur)["formatted"]} for cur in SUPPORTED_CURRENCIES]
    return formatted, paid


def partner_report(partner, include_finance):
    programs = organization_programs(partner)
    ids = [p.id for p in programs]
    counts = _enrollment_counts(ids)
    finance, payouts = _finance(partner, ids) if include_finance else ({}, None)
    rows = []
    for p in programs:
        c = counts.get(p.id, {"enrolled": 0, "completed": 0, "inProgress": 0})
        row = {"id": p.id, "title": p.title, "status": p.status, "reviewStatus": p.review_status, **c,
               "completionRate": _rate(c["completed"], c["enrolled"]), "smallCohort": c["enrolled"] < SMALL_COHORT}
        if include_finance:
            row["sales"] = finance.get(p.id, [])
        rows.append(row)
    report = {"programs": rows, "trend": _trend(ids), "smallCohortThreshold": SMALL_COHORT,
              "includesFinance": bool(include_finance)}
    if include_finance:
        report["payoutTotals"] = payouts
    return report


def partner_overview(partner):
    authored = LearningProgram.query.filter(LearningProgram.provider_organization_id == partner.organization_id,
                                            LearningProgram.review_status.isnot(None)).all()
    by_state = {s: 0 for s in ("draft", "submitted", "changes_requested", "approved", "published")}
    for p in authored:
        by_state[p.review_status] = by_state.get(p.review_status, 0) + 1
    programs = organization_programs(partner)
    counts = _enrollment_counts([p.id for p in programs])
    enrolled = sum(c["enrolled"] for c in counts.values())
    completed = sum(c["completed"] for c in counts.values())
    actions = []
    for p in authored:
        if p.review_status == "changes_requested":
            note = LearningProgramReview.query.filter_by(learning_program_id=p.id, action="changes_requested") \
                .order_by(LearningProgramReview.id.desc()).first()
            actions.append({"programId": p.id, "title": p.title, "kind": "changes_requested",
                            "notes": note.notes if note else None})
        elif p.review_status == "draft":
            actions.append({"programId": p.id, "title": p.title, "kind": "draft_not_submitted", "notes": None})
    titles = {p.id: p.title for p in authored}
    recent = LearningProgramReview.query.filter(LearningProgramReview.learning_program_id.in_(list(titles) or [0])) \
        .order_by(LearningProgramReview.id.desc()).limit(10).all()
    return {
        "programs": {**by_state, "publishedOnSite": sum(1 for p in programs if p.status == "published")},
        "enrolled": enrolled, "completed": completed, "completionRate": _rate(completed, enrolled),
        "actionItems": actions,
        # Actions only (no reviewer or member names): what happened, to which course, when.
        "recentActivity": [{"programId": r.learning_program_id, "title": titles.get(r.learning_program_id),
                            "action": r.action, "at": r.created_at.isoformat() if r.created_at else None}
                           for r in recent],
    }


def organization_payload(partner, member):
    """The partner's own profile, team and agreements. Financial terms only
    for roles that may see finance; emails of the team only for owners."""
    from app.services.partner_access import CAPABILITIES
    from app.services.partners import contract_status

    org = partner.organization
    finance = member.role in CAPABILITIES["finance.read"]
    owner = member.role == "owner"
    team = [{"name": m.user.full_name if m.user else None, "role": m.role,
             **({"email": m.user.email} if owner and m.user else {})}
            for m in sorted(partner.members, key=lambda m: m.id)]
    agreements = []
    for a in sorted(partner.agreements, key=lambda a: (a.reference, a.version)):
        if a.status == "draft":
            continue  # unapproved drafts are WSF's working documents
        row = {"reference": a.reference, "version": a.version, "status": a.status,
               "partnershipModel": a.partnership_model, "currencies": a.currencies or [],
               "effectiveFrom": a.effective_from.isoformat() if a.effective_from else None,
               "effectiveTo": a.effective_to.isoformat() if a.effective_to else None,
               "programmes": [p.title for p in a.programs]}
        if finance:
            row.update({"partnerShareBps": a.partner_share_bps, "payoutTerms": a.payout_terms,
                        "holdingDays": a.holding_days, "refundResponsibility": a.refund_responsibility,
                        "chargebackResponsibility": a.chargeback_responsibility})
        agreements.append(row)
    return {
        "organization": {"name": org.name, "website": org.website, "shortDescription": org.short_description},
        "status": partner.status, "partnershipModel": partner.partnership_model,
        "contractStatus": contract_status(partner), "yourRole": member.role,
        "team": team, "agreements": agreements,
    }
