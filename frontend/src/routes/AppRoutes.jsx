import { lazy, Suspense, useEffect, useRef } from 'react'
import { Routes, Route, Navigate, useLocation, useParams } from 'react-router-dom'
import PublicLayout from '../layouts/PublicLayout'
import PageLoader from '../components/ui/PageLoader'
import { releaseFirstPaintSnapshot } from '../utils/firstPaintSnapshot'
// WSF SEO Phase 2D — these two are the only routes the server ever embeds
// a bootstrap for ("/" and the flat article "/:slug"), and they're the
// two routes the measured PageSpeed runs were against. Loading them
// eagerly (not lazy()) means Vite includes them in the main entry's
// static import graph, so the browser can start fetching/parsing this
// code immediately rather than only after a lazy chunk request — and,
// unlike lazy() chunks, Vite emits a <link rel="modulepreload"> for them
// in the initial HTML, which is also what makes a same-document bootstrap
// script tag line up with code that's already loading. Every other route
// stays lazy() exactly as before — this is deliberately not a general
// "stop code-splitting" change.
import HomePage from '../pages/HomePage'
import FlatSlugPage from '../pages/FlatSlugPage'
// Author profiles are also eager: a hard load of /authors/{slug} arrives
// with a server prerender and a one-shot data bootstrap, so the page can
// render its final UI on React's FIRST commit. As a lazy() route it would
// first suspend (Suspense swaps the prerender for <PageLoader /> while the
// chunk downloads), adding a visible blank-spinner frame. The page module
// itself is small (~4 kB gzip); see the commit message for measurements.
import AuthorProfilePage from '../pages/AuthorProfilePage'

// The account and Studio shells are never part of a public page's first
// paint: their pages are already lazy, so loading the layouts lazily too
// keeps Studio chrome (navigation config, notification bell) out of the
// public entry bundle. Both render inside the Suspense boundary below,
// exactly like their child pages.
const AccountLayout = lazy(() => import('../layouts/AccountLayout'))
const AdminLayout = lazy(() => import('../layouts/AdminLayout'))

