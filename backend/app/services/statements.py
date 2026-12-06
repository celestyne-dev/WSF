"""Batch D1c: monthly partner statements, per party, per currency.

Period boundaries: a calendar month in COMMERCE_REPORTING_TIMEZONE (default
UTC), converted to UTC instants [start, end). Ledger entries are counted by
their posting time `effective_at` (never back-dated), sales by
`recognized_at`, refunds/chargebacks by when they were recorded.

  opening balance  = sum of ledger amounts posted before the period
  closing balance  = opening + every ledger amount posted in the period
  outstanding      = closing balance (what the party is owed, may be < 0)

A preview is computed live. Finalizing stores the computed statement as an
append-only snapshot; a finalized statement can't be recreated or changed,
and because entries are never back-dated or edited, recomputing the same
period later gives the same figures (tested). Only months that have ended
can be finalized. Statements carry no customer personal data.
"""
import csv
import datetime as dt
import io
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app
from sqlalchemy import func

from app.extensions import db
from app.models.finance import FinancialStatement, LedgerEntry, PartnerSale, SaleAdjustment
from app.services.audit import log_action
from app.utils.responses import ApiError

LINE_LABELS = {
    "sale_allocation": "Revenue allocation", "fee_adjustment": "Processing fee deduction",
    "tax_adjustment": "Tax deduction", "refund_adjustment": "Refund adjustment",
    "chargeback_adjustment": "Chargeback", "chargeback_reversal": "Chargeback reversal",
    "manual_adjustment": "Manual adjustment", "adjustment_reversal": "Adjustment reversal",
    "commission_allocation": "Affiliate commission", "payout_completed": "Payout",
}


def reporting_timezone():
    name = current_app.config.get("COMMERCE_REPORTING_TIMEZONE") or "UTC"
    try:
        return name, ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return "UTC", ZoneInfo("UTC")


def period_bounds(period):
    try:
        year, month = (int(p) for p in str(period).split("-"))
        start_local = dt.datetime(year, month, 1)
    except (ValueError, TypeError):
        raise ApiError("period must look like 2026-11.", 422, code="validation_error")
    end_local = dt.datetime(year + (month == 12), month % 12 + 1, 1)
    tz_name, tz = reporting_timezone()
    return (tz_name, start_local.replace(tzinfo=tz).astimezone(dt.timezone.utc),
            end_local.replace(tzinfo=tz).astimezone(dt.timezone.utc))


def compute_statement(party_type, party_id, currency, period):
    tz_name, start, end = period_bounds(period)

    def entries_sum(*, before=None, types=None):
        q = db.session.query(func.coalesce(func.sum(LedgerEntry.amount_minor), 0)).filter(
            LedgerEntry.party_type == party_type, LedgerEntry.party_id == party_id, LedgerEntry.currency == currency)
        q = q.filter(LedgerEntry.effective_at < start) if before else q.filter(
            LedgerEntry.effective_at >= start, LedgerEntry.effective_at < end)
        if types:
            q = q.filter(LedgerEntry.entry_type.in_(types))
        return int(q.scalar())

    opening = entries_sum(before=True)
    by_type = {t: entries_sum(types=(t,)) for t in LINE_LABELS}
    movement = entries_sum()
    reserved_end = int(db.session.query(func.coalesce(func.sum(LedgerEntry.reserved_minor), 0)).filter(
        LedgerEntry.party_type == party_type, LedgerEntry.party_id == party_id, LedgerEntry.currency == currency,
        LedgerEntry.effective_at < end).scalar())

    sales = {"count": 0, "grossMinor": 0, "discountMinor": 0}
    returned = {"refund": 0, "chargeback": 0}
    lines = []
    if party_type == "partner":
        row = db.session.query(func.count(PartnerSale.id), func.coalesce(func.sum(PartnerSale.charged_minor), 0),
                               func.coalesce(func.sum(PartnerSale.discount_minor), 0)).filter(
            PartnerSale.partner_id == party_id, PartnerSale.currency == currency,
            PartnerSale.recognized_at >= start, PartnerSale.recognized_at < end).one()
        sales = {"count": int(row[0]), "grossMinor": int(row[1]), "discountMinor": int(row[2])}
        for kind, total in db.session.query(SaleAdjustment.kind, func.sum(SaleAdjustment.amount_minor)).join(
                PartnerSale, SaleAdjustment.sale_id == PartnerSale.id).filter(
                PartnerSale.partner_id == party_id, SaleAdjustment.currency == currency,
                SaleAdjustment.created_at >= start, SaleAdjustment.created_at < end).group_by(SaleAdjustment.kind):
            returned[kind] = int(total)
    for entry in LedgerEntry.query.filter(
            LedgerEntry.party_type == party_type, LedgerEntry.party_id == party_id, LedgerEntry.currency == currency,
            LedgerEntry.effective_at >= start, LedgerEntry.effective_at < end,
            LedgerEntry.amount_minor != 0).order_by(LedgerEntry.effective_at, LedgerEntry.id):
        program = entry.sale.learning_program.title if entry.sale is not None else None
        lines.append({"date": entry.effective_at.astimezone(reporting_timezone()[1]).date().isoformat(),
                      "type": entry.entry_type, "label": LINE_LABELS.get(entry.entry_type, entry.entry_type),
                      "reference": entry.source_reference, "program": program, "memo": entry.memo,
                      "amountMinor": int(entry.amount_minor)})
    closing = opening + movement
    return {
        "partyType": party_type, "partyId": party_id, "currency": currency, "period": period, "timezone": tz_name,
        "periodStartUtc": start.isoformat(), "periodEndUtc": end.isoformat(),
        "openingBalanceMinor": opening,
        "verifiedSales": sales,
        "refundsMinor": returned["refund"], "chargebacksMinor": returned["chargeback"],
        "revenueAllocationMinor": by_type["sale_allocation"],
        "deductionsMinor": by_type["fee_adjustment"] + by_type["tax_adjustment"],
        "refundAdjustmentsMinor": by_type["refund_adjustment"] + by_type["chargeback_adjustment"]
        + by_type["chargeback_reversal"],
        "affiliateAdjustmentsMinor": by_type["commission_allocation"],
        "manualAdjustmentsMinor": by_type["manual_adjustment"] + by_type["adjustment_reversal"],
        "payoutsMinor": -by_type["payout_completed"],
        "closingBalanceMinor": closing,
        "reservedAtEndMinor": reserved_end,
        "outstandingPayableMinor": closing,
        "lines": lines,
    }


