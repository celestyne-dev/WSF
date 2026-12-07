# Sponsored learning (Batch D6b)

This describes how a sponsor is acknowledged on a WSF course or learning path, what a sponsorship can and cannot do, and the aggregate report staff can share. It reuses the existing **Sponsor** campaign records (Studio > Partnerships > Sponsors). The one new table is `program_sponsorships`.

General website sponsorship (Sponsor placements on the homepage and articles) is unchanged and separate.

## 1. What a sponsorship is

A programme sponsorship links one Sponsor campaign to **one learning programme** or **one learning path**. The Sponsor record itself is the campaign or initiative, and a campaign can sponsor several courses or paths.

| Field | Notes |
|---|---|
| Sponsor | an existing Sponsor campaign; its organisation is the sponsor |
| Sponsored | a programme or a learning path |
| Reference | the signed sponsorship agreement's reference. **No amount or obligation is stored** |
| Status | `draft` → `active` → `ended`, or `withdrawn` |
| Arrangement | see §2 |
| Public wording | `Sponsored by`, `Supported by` or `Developed in partnership with` (see §3) |
| Approved acknowledgement | optional text, shown publicly |
| Approved disclosure | required before activation, shown publicly |
| Logo | optional; defaults to the Sponsor's logo, then the organisation's logo |
| Start and end dates | optional |
| Terms summary, access arrangement | internal; never public, never in reports |
| Linked discount code | subsidised access only (§4) |
| Reporting permitted | whether the agreement allows sharing the aggregate report with the sponsor |

## 2. Arrangements

| Arrangement | What it means on the platform |
|---|---|
| `full_access` | The course is **already free** on WSF and the sponsor is acknowledged for it. Activation is refused for a paid course: sponsorship never makes a paid course free. A course's access stays a course setting. |
| `subsidised_access` | Learners pay less through an existing **D5 discount code** that finance staff link (§4). |
| `content_development` | The sponsor funded the development of the content. |
| `campaign` | The course is part of a sponsored campaign or initiative. |
| `professional_development` | A sponsored professional development initiative. |

None of these changes, automatically or otherwise:
- a price;
- access;
- Circle or Lifetime eligibility;
- certificates;
- partner settlements.

A sponsorship creates **no financial record** (no sale, commission or settlement).

Scholarship or seat allocation is **not built**. A limited number of sponsored places can be modelled safely with the linked discount code's existing total-use limit, per-customer limit and account list. Anything beyond that needs owner rules (O37).

## 3. Public presentation and editorial independence

- **Where it shows.** A sponsorship is shown only while it is **live**:
  - it is active;
  - today is within its dates;
  - its Sponsor campaign is active.
- **Locations:**
  - **Programme page:** a separate "Sponsorship" box under the title, with the logo, the wording, the sponsor's name (linked with `rel="sponsored noopener noreferrer"` when the Sponsor has a URL), the approved acknowledgement and the approved disclosure.
  - **Learning listing card:** one line, for example "Supported by Fictional Foundation".
  - **Learning path page:** the same box as the programme page, for path sponsorships.
- **Wording.** The wording must match the arrangement. "Developed in partnership with" is allowed only for content development. The sponsor is never described as author, endorser or accreditor. Nothing is composed automatically: the only text shown is the text staff approved.
- **What a sponsor never gets.** A sponsor gets no login and no role. It cannot:
  - publish;
  - approve content;
  - change assessments;
  - see learner data;
  - issue certificates;
  - administer learning.

  A test confirms the sponsorship grants nobody a role.
- **Kept apart from pricing.** The sponsorship box sits apart from price and access information, so it is distinguishable from WSF's own recommendations.

## 4. Subsidised access (linked discount code)

Finance staff (`finance.manage`) can link an existing discount code to a `subsidised_access` sponsorship. Five rules apply:

1. **Scope.** The code must be limited to the sponsored courses, with scope "selected" and only those courses as targets. A code covering every item is refused.
2. **When it works.** Once linked, the code works **only while a linked sponsorship is live** and the `sponsoredDiscounts` activation flag is on. That flag is off by default. The check runs at checkout in the D5 discount validation, under the code lock, alongside every other D5 rule.
3. **Before activation and after the end.** A linked code is refused before the sponsorship is activated, and refused again once it ends or expires. This prevents new unauthorised subsidised access.
4. **Past purchases.** Purchases already made keep their price, discount snapshot and access.
5. **Partner courses** can't be discounted (O32), so they can't receive subsidised access.