const TopicsIndexPage = lazy(() => import('../pages/TopicsIndexPage'))
const TopicDetailPage = lazy(() => import('../pages/TopicDetailPage'))
const PeopleDirectoryPage = lazy(() => import('../pages/PeopleDirectoryPage'))
const PersonProfilePage = lazy(() => import('../pages/PersonProfilePage'))
const AuthorsIndexPage = lazy(() => import('../pages/AuthorsIndexPage'))
const SeriesIndexPage = lazy(() => import('../pages/SeriesIndexPage'))
const SeriesDetailPage = lazy(() => import('../pages/SeriesDetailPage'))
const JobsListingPage = lazy(() => import('../pages/JobsListingPage'))
const JobDetailPage = lazy(() => import('../pages/JobDetailPage'))
const OpportunitiesListingPage = lazy(() => import('../pages/OpportunitiesListingPage'))
const OpportunityDetailPage = lazy(() => import('../pages/OpportunityDetailPage'))
const EventsListingPage = lazy(() => import('../pages/EventsListingPage'))
const EventDetailPage = lazy(() => import('../pages/EventDetailPage'))
const ResourcesPage = lazy(() => import('../pages/ResourcesPage'))
const CareerHubPage = lazy(() => import('../pages/CareerHubPage'))
const ResourceDetailPage = lazy(() => import('../pages/ResourceDetailPage'))
const ResourceCheckoutCallbackPage = lazy(() => import('../pages/ResourceCheckoutCallbackPage'))
const OrganizationsIndexPage = lazy(() => import('../pages/OrganizationsIndexPage'))
const OrganizationDetailPage = lazy(() => import('../pages/OrganizationDetailPage'))
const DirectoryIndexPage = lazy(() => import('../pages/DirectoryIndexPage'))
const DirectoryProfilePage = lazy(() => import('../pages/DirectoryProfilePage'))
const DirectorySubmitPage = lazy(() => import('../pages/DirectorySubmitPage'))
const NewsletterPage = lazy(() => import('../pages/NewsletterPage'))
const NewsletterIssuePage = lazy(() => import('../pages/NewsletterIssuePage'))
const NewsletterUnsubscribePage = lazy(() => import('../pages/NewsletterUnsubscribePage'))
const PartnershipsPage = lazy(() => import('../pages/PartnershipsPage'))
const AdvertisePage = lazy(() => import('../pages/AdvertisePage'))
const AboutPage = lazy(() => import('../pages/AboutPage'))
const SearchPage = lazy(() => import('../pages/SearchPage'))
const LoginPage = lazy(() => import('../pages/LoginPage'))
const RegisterPage = lazy(() => import('../pages/RegisterPage'))
const ForgotPasswordPage = lazy(() => import('../pages/ForgotPasswordPage'))
const ResetPasswordPage = lazy(() => import('../pages/ResetPasswordPage'))
const ChangePasswordPage = lazy(() => import('../pages/ChangePasswordPage'))
const AccountPage = lazy(() => import('../pages/AccountPage'))
const AccountProfilePage = lazy(() => import('../pages/AccountProfilePage'))
const AccountSavedPage = lazy(() => import('../pages/AccountSavedPage'))
const AccountPurchasesPage = lazy(() => import('../pages/AccountPurchasesPage'))
const GuestCheckoutPage = lazy(() => import('../pages/GuestCheckoutPage'))
const CheckoutCompletePage = lazy(() => import('../pages/CheckoutCompletePage'))
const PurchaseAccessPage = lazy(() => import('../pages/PurchaseAccessPage'))
const RecoverPurchasesPage = lazy(() => import('../pages/RecoverPurchasesPage'))
const AccountEventsPage = lazy(() => import('../pages/AccountEventsPage'))
const AccountLearningPage = lazy(() => import('../pages/AccountLearningPage'))
const AccountCommunityPage = lazy(() => import('../pages/AccountCommunityPage'))
const AccountMembershipPage = lazy(() => import('../pages/AccountMembershipPage'))
const AccountSecurityPage = lazy(() => import('../pages/AccountSecurityPage'))
const CirclePage = lazy(() => import('../pages/CirclePage'))
const CircleCheckoutCallbackPage = lazy(() => import('../pages/CircleCheckoutCallbackPage'))
const SubmitStoryPage = lazy(() => import('../pages/SubmitStoryPage'))
const NominatePage = lazy(() => import('../pages/NominatePage'))
const MentorshipPage = lazy(() => import('../pages/MentorshipPage'))
const CommunityPage = lazy(() => import('../pages/CommunityPage'))
const LearningPage = lazy(() => import('../pages/LearningPage'))
const LearningProgramDetailPage = lazy(() => import('../pages/LearningProgramDetailPage'))
const LearningLessonPage = lazy(() => import('../pages/LearningLessonPage'))
const LearningPathsPage = lazy(() => import('../pages/LearningPathsPage'))
const LearningPathDetailPage = lazy(() => import('../pages/LearningPathDetailPage'))
const LifetimePage = lazy(() => import('../pages/LifetimePage'))
const CertificateVerifyPage = lazy(() => import('../pages/CertificateVerifyPage'))
const ShopPage = lazy(() => import('../pages/ShopPage'))
const ProductDetailPage = lazy(() => import('../pages/ProductDetailPage'))
const ContactPage = lazy(() => import('../pages/ContactPage'))
const LegalPage = lazy(() => import('../pages/LegalPage'))
// Static: several pages already import it, so it lives in the main bundle
// anyway (a lazy import here was ineffective).
import NotFoundPage from '../pages/NotFoundPage'