def finalize_statement(party_type, party_id, currency, period, actor):
    tz_name, start, end = period_bounds(period)
    if end > dt.datetime.now(dt.timezone.utc):
        raise ApiError("Only a month that has ended can be finalized.", 409, code="period_open")
    existing = FinancialStatement.query.filter_by(party_type=party_type, party_id=party_id, currency=currency,
                                                  period=period).first()
    if existing is not None:
        return existing, False
    snapshot = compute_statement(party_type, party_id, currency, period)
    statement = FinancialStatement(party_type=party_type, party_id=party_id, currency=currency, period=period,
                                   timezone=tz_name, period_start_utc=start, period_end_utc=end, snapshot=snapshot,
                                   finalized_by_id=actor.id)
    db.session.add(statement)
    db.session.commit()
    log_action(actor, "statement.finalized", "FinancialStatement", statement.id,
               changes={"party": f"{party_type}:{party_id}", "currency": currency, "period": period})
    return statement, True


def _safe_cell(value):
    """CSV formula-injection guard: a cell starting with = + - @ (or a tab /
    carriage return) is prefixed with an apostrophe."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def statement_csv(snapshot, party_name):
    cur = snapshot["currency"]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([_safe_cell(c) for c in ("Statement", party_name, snapshot["period"], cur,
                                             f"Timezone {snapshot['timezone']}")])
    writer.writerow([f"Opening balance ({cur}, minor units)", snapshot["openingBalanceMinor"]])
    writer.writerow([])
    writer.writerow(["Date", "Type", "Program", "Reference", "Memo", f"Amount ({cur}, minor units)"])
    for line in snapshot["lines"]:
        writer.writerow([_safe_cell(line["date"]), _safe_cell(line["label"]), _safe_cell(line["program"]),
                         _safe_cell(line["reference"]), _safe_cell(line["memo"]), line["amountMinor"]])
    writer.writerow([])
    for label, key in (("Verified sales (gross)", None), ("Refunds", "refundsMinor"),
                       ("Chargebacks", "chargebacksMinor"), ("Revenue allocation", "revenueAllocationMinor"),
                       ("Deductions", "deductionsMinor"), ("Refund and chargeback adjustments", "refundAdjustmentsMinor"),
                       ("Affiliate adjustments", "affiliateAdjustmentsMinor"),
                       ("Manual adjustments", "manualAdjustmentsMinor"), ("Payouts", "payoutsMinor"),
                       ("Closing balance", "closingBalanceMinor"), ("Outstanding payable", "outstandingPayableMinor")):
        value = snapshot["verifiedSales"]["grossMinor"] if key is None else snapshot[key]
        writer.writerow([f"{label} ({cur}, minor units)", value])
    return out.getvalue()