## 5. Expiry and ending

- **When it disappears.** A sponsorship stops showing the day after its end date, when staff end or withdraw it (a reason is required), or when its Sponsor campaign is paused, completed or archived.
- **What doesn't change.** The course stays published and on sale. Learners' enrolments, progress, completions, certificates and purchases are untouched.
- **What is kept.** The record and its report are kept. An activated sponsorship can't be deleted. Its approved details can't be edited; only the end date and the reporting permission can still change. A sponsor or learning path with a sponsorship record can't be deleted either; archive it instead.
- **No "previously supported by" line.** After the end, nothing about the sponsorship is shown (O36).

## 6. Aggregate report

Studio shows a report for every non-draft sponsorship. It covers enrolments that **started within the sponsorship period**, per programme and in total:
- enrolled;
- completed;
- in progress;
- active in the period;
- completion rate;
- uses of the linked code.

Safeguards:
- **No learner rows.** There are no names, emails or contact details.
- **Small groups are withheld.** Any count from 1 to 4 is shown as "fewer than 5", and a rate is given only for 5 or more enrolments. The threshold is `SMALL_GROUP = 5`, the same as partner reports.
- **No unrelated figures.** There are no prices, revenue, partner agreement terms or other WSF transactions.
- **History is kept.** The report stays available after the sponsorship ends, for the original period.
- **Sharing.** The report shows whether the agreement allows sharing it with the sponsor. Staff share it outside the platform; the sponsor has no portal.

## 7. Studio (`/admin/sponsorships`)

| Action | Permission |
|---|---|
| list, create, edit draft, activate, end, withdraw, delete draft, report | `partnerships.manage` |
| link a discount code | `partnerships.manage` + `finance.manage` |

Activation is refused, with the reasons listed, unless all of the following hold:
- a reference is entered;
- the disclosure is entered;
- the wording fits the arrangement;
- the sponsor isn't archived;
- the end date hasn't passed;
- a path has at least one course;
- a full-access sponsorship covers free courses only;
- the logo is an image from WSF's media or the sponsor's own organisation;
- any linked code is restricted to the sponsored courses.

## 8. API

- **Public:** `GET /api/v1/learning/<slug>` adds `sponsorships[]`; `GET /api/v1/learning` cards add `sponsorship`; `GET /api/v1/learning-paths/<slug>` adds `sponsorships[]`. Each item holds the label, sponsor name, sponsor URL, logo, acknowledgement and disclosure only.
- **Admin:** `/api/v1/admin/sponsorships` (GET, POST), `/<id>` (GET, PATCH, DELETE draft), `/<id>/status`, `/<id>/report`.

## 9. Data, privacy and migration

- **Account deletion.** `created_by_id` and `activated_by_id` are detached (SET NULL) when the account is deleted. The sponsorship stores no learner data.
- **Migration** `d6b3d5f7a9c1_program_sponsorships` (down-revision `d6a2c4e6f8b0`):
  - additive: one table with check constraints (status, arrangement, wording, exactly one target, dates);
  - foreign keys: RESTRICT to sponsors, programmes and paths; SET NULL for the logo, code and staff columns;
  - the downgrade refuses while any non-draft sponsorship exists.

## 10. Before activation (owner)

1. Sign each sponsorship agreement (O12a). Its terms stay outside the platform; only the reference is entered.
2. Approve each acknowledgement and disclosure text.
3. For subsidised access:
   - finance creates the limited discount code (D5);
   - links it;
   - turns on `discountCodes` and `sponsoredDiscounts`.
4. Confirm O36 (display after the end) and O37 (sponsored places).

## 11. Known limitations

- **Targets.** Sponsorships attach to a programme or a path. A campaign without a learning target is represented by the Sponsor record itself, as before.
- **No seat management** beyond the discount code's own limits (O37).
- **Report period.** The report counts enrolments by start date within the period. It doesn't tell apart learners who used the sponsored code from others, except through the code's use count.
- **Path pages only.** A path sponsorship is shown on the path page, not repeated on each course page.