const AdminDashboard = lazy(() => import('../pages/admin/AdminDashboard'))
const AdminArticles = lazy(() => import('../pages/admin/AdminArticles'))
const AdminArticleEditor = lazy(() => import('../pages/admin/AdminArticleEditor'))
const AdminEditorialCalendar = lazy(() => import('../pages/admin/AdminEditorialCalendar'))
const AdminPeople = lazy(() => import('../pages/admin/AdminPeople'))
const AdminPersonEditor = lazy(() => import('../pages/admin/AdminPersonEditor'))
const AdminAuthors = lazy(() => import('../pages/admin/AdminAuthors'))
const AdminAuthorEditor = lazy(() => import('../pages/admin/AdminAuthorEditor'))
const AdminOrganizations = lazy(() => import('../pages/admin/AdminOrganizations'))
const AdminOrganizationEditor = lazy(() => import('../pages/admin/AdminOrganizationEditor'))
const AdminJobs = lazy(() => import('../pages/admin/AdminJobs'))
const AdminJobEditor = lazy(() => import('../pages/admin/AdminJobEditor'))
const AdminOpportunities = lazy(() => import('../pages/admin/AdminOpportunities'))
const AdminOpportunityEditor = lazy(() => import('../pages/admin/AdminOpportunityEditor'))
const AdminEvents = lazy(() => import('../pages/admin/AdminEvents'))
const AdminEventEditor = lazy(() => import('../pages/admin/AdminEventEditor'))
const AdminEventRegistrations = lazy(() => import('../pages/admin/AdminEventRegistrations'))
const AdminLearningPrograms = lazy(() => import('../pages/admin/AdminLearningPrograms'))
const AdminLearningProgramEditor = lazy(() => import('../pages/admin/AdminLearningProgramEditor'))
const AdminLearningImport = lazy(() => import('../pages/admin/AdminLearningImport'))
const AdminLearningEnrollments = lazy(() => import('../pages/admin/AdminLearningEnrollments'))
const AdminLearningSubmissions = lazy(() => import('../pages/admin/AdminLearningSubmissions'))
const AdminLearningCertificates = lazy(() => import('../pages/admin/AdminLearningCertificates'))
const AdminLearningReports = lazy(() => import('../pages/admin/AdminLearningReports'))
const AdminLearningPaths = lazy(() => import('../pages/admin/AdminLearningPaths'))
const AdminLearningPathEditor = lazy(() => import('../pages/admin/AdminLearningPathEditor'))
const AdminProducts = lazy(() => import('../pages/admin/AdminProducts'))
const AdminProductEditor = lazy(() => import('../pages/admin/AdminProductEditor'))
const AdminOrders = lazy(() => import('../pages/admin/AdminOrders'))
const AdminDigitalOrders = lazy(() => import('../pages/admin/AdminDigitalOrders'))
const AdminPartners = lazy(() => import('../pages/admin/AdminPartners'))
const AdminPartnerDetail = lazy(() => import('../pages/admin/AdminPartnerDetail'))
const AdminFinance = lazy(() => import('../pages/admin/AdminFinance'))
const AdminDiscounts = lazy(() => import('../pages/admin/AdminDiscounts'))
const AdminAffiliates = lazy(() => import('../pages/admin/AdminAffiliates'))
const AffiliateDashboardPage = lazy(() => import('../pages/affiliate/AffiliateDashboardPage'))
const AdminCheckoutSettings = lazy(() => import('../pages/admin/AdminCheckoutSettings'))
const AdminOrderDetail = lazy(() => import('../pages/admin/AdminOrderDetail'))
const AdminCirclePlans = lazy(() => import('../pages/admin/AdminCirclePlans'))
const AdminCirclePlanEditor = lazy(() => import('../pages/admin/AdminCirclePlanEditor'))
const AdminCircleMemberships = lazy(() => import('../pages/admin/AdminCircleMemberships'))
const AdminCircleMembershipDetail = lazy(() => import('../pages/admin/AdminCircleMembershipDetail'))
const AdminResources = lazy(() => import('../pages/admin/AdminResources'))
const AdminResourceEditor = lazy(() => import('../pages/admin/AdminResourceEditor'))
const AdminTopics = lazy(() => import('../pages/admin/AdminTopics'))
const AdminTopicEditor = lazy(() => import('../pages/admin/AdminTopicEditor'))
const AdminCategories = lazy(() => import('../pages/admin/AdminCategories'))
const AdminSeries = lazy(() => import('../pages/admin/AdminSeries'))
const AdminSeriesEditor = lazy(() => import('../pages/admin/AdminSeriesEditor'))
const AdminTags = lazy(() => import('../pages/admin/AdminTags'))
const AdminPages = lazy(() => import('../pages/admin/AdminPages'))
const AdminPageEditor = lazy(() => import('../pages/admin/AdminPageEditor'))
const AdminNewsletterOverview = lazy(() => import('../pages/admin/AdminNewsletterOverview'))
const AdminNewsletterIssues = lazy(() => import('../pages/admin/AdminNewsletterIssues'))
const AdminNewsletterEditor = lazy(() => import('../pages/admin/AdminNewsletterEditor'))
const AdminSubscribers = lazy(() => import('../pages/admin/AdminSubscribers'))
const AdminSubscriberDetail = lazy(() => import('../pages/admin/AdminSubscriberDetail'))
const AdminPartnerships = lazy(() => import('../pages/admin/AdminPartnerships'))
const AdminPartnershipDetail = lazy(() => import('../pages/admin/AdminPartnershipDetail'))
const AdminSponsors = lazy(() => import('../pages/admin/AdminSponsors'))
const AdminSponsorEditor = lazy(() => import('../pages/admin/AdminSponsorEditor'))
const AdminSponsorships = lazy(() => import('../pages/admin/AdminSponsorships'))
const AdminAdvertise = lazy(() => import('../pages/admin/AdminAdvertise'))
const AdminMembers = lazy(() => import('../pages/admin/AdminMembers'))
const AdminMemberDetail = lazy(() => import('../pages/admin/AdminMemberDetail'))
const AdminCommunityPage = lazy(() => import('../pages/admin/AdminCommunityPage'))
const AdminMentorshipOverview = lazy(() => import('../pages/admin/AdminMentorshipOverview'))
const AdminMentorshipPrograms = lazy(() => import('../pages/admin/AdminMentorshipPrograms'))
const AdminMentorshipProgramEditor = lazy(() => import('../pages/admin/AdminMentorshipProgramEditor'))
const AdminMentorshipApplications = lazy(() => import('../pages/admin/AdminMentorshipApplications'))
const AdminMentorshipApplicationDetail = lazy(() => import('../pages/admin/AdminMentorshipApplicationDetail'))
const AdminMentorshipMatches = lazy(() => import('../pages/admin/AdminMentorshipMatches'))
const AdminMentorshipMatchDetail = lazy(() => import('../pages/admin/AdminMentorshipMatchDetail'))
const AdminStorySubmissions = lazy(() => import('../pages/admin/AdminStorySubmissions'))
const AdminStorySubmissionDetail = lazy(() => import('../pages/admin/AdminStorySubmissionDetail'))
const AdminNominations = lazy(() => import('../pages/admin/AdminNominations'))
const AdminNominationDetail = lazy(() => import('../pages/admin/AdminNominationDetail'))
const AdminContactInquiries = lazy(() => import('../pages/admin/AdminContactInquiries'))
const AdminComments = lazy(() => import('../pages/admin/AdminComments'))
const CommentUnsubscribePage = lazy(() => import('../pages/CommentUnsubscribePage'))
const NewsletterConfirmPage = lazy(() => import('../pages/NewsletterConfirmPage'))
const VerifyEmailPage = lazy(() => import('../pages/VerifyEmailPage'))
const WomenHistoryPage = lazy(() => import('../pages/WomenHistoryPage'))
const AdminWomenHistory = lazy(() => import('../pages/admin/AdminWomenHistory'))
const AccountDeletionCancelPage = lazy(() => import('../pages/AccountDeletionCancelPage'))
const AccountPrivacyPage = lazy(() => import('../pages/AccountPrivacyPage'))
const PartnerDashboardPage = lazy(() => import('../pages/partner/PartnerDashboardPage'))
const PartnerPortalHome = lazy(() => import('../pages/partner/PartnerDashboardPage').then((m) => ({ default: m.PartnerPortalHome })))
const PartnerCourseEditorPage = lazy(() => import('../pages/partner/PartnerCourseEditorPage'))
const AdminPartnerReviews = lazy(() => import('../pages/admin/AdminPartnerReviews'))
const AdminPartnerReviewDetail = lazy(() => import('../pages/admin/AdminPartnerReviews').then((m) => ({ default: m.AdminPartnerReviewDetail })))
const AdminPrivacyRequests = lazy(() => import('../pages/admin/AdminPrivacyRequests'))
const AdminContactInquiryDetail = lazy(() => import('../pages/admin/AdminContactInquiryDetail'))
const AdminDirectoryListings = lazy(() => import('../pages/admin/AdminDirectoryListings'))
const AdminDirectoryListingDetail = lazy(() => import('../pages/admin/AdminDirectoryListingDetail'))
const AdminDirectorySubmissions = lazy(() => import('../pages/admin/AdminDirectorySubmissions'))
const AdminDirectorySubmissionDetail = lazy(() => import('../pages/admin/AdminDirectorySubmissionDetail'))
const AdminDirectoryCategories = lazy(() => import('../pages/admin/AdminDirectoryCategories'))
const AdminHomepageBuilder = lazy(() => import('../pages/admin/AdminHomepageBuilder'))
const AdminNavigation = lazy(() => import('../pages/admin/AdminNavigation'))
const AdminFooter = lazy(() => import('../pages/admin/AdminFooter'))
const AdminGenericList = lazy(() => import('../pages/admin/AdminGenericList'))
const AdminMediaLibrary = lazy(() => import('../pages/admin/AdminMediaLibrary'))
const AdminUsers = lazy(() => import('../pages/admin/AdminUsers'))
const AdminUserDetail = lazy(() => import('../pages/admin/AdminUserDetail'))
const AdminRoles = lazy(() => import('../pages/admin/AdminRoles'))
const AdminSettings = lazy(() => import('../pages/admin/AdminSettings'))
const AdminAnalytics = lazy(() => import('../pages/admin/AdminAnalytics'))
const AdminAuditLog = lazy(() => import('../pages/admin/AdminAuditLog'))
const AdminNotifications = lazy(() => import('../pages/admin/AdminNotifications'))

