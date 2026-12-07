"""Batch D6b: sponsored learning (see SPONSORED_LEARNING.md).

A ProgramSponsorship links an existing Sponsor (the campaign record staff
already manage under Partnerships > Sponsors) to one learning programme or
one learning path. General website sponsorship (Sponsor placements on the
homepage and articles) is unchanged and separate.

A sponsorship is an acknowledgement, never a permission or a price:
* it never changes a price, makes a paid course free, or changes Circle or
  Lifetime eligibility;
* it grants no publishing, editorial, assessment, certificate or learner
  data rights to anyone;
* it creates no ledger entry and no payout;
* subsidised access only ever runs through an existing D5 discount code
  that staff link to it, which then works only while the sponsorship is
  live (and the `sponsoredDiscounts` activation flag is on).

No amount, fee or contractual obligation is stored: the sponsorship holds
the agreement's reference only.
"""
from app.extensions import db

SPONSORSHIP_STATUSES = ("draft", "active", "ended", "withdrawn")
SPONSORSHIP_MODELS = (
    "full_access",             # learners pay nothing because the course is already free on WSF
    "subsidised_access",       # an existing discount code, linked here, lowers the price
    "content_development",     # the sponsor funded the development of the content
    "campaign",                # part of a sponsored campaign or initiative
    "professional_development",
)
# Wording shown publicly. "Developed in partnership with" is only allowed for
# content_development (it describes how the course was made); the sponsor is
# never described as author, endorser or accreditor.
ACKNOWLEDGEMENT_LABELS = ("Sponsored by", "Supported by", "Developed in partnership with")
LABELS_BY_MODEL = {
    "full_access": ("Sponsored by", "Supported by"),
    "subsidised_access": ("Sponsored by", "Supported by"),
    "content_development": ("Supported by", "Developed in partnership with"),
    "campaign": ("Sponsored by", "Supported by"),
    "professional_development": ("Sponsored by", "Supported by"),
}
SPONSORSHIP_TRANSITIONS = {
    "draft": ("active", "withdrawn"),
    "active": ("ended", "withdrawn"),
    "ended": (),
    "withdrawn": (),
}


def _in(column, values):
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class ProgramSponsorship(db.Model):
    __tablename__ = "program_sponsorships"
    __table_args__ = (
        db.CheckConstraint(_in("status", SPONSORSHIP_STATUSES), name="ck_program_sponsorships_status"),
        db.CheckConstraint(_in("sponsorship_model", SPONSORSHIP_MODELS), name="ck_program_sponsorships_model"),
        db.CheckConstraint(_in("acknowledgement_label", ACKNOWLEDGEMENT_LABELS),
                           name="ck_program_sponsorships_label"),
        db.CheckConstraint("(learning_program_id IS NULL) <> (learning_path_id IS NULL)",
                           name="ck_program_sponsorships_one_target"),
        db.CheckConstraint("ends_on IS NULL OR starts_on IS NULL OR ends_on >= starts_on",
                           name="ck_program_sponsorships_dates"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # RESTRICT: a sponsor with sponsorship history can't be deleted (archive it).
    sponsor_id = db.Column(db.Integer, db.ForeignKey("sponsors.id", ondelete="RESTRICT"), nullable=False, index=True)
    learning_program_id = db.Column(db.Integer, db.ForeignKey("learning_programs.id", ondelete="RESTRICT"),
                                    nullable=True, index=True)
    learning_path_id = db.Column(db.Integer, db.ForeignKey("learning_paths.id", ondelete="RESTRICT"),
                                 nullable=True, index=True)
    reference = db.Column(db.String(120), nullable=False)  # the signed sponsorship agreement's reference
    status = db.Column(db.String(20), nullable=False, default="draft", server_default="draft")
    sponsorship_model = db.Column(db.String(40), nullable=False)
    acknowledgement_label = db.Column(db.String(40), nullable=False, default="Sponsored by")
    acknowledgement_text = db.Column(db.String(500), nullable=True)  # approved wording, optional
    disclosure_text = db.Column(db.String(1000), nullable=True)      # approved disclosure, required to activate
    logo_media_id = db.Column(db.Integer, db.ForeignKey("media.id", ondelete="SET NULL"), nullable=True)
    starts_on = db.Column(db.Date, nullable=True)
    ends_on = db.Column(db.Date, nullable=True)
    terms_summary = db.Column(db.Text, nullable=True)        # internal; never public, never reported
    access_arrangement = db.Column(db.Text, nullable=True)   # internal description of the approved arrangement
    discount_code_id = db.Column(db.Integer, db.ForeignKey("discount_codes.id", ondelete="SET NULL"),
                                 nullable=True, index=True)
    # Whether staff may share the aggregate report with the sponsor.
    reporting_permitted = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    end_reason = db.Column(db.String(500), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    activated_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    activated_at = db.Column(db.DateTime(timezone=True), nullable=True)
    ended_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(),
                           nullable=False)

    sponsor = db.relationship("Sponsor", foreign_keys=[sponsor_id])
    program = db.relationship("LearningProgram", foreign_keys=[learning_program_id])
    path = db.relationship("LearningPath", foreign_keys=[learning_path_id])
    logo = db.relationship("Media", foreign_keys=[logo_media_id])
    discount_code = db.relationship("DiscountCode", foreign_keys=[discount_code_id])
