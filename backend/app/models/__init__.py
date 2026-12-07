# SQLAlchemy models live here, one module per domain area. Every module is
# imported below so Flask-Migrate's autogenerate sees the full metadata.
# Planned modules beyond Phase 7 (added progressively, phase by phase):
#
#   advertising.py   Advertisement, AdCampaign, AdPlacement
#
# Each model carries created_at/updated_at timestamps, a status/audit trail
# where relevant, and slugs + SEO fields on public-facing content types.
from app.models.geography import Country  # noqa: F401
from app.models.media import Media, MediaVariant  # noqa: F401
from app.models.user import Permission, Role, User  # noqa: F401
from app.models.token_blocklist import TokenBlocklist  # noqa: F401
from app.models.audit import AuditLog  # noqa: F401
from app.models.taxonomy import Category, Series, Tag, Topic  # noqa: F401
from app.models.people import Author, Organization, Person  # noqa: F401
from app.models.article import Article, ArticleExpert, ArticleRevision, Redirect  # noqa: F401
from app.models.cms import (  # noqa: F401
    AdvertiseMetric,
    AdvertiseOffering,
    AdvertisePage,
    HomepageModule,
    Menu,
    MenuItem,
    SiteSetting,
    SocialLink,
)
from app.models.opportunity import Event, Job, Opportunity  # noqa: F401
from app.models.resource import Resource  # noqa: F401
from app.models.newsletter import NewsletterIssue, NewsletterSubscriber  # noqa: F401
from app.models.community import CommunityPage, Member, MemberNote  # noqa: F401
from app.models.bundles import BundleGrant, CourseBundle, CourseBundlePrice, CourseBundleProgram, PurchasePartialRefund  # noqa: F401,E501
from app.models.discounts import DiscountCode, DiscountCodeAccount, DiscountCodeTarget, DiscountRedemption  # noqa: F401,E501
from app.models.affiliates import (  # noqa: F401
    Affiliate, AffiliateAgreement, AffiliateCode, AffiliateConversion, AffiliateVisitDaily,
)
from app.models.commerce import Order, OrderItem, PartnershipInquiry, Product, Sponsor, SponsorPlacement  # noqa: F401
from app.models.sponsorships import ProgramSponsorship  # noqa: F401
from app.models.mentorship import (  # noqa: F401
    MentorshipApplication,
    MentorshipApplicationNote,
    MentorshipMatch,
    MentorshipMatchNote,
    MentorshipProgram,
    MentorshipSession,
)
from app.models.submissions import StorySubmission, SubmissionMedia, SubmissionNote  # noqa: F401
from app.models.nominations import Nomination, NominationNote  # noqa: F401
from app.models.analytics import AnalyticsEvent  # noqa: F401
from app.models.page import Page, PageRevision  # noqa: F401
from app.models.directory import (  # noqa: F401
    DirectoryCategory,
    DirectoryListing,
    DirectorySubmission,
    DirectorySubmissionNote,
)
from app.models.learning import (  # noqa: F401
    LearningLesson,
    LearningModule,
    LearningPath,
    LearningPathProgram,
    LearningProgram,
    LearningProgramEvent,
    LearningProgramRelatedArticle,
)
from app.models.notification import Notification  # noqa: F401
from app.models.password_reset import PasswordResetToken  # noqa: F401
from app.models.saved_item import SavedItem  # noqa: F401
from app.models.event_registration import EventRegistration  # noqa: F401
from app.models.learning_enrollment import LearningEnrollment, LearningLessonProgress, LearningMediaPosition  # noqa: F401
from app.models.learning_certificate import LearningCertificate  # noqa: F401
from app.models.learning_material import LearningMaterial, LearningMaterialToken  # noqa: F401
from app.models.learning_assessment import LearningAssessmentSession, LearningAssessmentVersion  # noqa: F401
from app.models.learning_assignment import LearningAssignmentSubmission  # noqa: F401
from app.models.circle import CirclePlan, CircleSubscription  # noqa: F401
from app.models.partners import LearningProgramReview, PartnerAgreement, PartnerMember, PartnerProfile  # noqa: F401
from app.models.finance import FinancialStatement, LedgerEntry, PartnerSale, Payout, SaleAdjustment  # noqa: F401
from app.models.entity_redirect import EntityRedirect  # noqa: F401
from app.models.consent import ConsentRecord  # noqa: F401
from app.models.refresh_session import RefreshSession  # noqa: F401
from app.models.csp_violation import CspViolation  # noqa: F401
from app.models.rate_limit import RateLimitCounter  # noqa: F401
from app.models.two_factor import TwoFactorRecoveryCode, UserTwoFactor  # noqa: F401
from app.models.newsletter import (  # noqa: F401
    NewsletterConfirmation,
    NewsletterSendRecord,
    NewsletterSubscriberEvent,
    NewsletterSuppressionImport,
)
from app.models.privacy import PrivacyRequest  # noqa: F401
from app.models.email_verification import EmailVerificationToken  # noqa: F401
from app.models.comment import (  # noqa: F401
    Comment,
    CommentEvent,
    CommentNotificationPreference,
    CommentReport,
    CommentRestriction,
)

__all__ = [
    "Country",
    "Media",
    "MediaVariant",
    "Permission",
    "Role",
    "User",
    "TokenBlocklist",
    "AuditLog",
    "Category",
    "Series",
    "Tag",
    "Topic",
    "Author",
    "Organization",
    "Person",
    "Article",
    "ArticleRevision",
    "Redirect",
    "HomepageModule",
    "Menu",
    "MenuItem",
    "SiteSetting",
    "SocialLink",
    "AdvertisePage",
    "AdvertiseMetric",
    "AdvertiseOffering",
    "Job",
    "Opportunity",
    "Event",
    "Resource",
    "NewsletterIssue",
    "NewsletterSubscriber",
    "Nomination",
    "NominationNote",
    "StorySubmission",
    "SubmissionNote",
    "SubmissionMedia",
    "Member",
    "MemberNote",
    "CommunityPage",
    "PartnershipInquiry",
    "Sponsor",
    "SponsorPlacement",
    "Product",
    "Order",
    "OrderItem",
    "MentorshipProgram",
    "MentorshipApplication",
    "MentorshipApplicationNote",
    "MentorshipMatch",
    "MentorshipMatchNote",
    "MentorshipSession",
    "AnalyticsEvent",
    "DirectoryCategory",
    "DirectoryListing",
    "DirectorySubmission",
    "DirectorySubmissionNote",
    "LearningProgram",
    "LearningModule",
    "LearningLesson",
    "LearningProgramRelatedArticle",
    "LearningProgramEvent",
    "Notification",
    "PasswordResetToken",
    "SavedItem",
    "EventRegistration",
    "LearningEnrollment",
    "LearningLessonProgress",
    "CirclePlan",
    "CircleSubscription",
    "EntityRedirect",
]