function ArticleLegacyRedirect() {
  const { slug } = useParams()
  return <Navigate to={`/${slug}`} replace />
}

export default function AppRoutes() {
  // The server's first paint stands in for loaders only on the hard-loaded
  // URL; the first client navigation retires it for good.
  const location = useLocation()
  const firstKey = useRef(location.key)
  useEffect(() => {
    if (location.key !== firstKey.current) releaseFirstPaintSnapshot()
  }, [location.key])

  return (
    <Suspense fallback={<PageLoader asRoot />}>
      <Routes>
        {/* Standalone — deliberately NOT inside PublicLayout. The raw
            password-reset token lives in this route's URL fragment; see
            ResetPasswordPage.jsx for why it must never pass through
            PublicLayout's analytics/acquisition-tracking route-change
            effect. */}
        <Route path="/reset-password" element={<ResetPasswordPage />} />

        <Route element={<PublicLayout />}>
          <Route path="/" element={<HomePage />} />

          <Route path="/topics" element={<TopicsIndexPage />} />
          <Route path="/topics/:slug" element={<TopicDetailPage />} />

          <Route path="/people" element={<PeopleDirectoryPage />} />
          <Route path="/people/:slug" element={<PersonProfilePage />} />

          <Route path="/authors" element={<AuthorsIndexPage />} />
          <Route path="/authors/:slug" element={<AuthorProfilePage />} />

          <Route path="/series" element={<SeriesIndexPage />} />
          <Route path="/series/:slug" element={<SeriesDetailPage />} />

          <Route path="/jobs" element={<JobsListingPage />} />
          <Route path="/jobs/:slug" element={<JobDetailPage />} />

          <Route path="/opportunities" element={<OpportunitiesListingPage />} />
          <Route path="/opportunities/:slug" element={<OpportunityDetailPage />} />

          <Route path="/events" element={<EventsListingPage />} />
          <Route path="/events/:slug" element={<EventDetailPage />} />

          <Route path="/career-hub" element={<CareerHubPage />} />
          <Route path="/resources" element={<ResourcesPage />} />
          <Route path="/resources/checkout/callback" element={<ResourceCheckoutCallbackPage />} />
          <Route path="/checkout/resources/:slug" element={<GuestCheckoutPage />} />
          <Route path="/checkout/courses/:slug" element={<GuestCheckoutPage kind="course" />} />
          <Route path="/checkout/bundles/:slug" element={<GuestCheckoutPage kind="bundle" />} />
          <Route path="/checkout/complete" element={<CheckoutCompletePage />} />
          <Route path="/purchases/access" element={<PurchaseAccessPage />} />
          <Route path="/recover-purchases" element={<RecoverPurchasesPage />} />
          <Route path="/resources/:slug" element={<ResourceDetailPage />} />

          <Route path="/organizations" element={<OrganizationsIndexPage />} />
          <Route path="/organizations/:slug" element={<OrganizationDetailPage />} />

          <Route path="/directory" element={<DirectoryIndexPage />} />
          <Route path="/directory/submit" element={<DirectorySubmitPage />} />
          <Route path="/directory/:slug" element={<DirectoryProfilePage />} />

          <Route path="/newsletter" element={<NewsletterPage />} />
          <Route path="/newsletter/unsubscribe/:token" element={<NewsletterUnsubscribePage />} />
          <Route path="/comments/unsubscribe/:token" element={<CommentUnsubscribePage />} />
          <Route path="/newsletter/confirm/:token" element={<NewsletterConfirmPage />} />
          <Route path="/account/deletion/cancel/:token" element={<AccountDeletionCancelPage />} />
          <Route path="/newsletter/:slug" element={<NewsletterIssuePage />} />
          <Route path="/partnerships" element={<PartnershipsPage />} />
          <Route path="/advertise" element={<AdvertisePage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/contact" element={<ContactPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/women-who-shaped-history" element={<WomenHistoryPage />} />
          <Route path="/verify-email/:token" element={<VerifyEmailPage />} />
          {/* /forgot-password carries no secret, so it stays inside the
              normal public/analytics tree. /reset-password DOES carry one
              (the raw token, in the URL fragment) and is registered as its
              own standalone route below, outside PublicLayout entirely —
              see ResetPasswordPage.jsx's own comment. */}
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/change-password" element={<ChangePasswordPage />} />
          <Route path="/account" element={<AccountLayout />}>
            <Route index element={<AccountPage />} />
            <Route path="profile" element={<AccountProfilePage />} />
            <Route path="saved" element={<AccountSavedPage />} />
            <Route path="purchases" element={<AccountPurchasesPage />} />
            <Route path="events" element={<AccountEventsPage />} />
            <Route path="learning" element={<AccountLearningPage />} />
            <Route path="community" element={<AccountCommunityPage />} />
            <Route path="membership" element={<AccountMembershipPage />} />
            <Route path="security" element={<AccountSecurityPage />} />
            <Route path="privacy" element={<AccountPrivacyPage />} />
            <Route path="affiliate" element={<AffiliateDashboardPage />} />
            <Route path="partner" element={<PartnerPortalHome />} />
            <Route path="partner/:partnerId" element={<PartnerDashboardPage />} />
            <Route path="partner/:partnerId/courses/:programId" element={<PartnerCourseEditorPage />} />
          </Route>
          <Route path="/submit" element={<SubmitStoryPage />} />
          <Route path="/nominate" element={<NominatePage />} />
          <Route path="/mentorship" element={<MentorshipPage />} />
          <Route path="/community" element={<CommunityPage />} />
          <Route path="/circle" element={<CirclePage />} />
          <Route path="/circle/checkout/callback" element={<CircleCheckoutCallbackPage />} />
          <Route path="/learning" element={<LearningPage />} />
          <Route path="/learning/paths" element={<LearningPathsPage />} />
          <Route path="/learning/paths/:slug" element={<LearningPathDetailPage />} />
          <Route path="/learning/:slug" element={<LearningProgramDetailPage />} />
          <Route path="/learning/:slug/lessons/:lessonId" element={<LearningLessonPage />} />
          <Route path="/lifetime" element={<LifetimePage />} />
          <Route path="/certificates/verify/:publicId" element={<CertificateVerifyPage />} />
          <Route path="/shop" element={<ShopPage />} />
          <Route path="/shop/:slug" element={<ProductDetailPage />} />

          <Route path="/privacy" element={<LegalPage docKey="privacy" />} />
          <Route path="/terms" element={<LegalPage docKey="terms" />} />
          <Route path="/cookies" element={<LegalPage docKey="cookies" />} />
          <Route path="/editorial-policy" element={<LegalPage docKey="editorial-policy" />} />

          {/* Legacy nested article URLs redirect permanently to the flat URL. */}
          <Route path="/articles/:slug" element={<ArticleLegacyRedirect />} />

          {/* Flat public article URL — ranks below every static route above. */}
          <Route path="/:slug" element={<FlatSlugPage />} />

          <Route path="*" element={<NotFoundPage />} />
        </Route>

        <Route path="/admin" element={<AdminLayout />}>
          <Route index element={<AdminDashboard />} />
          <Route path="articles" element={<AdminArticles />} />
          <Route path="articles/new" element={<AdminArticleEditor />} />
          <Route path="articles/:id" element={<AdminArticleEditor />} />
          <Route path="editorial-calendar" element={<AdminEditorialCalendar />} />
          <Route path="women-who-shaped-history" element={<AdminWomenHistory />} />
          <Route path="homepage" element={<AdminHomepageBuilder />} />
          <Route path="navigation" element={<AdminNavigation />} />
          <Route path="footer" element={<AdminFooter />} />
          <Route path="people" element={<AdminPeople />} />
          <Route path="people/new" element={<AdminPersonEditor />} />
          <Route path="people/:id" element={<AdminPersonEditor />} />
          <Route path="authors" element={<AdminAuthors />} />
          <Route path="authors/new" element={<AdminAuthorEditor />} />
          <Route path="authors/:id" element={<AdminAuthorEditor />} />
          <Route path="organizations" element={<AdminOrganizations />} />
          <Route path="organizations/new" element={<AdminOrganizationEditor />} />
          <Route path="organizations/:id" element={<AdminOrganizationEditor />} />
          <Route path="jobs" element={<AdminJobs />} />
          <Route path="jobs/new" element={<AdminJobEditor />} />
          <Route path="jobs/:id" element={<AdminJobEditor />} />
          <Route path="opportunities" element={<AdminOpportunities />} />
          <Route path="opportunities/new" element={<AdminOpportunityEditor />} />
          <Route path="opportunities/:id" element={<AdminOpportunityEditor />} />
          <Route path="events" element={<AdminEvents />} />
          <Route path="events/new" element={<AdminEventEditor />} />
          <Route path="events/:id" element={<AdminEventEditor />} />
          <Route path="events/:id/registrations" element={<AdminEventRegistrations />} />
          <Route path="learning" element={<AdminLearningPrograms />} />
          <Route path="learning/new" element={<AdminLearningProgramEditor />} />
          <Route path="learning/import" element={<AdminLearningImport />} />
          <Route path="learning/certificates" element={<AdminLearningCertificates />} />
          <Route path="learning/reports" element={<AdminLearningReports />} />
          <Route path="learning/paths" element={<AdminLearningPaths />} />
          <Route path="learning/paths/new" element={<AdminLearningPathEditor />} />
          <Route path="learning/paths/:id" element={<AdminLearningPathEditor />} />
          <Route path="learning/:id" element={<AdminLearningProgramEditor />} />
          <Route path="learning/:id/enrollments" element={<AdminLearningEnrollments />} />
          <Route path="learning/:id/submissions" element={<AdminLearningSubmissions />} />
          <Route path="products" element={<AdminProducts />} />
          <Route path="products/new" element={<AdminProductEditor />} />
          <Route path="products/:id" element={<AdminProductEditor />} />
          <Route path="orders" element={<AdminOrders />} />
          <Route path="digital-orders" element={<AdminDigitalOrders />} />
          <Route path="partners" element={<AdminPartners />} />
          <Route path="partners/:id" element={<AdminPartnerDetail />} />
          <Route path="partner-reviews" element={<AdminPartnerReviews />} />
          <Route path="partner-reviews/:id" element={<AdminPartnerReviewDetail />} />
          <Route path="finance" element={<AdminFinance />} />
          <Route path="discounts" element={<AdminDiscounts />} />
          <Route path="affiliates" element={<AdminAffiliates />} />
          <Route path="checkout-settings" element={<AdminCheckoutSettings />} />
          <Route path="orders/:uuid" element={<AdminOrderDetail />} />
          <Route path="circle/plans" element={<AdminCirclePlans />} />
          <Route path="circle/plans/new" element={<AdminCirclePlanEditor />} />
          <Route path="circle/plans/:id" element={<AdminCirclePlanEditor />} />
          <Route path="circle/memberships" element={<AdminCircleMemberships />} />
          <Route path="circle/memberships/new" element={<AdminCircleMembershipDetail />} />
          <Route path="circle/memberships/:id" element={<AdminCircleMembershipDetail />} />
          <Route path="resources" element={<AdminResources />} />
          <Route path="resources/new" element={<AdminResourceEditor />} />
          <Route path="resources/:id" element={<AdminResourceEditor />} />
          <Route path="taxonomy/topics" element={<AdminTopics />} />
          <Route path="taxonomy/topics/new" element={<AdminTopicEditor />} />
          <Route path="taxonomy/topics/:id" element={<AdminTopicEditor />} />
          <Route path="taxonomy/categories" element={<AdminCategories />} />
          <Route path="taxonomy/series" element={<AdminSeries />} />
          <Route path="taxonomy/series/new" element={<AdminSeriesEditor />} />
          <Route path="taxonomy/series/:id" element={<AdminSeriesEditor />} />
          <Route path="taxonomy/tags" element={<AdminTags />} />
          <Route path="pages" element={<AdminPages />} />
          <Route path="pages/new" element={<AdminPageEditor />} />
          <Route path="pages/:id" element={<AdminPageEditor />} />
          <Route path="newsletter" element={<AdminNewsletterOverview />} />
          <Route path="newsletter/issues" element={<AdminNewsletterIssues />} />
          <Route path="newsletter/issues/new" element={<AdminNewsletterEditor />} />
          <Route path="newsletter/issues/:slug" element={<AdminNewsletterEditor />} />
          <Route path="newsletter/subscribers" element={<AdminSubscribers />} />
          <Route path="newsletter/subscribers/:id" element={<AdminSubscriberDetail />} />
          <Route path="members" element={<AdminMembers />} />
          <Route path="members/:id" element={<AdminMemberDetail />} />
          <Route path="community-page" element={<AdminCommunityPage />} />
          <Route path="mentorship" element={<AdminMentorshipOverview />} />
          <Route path="mentorship/programs" element={<AdminMentorshipPrograms />} />
          <Route path="mentorship/programs/new" element={<AdminMentorshipProgramEditor />} />
          <Route path="mentorship/programs/:id" element={<AdminMentorshipProgramEditor />} />
          <Route path="mentorship/applications" element={<AdminMentorshipApplications />} />
          <Route path="mentorship/applications/:id" element={<AdminMentorshipApplicationDetail />} />
          <Route path="mentorship/mentors" element={<AdminMentorshipApplications defaultRole="mentor" />} />
          <Route path="mentorship/mentees" element={<AdminMentorshipApplications defaultRole="mentee" />} />
          <Route path="mentorship/matches" element={<AdminMentorshipMatches />} />
          <Route path="mentorship/matches/:id" element={<AdminMentorshipMatchDetail />} />
          <Route path="submissions" element={<AdminStorySubmissions />} />
          <Route path="submissions/:id" element={<AdminStorySubmissionDetail />} />
          <Route path="nominations" element={<AdminNominations />} />
          <Route path="nominations/:id" element={<AdminNominationDetail />} />
          <Route path="contact" element={<AdminContactInquiries />} />
          <Route path="comments" element={<AdminComments />} />
          <Route path="privacy-requests" element={<AdminPrivacyRequests />} />
          <Route path="contact/:id" element={<AdminContactInquiryDetail />} />
          <Route path="directory/listings" element={<AdminDirectoryListings />} />
          <Route path="directory/listings/:id" element={<AdminDirectoryListingDetail />} />
          <Route path="directory/submissions" element={<AdminDirectorySubmissions />} />
          <Route path="directory/submissions/:id" element={<AdminDirectorySubmissionDetail />} />
          <Route path="directory/categories" element={<AdminDirectoryCategories />} />
          <Route path="partnerships" element={<AdminPartnerships />} />
          <Route path="partnerships/:id" element={<AdminPartnershipDetail />} />
          <Route path="sponsors" element={<AdminSponsors />} />
          <Route path="sponsors/new" element={<AdminSponsorEditor />} />
          <Route path="sponsors/:id" element={<AdminSponsorEditor />} />
          <Route path="sponsorships" element={<AdminSponsorships />} />
          <Route path="advertising" element={<AdminAdvertise />} />
          <Route path="media" element={<AdminMediaLibrary />} />
          <Route path="seo" element={<AdminGenericList section="seo" />} />
          <Route path="analytics" element={<AdminAnalytics />} />
          <Route path="users" element={<AdminUsers />} />
          <Route path="users/new" element={<AdminUserDetail />} />
          <Route path="users/:id" element={<AdminUserDetail />} />
          <Route path="roles" element={<AdminRoles />} />
          <Route path="audit" element={<AdminAuditLog />} />
          <Route path="notifications" element={<AdminNotifications />} />
          <Route path="settings" element={<AdminSettings />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
