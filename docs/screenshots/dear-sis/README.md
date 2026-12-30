# Dear Sis, screenshots (local test fixture)

> **The posters in these images are TEST FIXTURES, not original Women Shaping Futures artwork.** Each one is labelled "TEST FIXTURE: Not original WSF artwork" and "PLACEHOLDER POSTER". The three original posters are not in this repository; editors upload them in Studio before publishing (see `docs/DEAR_SIS_EDITORIAL_SERIES.md`, section 4).

Captured on 30 December 2026 from the build of commit `621f00fb1a2001150bd1abbe3299d46a0459621e` (frontend bundle `index-B6wgraj-.js`), served locally with the same split as the nginx config: built files from `dist`, everything else through Flask. Chromium, 2× scale; desktop 1440×900, mobile 390×844.

## Set-up
- **Content:** a local database only, holding the repository's demo data. `flask dear-sis-drafts --author-slug amara-otieno` was run locally with `--apply`.
- **Posters:** test posters (1080×1350, 4:5) were uploaded through the media service. Each was chosen in its article's poster block **through the Studio editor** (Change image, media library, Save).
- **Published locally:** "How to Rebuild Your Life After a Difficult Year" and "How to Believe in Your Potential" passed the real publish checks and were published locally, together with the series and the topics they use.
- **Left as a draft:** "To the Woman Fighting Battles No One Sees", to show the unpublished preview.
- **Homepage:** a Series Feature module (soft blush, eyebrow "New series", featured pick "Believe in Your Potential") placed above Latest Stories.
- **Before each shot:** the cookie banner was answered ("Reject all") and the site's newsletter pop-up closed with its own close button.

Nothing here touched production.

| Screen | Desktop | Mobile |
|---|---|---|
| Series landing page (`/series/dear-sis`, full page) | `series-landing-desktop.png` | `series-landing-mobile.png` |
| Homepage Dear Sis section | `home-dear-sis-section-desktop.png` | `home-dear-sis-section-mobile.png` |
| Published article, poster block in the body (4:5, uncropped) | `article-poster-desktop.png` | `article-poster-mobile.png` |
| Unpublished article, editor preview (poster placeholder; `noindex, nofollow`) | `unpublished-preview-desktop.png` | `unpublished-preview-mobile.png` |

**Automated checks in the same run: 38/38 passed.** Details are in `docs/DEAR_SIS_EDITORIAL_SERIES.md`, section 7.

These files are review material and can be removed before merge if the team prefers not to keep them in the repository.
