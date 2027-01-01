# Dear Sis, editorial series and Life Beyond Work coverage

Branch: `claude/eloquent-mendel-b4cuif`. **Nothing here has been deployed.** No content has been published, and no production data has been touched.

## 1. Phase A: audit of the existing platform

| Area | What already exists (verified in code) | Gap found |
|---|---|---|
| **Series** | `Series` model (`models/taxonomy.py`): name, subtitle, description, cover media, SEO JSON, status draft/published/archived, editorial body (`content`), sources, featured "Start here" article. Studio editor at `/admin/taxonomy/series`. Public `/series` and `/series/:slug`. `Article.series_id`. | The archive had no pagination (first page only), no topic filters, and no related-coverage links. An empty published series was indexed and listed in the sitemap. |
| **Topics** | `Topic` model with SEO, hero image, disclaimer (shown on every tagged article), editorial body, related topics, hub curation. `article_topics` many-to-many. Topic hubs also list learning, resources and opportunities. | None structurally. The demo seed already ships **Personal Growth** (`personal-growth`) and **Money** (`money`), so production may already have equivalents. New topics must be matched first, not duplicated. |
| **Articles** | Draft → in review → approved → scheduled/published workflow; publish permission; revisions; flat URLs `/{slug}`; SEO title, description, canonical, robots and social image; author and co-authors; related articles, people and organizations; AI-involvement governance (an unreviewed AI draft cannot be published); alt text required on publish. Editor preview opens `/{slug}`, which only signed-in editors can see for a draft. | Preview pages carried the article's normal robots value. A scheduled article went live through the scheduler **without** the publish checks. There was no way to reserve a poster slot in a draft. |
| **Media** | Media library, uploads, generated WebP variants that keep the source aspect ratio, `MediaImage` with srcset, lazy loading and width/height. Image blocks reference media by id and variants; there is no base64 in records. Delete protection when media is referenced. | The article image block **forced every image into a 3:2 `object-cover` frame**, cropping a 4:5 poster top and bottom. Article cards crop to 3:2 too. |
| **Homepage Builder** | `series_feature` module: pick a series and the number of stories; enable/disable; heading/subheading fields; server-resolved first paint; de-duplication so a story never appears twice on the homepage. | The module ignored its subheading (it always used the series description), had a fixed "Series" eyebrow and a fixed background, offered no featured-story picks, and showed no heading when its heading was left blank. |
| **Navigation** | Header and footer menus are CMS-managed (`menus`/`menu_items`, Studio → Navigation), including topic and series destinations. | None. No code change is needed. See section 6. |
| **SEO** | Server-rendered meta per entity (`spa_shell.py`), BreadcrumbList for series, Article JSON-LD, sitemap with per-type visibility rules, noindex for admin and auth pages, a reserved-slug guard and redirects. | Only the empty-series indexing and the preview robots value above. |

**Conclusion:** Dear Sis is a normal `Series`, the new subjects are normal `Topic`s, and posters are normal media. **No migration and no second article system were needed.** One article appears in its topic hubs, the series archive, related-content widgets and the homepage from a single record.

## 2. Phase B/C: what changed (smallest safe set)

Backend
- `api/v1/taxonomy.py`: `GET /series/<slug>` now also returns `topics`, the published topics carried by the series' published stories, with counts. These drive the filters and related links; a draft topic never becomes a filter.
- `services/series_archive.py` (new), `services/sitemap.py`, `services/spa_shell.py`: a published series with no published story and no editorial body is left out of the sitemap and defaults to `noindex, follow` until its first story is published. An editor's own `seo.robots` still wins. Topic indexing is **unchanged**, because topic hubs also list other content and existing rankings must not move.
- `services/content_blocks.py`: image blocks may carry `posterPlaceholder`, a short key that is sanitized.
- `api/v1/articles.py` and `services/articles_workflow.py`:
  - Publishing, and saving an already-published article, is refused while a poster placeholder has no image.
  - **Scheduling now runs the same publish checks**, which closes the pre-existing gap where a scheduled article skipped them.
  - The scheduler refuses a placeholder that has no image and reports it as failed.
- `services/homepage_editorial.py` and `services/homepage.py`: the `series_feature` module accepts optional featured stories (`articleSlugs`), shown first. Only published stories of that series count, and the newest stories fill the rest. Studio warns when a pick is unpublished or outside the series.
- `services/dear_sis.py`, `data/dear_sis_drafts.py`, `cli.py`: the `flask dear-sis-drafts` command (below).

Frontend
- `components/article/ArticleContent.jsx`: portrait and square images (ratio ≤ 1.05) render whole at their own ratio (`object-contain`, max 28rem wide), and landscape images keep the existing 3:2 layout. A dashed "Poster placeholder" frame appears only in an editor's draft preview.
- `components/cards/ArticleCard.jsx`: an opt-in `posterAware` flag shows a portrait or square hero whole, in a 4:5 frame on blush (`object-contain`). It works on the grid card (series archives and the homepage Series section) and on the horizontal card (the series "Start here" story only). A landscape image, or one whose dimensions are unknown, keeps the ordinary crop (3:2 grid, square horizontal thumbnail), so nothing is ever stretched. Every other card is unchanged.
- `pages/SeriesDetailPage.jsx`:
  - `?page=` pagination using the existing `Pagination` component.
  - Topic filter chips, shown only when there are two or more topics (`?topic=`).
  - The "Start here" featured story on a blush panel; a portrait poster is shown whole at 4:5, a landscape photo keeps the square thumbnail.
  - An "Explore related coverage" list of topic links.
  - An italic serif subtitle.
  - `noindex` for an empty archive.
  - One H1, then H2 sections.
- `components/home/SeriesFeatureModule.jsx` and `components/cms/HomepageModuleFields.jsx`: Studio fields for the eyebrow, background (warm cream or soft blush), archive link label and featured stories. The subheading is the introduction, and the heading falls back to the series name.
- `pages/ArticlePage.jsx`: any non-published article (an editor preview) is `noindex, nofollow`.
- `utils/mediaAspect.js` and `utils/editorialPicks.js`: small pure helpers.

Docs: this file and `docs/editorial/DEAR_SIS_CONTENT_BRIEFS.md` (the ten briefs).

## 3. The `flask dear-sis-drafts` command

```
flask --app run:app dear-sis-drafts --author-slug <existing-author-slug>          # dry run, writes nothing
flask --app run:app dear-sis-drafts --author-slug <existing-author-slug> --apply  # writes drafts
```

What it does:
- **Topics:** each proposed topic is matched to an existing one by slug, alias slug or name. For example, `personal-growth` or "Personal Growth" covers *Personal Growth & Wellbeing*, and `money` covers *Money & Financial Independence*. A matched topic is reused and **never renamed or republished**. Only topics with no match are created, **as drafts**.
- **Series:** `dear-sis` is reused if it exists, otherwise created as a **draft** with the name "Dear Sis,", the subtitle "Words for the woman becoming, rebuilding, healing and finding her way." and SEO text.
- **Articles:** creates three **drafts**:
  - `/rebuild-your-life-after-a-difficult-year`
  - `/fighting-battles-no-one-sees`
  - `/believe-in-your-potential`

  Each draft gets:
  - an excerpt, a subtitle, an SEO title and description, a reading time and its series and topics;
  - H2/H3 sections, practical lists, reflection exercises and a pull quote;
  - a crisis and support signpost where relevant, and internal links;
  - one **poster placeholder** carrying descriptive alt text and a caption. The seasonal context is kept for the Christmas poster.

  The drafts are marked *AI-generated, human review required*, so the existing workflow refuses to publish them until an editor confirms review.
- **Never:** it never publishes, never overwrites an existing article (a taken slug, page, reserved route or redirect is skipped and reported) and never touches existing redirects. It is safe to run again.

Verified locally against the demo data: it reused `personal-growth` and `money`, created the other four topics as drafts, and created the series and three drafts.

**Poster files:** the three original posters are **not in this repository or environment**, so none were imported. Each draft holds a clearly marked placeholder instead. The browser check used locally generated "TEST POSTER" images that were never committed.

## 4. Manual CMS steps after deployment (in order)

1. On the server, run the dry run, read the topic matches, then run it with `--apply` (section 8).
2. **Upload the three original posters** to the Media library once each. Use the originals, not crops; 4:5 is supported. Add alt text that reads the poster's words in full.
3. In each draft, open the poster image block and choose the uploaded poster. The same media item can also be set as the article's **hero image**, without a duplicate file, so cards show the poster. Optionally add a 1200×630 social image under SEO; otherwise social networks crop the portrait.
4. Edit every draft fully:
   - check every statement;
   - add two or three **related WSF articles** (Related content) and replace or extend the internal links;
   - confirm the author;
   - set AI disclosure as editorial policy requires;
   - tick *human reviewed*.
5. If a reused topic needs a broader name (for example "Personal Growth" to "Personal Growth & Wellbeing"), rename it in Studio → Taxonomy. Keep the slug: the URL does not change.
6. Publish the topics the stories use, and keep **Women's Health & Life Stages** in draft until medically reviewed content exists. Then publish the **Dear Sis,** series and set its cover image and featured ("Start here") story.
7. Submit, approve and publish the three stories through the normal workflow, together or on a schedule.
8. Homepage Builder:
   - Add a **Series Feature** for Dear Sis,: heading "Dear Sis,", the series line as the subheading, background *Soft blush*, an archive link label such as "Read all Dear Sis, stories", and optional featured stories.
   - **Place it above "Latest Stories"**. The homepage never repeats a story, so a section placed below Latest Stories shows fewer, or no, Dear Sis stories.
   - Enable it.

## 5. SEO behaviour

| Check | Behaviour |
|---|---|
| Title, description, social tags | Per-article SEO fields; series SEO set by the command. |
| H1 | One per page (article title; series name). Content headings are H2/H3. |
| Canonical | Article `/{slug}`; series `/series/dear-sis`. Filtered or paged archive views keep the base canonical. |
| Structured data | Existing Article JSON-LD and BreadcrumbList are unchanged. |
| Sitemap | Published stories only. A series is listed once it has a story. Drafts, previews and draft topics are never listed. |
| Noindex | Drafts are not public (404). Editor previews are `noindex, nofollow`. An empty series archive is `noindex, follow`. Admin pages are unchanged. |
| URLs | No existing URL, slug or redirect changed. New slugs are checked against articles, pages, reserved routes and redirects. |

## 6. Navigation recommendation

Don't add six header links. Navigation is already CMS-managed, so no code change is needed:
1. Under the existing **Stories** menu, add one item, **Life & Wellbeing** (or *Personal Growth & Wellbeing*), linking to that topic. The other new topics are reachable from it through the topic hub's *Related topics*, which you configure in Studio → Taxonomy → Topic → Related topics.
2. Add **Dear Sis,** as a series destination in the same menu, and feature it on the homepage.
3. A "Life Beyond Work" grouping can simply be the menu label for items 1 and 2. No new taxonomy is needed.

## 7. Phase D: verification

Every result below is from a local run. **The repository has no GitHub Actions workflows**, so GitHub has not run any check on these changes.

### Latest run (1 January 2027, commit adding the "Start here" poster fix)

- **The fix:** the series "Start here" card used the horizontal `ArticleCard`, whose thumbnail forced every image into a square with `object-cover`, cutting the top and bottom off a 4:5 poster. `SeriesDetailPage` now passes `posterAware`, and the horizontal card reuses `isPortraitMedia` (`utils/mediaAspect.js`): a portrait or square hero gets a 4:5 frame with `object-contain` (128×160 mobile, 160×200 desktop; `card` variant so it is sharp at 2×). Landscape heroes, heroes with unknown dimensions and every other horizontal card (homepage hero module, topic pages) are unchanged. No image processing was added. The series page is not server-rendered, so the first-paint markup needs no change.
- **Backend, full suite** (all 201 test files): **4,880 passed, 1 failed** (the earlier 4,877 plus the three new tests).
  - The failure, `tests/test_opportunities.py::test_event_create_with_speakers_and_sponsors`, is **pre-existing, date-dependent and unrelated**. The test creates an event dated 14 December 2026 and expects the events list to show it. Since that date has passed, the list correctly hides the event and the test finds nothing. It fails identically on the production commit `305e716`. The fix is a test-only change to a future or relative date, best done in a separate PR.
  - `tests/test_dear_sis_series.py` now has **22 tests**. The three new ones cover the media workflow:
    - a save shaped exactly like the Studio editor's (`mapMedia` output from the media picker) keeps the poster's 1080×1350 size and its variants, the article then publishes, and the anonymous API returns the same dimensions and variants with no image block left empty;
    - once published, a save that clears the poster again is refused (422), and the public article still has its poster;
    - a poster in use cannot be deleted from the media library (409).
  - Earlier tests still cover: the command's dry run and apply, idempotency, no overwrite, topic reuse, taken slugs, unknown author, CLI; draft invisibility in the API and sitemap; publish blocked by review and then by the poster; scheduling blocked and the scheduler refusing; placeholder sanitizing; empty-archive noindex and sitemap exclusion; topic facets and filters; homepage picks; a hidden module not served; first-paint parity.
- **Frontend:** full `node --test` **567/567** (three new regression tests in `utils/dearSis.test.js`: portrait, landscape and dimension-less heroes through `isPortraitMedia`; the horizontal card's 4:5 `object-contain` branch next to the unchanged square `object-cover` branch; only the series page opting in). The two component tests fail on the pre-fix code and pass on the fix. oxlint 0 errors (66 warnings, unchanged); production build passes (bundle `index-D_26mCpZ.js`).
- **Browser and screenshots** (Chromium, 1440×900 and 390×844 at 2× scale): **48/48 checks passed** on the served PR build.
  - **Set-up:** a local database with demo data, the `flask dear-sis-drafts` command run locally with `--apply`, and **generated test posters labelled "TEST FIXTURE: Not original WSF artwork"**. For the landscape case, a local-only "Test landscape series" whose featured story has a 1500×1000 photo labelled "TEST FIXTURE: landscape photo".
  - **Media workflow, checked in the real Studio editor:** each poster block was reset to a bare media id, then the poster was chosen through Studio (Change image, media library, Save). The saved block holds 1080×1350 and all five variants (thumbnail, card, medium, large, hero).
  - **New checks:**
    - "Start here" poster: frame and image both exactly 4:5, `object-contain`, so the whole poster is visible (160×200 desktop, 128×160 mobile);
    - every poster card on the archive shows the whole poster;
    - landscape "Start here" keeps the square `object-cover` thumbnail (160×160 desktop, 128×128 mobile);
    - the body poster's frame matches the poster's own 4:5 shape with `object-contain` (448×560 desktop, 358×447 mobile);
    - the anonymous published article shows no poster placeholder.
  - **Earlier checks, still passing:** one H1, no horizontal scroll, indexable archive with topic filters, homepage section with the featured pick first, anonymous draft 404, editor preview placeholder with `noindex, nofollow`, no page errors.
  - **Quote text:** the close-ups (`series-start-here-*.png`) show each poster from its top banner to its bottom banner, with the title text fully visible on desktop and mobile.
  - **Screenshots:** [`docs/screenshots/dear-sis/`](screenshots/dear-sis/README.md).
- **Remaining finding (not a code change):** with no series cover image set, the archive shows the site's generated placeholder artwork; set the cover in Studio before publishing.

### Draft placeholders never reach a public page

- A draft returns 404 to anonymous readers, and a preview is `noindex, nofollow`.
- Publishing, saving a published article, and scheduling are all refused while a poster placeholder is unfilled, and the automatic scheduler skips such an article.
- The dashed placeholder frame renders only when the block has no image (`posterPlaceholder && !media && !mediaPath`), so a filled block never shows it.
- The test posters live only in the local scratch area used for the screenshots. They are not in the repository (only screenshots of them are), no command imports them, and nothing was uploaded to production.

### Production baseline

- **Frontend (verified read-only, 27 December 2026):** the live site serves `index-DRpfv95l.js` and `index-CcGprqeS.css`, byte-identical (SHA-256) to a build of `305e716`. No other commit has that frontend tree, and a build of `5f2f5a2` (Phase 5.1) gives a different bundle.
- **Backend: still to be verified.** The live `Content-Security-Policy-Report-Only` header matches `305e716`, not `5f2f5a2`, but it cannot separate `305e716` from its parent's backend.
- **Before deploying, run this read-only check on the VPS.** It does not assume `/var/www/womenshapingfutures` is the checkout: it asks systemd which directory the API service runs in, finds the Git checkout that contains it, and compares it with `305e716`. It writes nothing (`GIT_OPTIONAL_LOCKS=0` stops `git status` refreshing the index; `safe.directory` is set only for these commands), and it prints paths, commit ids, dates and file names only, never environment values or remote URLs. If the service has another name, change `SVC`.

  ```bash
  # Read-only: prints paths, commit ids, dates and file names only (no env values, no remote URLs).
  SVC=womenshapingfutures; EXPECTED=305e71624741f7d2927a9bc5bd3999a34aa652f2
  G() { GIT_OPTIONAL_LOCKS=0 git -c safe.directory='*' -C "$TOP" "$@"; }
  echo "== 1. service that serves the API"
  systemctl show -p FragmentPath -p ActiveState -p WorkingDirectory -p MainPID "$SVC"
  WD=$(systemctl show -p WorkingDirectory --value "$SVC"); PID=$(systemctl show -p MainPID --value "$SVC")
  echo "running process cwd: $(sudo readlink "/proc/$PID/cwd")   started: $(ps -o lstart= -p "$PID")"
  echo "== 2. Git checkout that contains that directory"
  TOP=$(GIT_OPTIONAL_LOCKS=0 git -c safe.directory='*' -C "$WD" rev-parse --show-toplevel 2>/dev/null) \
    || { echo "STOP: $WD is not inside a Git checkout"; TOP=; }
  if [ -n "$TOP" ]; then
    echo "checkout: $TOP"
    HEAD=$(G rev-parse HEAD)
    [ "$HEAD" = "$EXPECTED" ] && echo "HEAD $HEAD  MATCH" || echo "HEAD $HEAD  MISMATCH (expected $EXPECTED)"
    echo "branch: $(G branch --show-current || true)   commit date: $(G log -1 --format=%ci)"
    echo "last HEAD moves:"; G reflog -3 --date=iso --format='  %h %gd'
    echo "tracked files changed on the server (should be empty):"; G status --porcelain --untracked-files=no
    echo "== 3. frontend actually served"
    sudo nginx -T 2>/dev/null | grep -E '^\s*root\s' | sort -u
    echo "built bundle in checkout: $(grep -oE 'assets/index-[^"]+\.(js|css)' "$TOP/frontend/dist/index.html" | tr '\n' ' ')"
    echo "(live site serves index-DRpfv95l.js and index-CcGprqeS.css for 305e716)"
  fi
  ```

  **Read the output like this.** Stop and re-establish the baseline before merging either PR if any of these is true:
  - section 2 says `STOP` or `MISMATCH`;
  - tracked files are listed as changed on the server;
  - the process started before the last HEAD move (it may be running older code);
  - the nginx `root` is not inside the same checkout, or the built bundle is not `index-DRpfv95l.js` / `index-CcGprqeS.css`.

## 8. Deployment checklist (requires owner approval; nothing done yet)

1. Run the read-only VPS check in section 7 (Production baseline) and confirm `MATCH`, no changed tracked files, and the live bundle names. Merge the AdSense Phase 5.1 PR into `main` first, then retarget this PR to `main`.
2. Merge the branch through review.
3. Deploy as usual (no migration in this change). Rebuild the frontend.
4. Run the read-only checks before writing anything:
   ```
   cd /var/www/womenshapingfutures/backend && sudo -u womenshapingfutures .venv/bin/flask --app run:app dear-sis-drafts --author-slug <author-slug>
   ```
   ```
   curl -s https://womenshapingfutures.org/api/v1/topics | python3 -c "import sys,json; [print(t['slug'], '|', t['name']) for t in json.load(sys.stdin)['data']]"
   ```
5. With approval, rerun step 4's command with `--apply`. Then follow section 4.
6. After publishing: check `/series/dear-sis`, each story, `/sitemap.xml` and the homepage on mobile and desktop.

### Rollback

- **Code only, no migration.** Check out the previous commit in the checkout the VPS check found (`5f2f5a2` if only this PR is rolled back, `305e716` if Phase 5.1 goes too), rebuild the frontend and restart the service the usual way. Then rerun the VPS check and confirm the live bundle names.
- **Drafts:** if `dear-sis-drafts --apply` was run, its draft series, topics and articles stay in the database but are not public. Delete them in Studio if no longer wanted; the command never changed existing topics.
- **Published content:** unpublish or archive the series and stories in Studio. Disable the Dear Sis homepage module in the Homepage Builder.
- **Posters:** uploaded posters stay in the media library; a poster still used by an article cannot be deleted until that article no longer uses it.

## 9. Limitations

- **Edits to published articles still go live on save.** This is the existing workflow; there is no staged-revision copy. The publish checks (body, review, alt text, poster) still apply on every save of a published article, and unsaved local edits are recoverable. A full "pending changes" revision system was out of scope and would be a larger change.
- **Article content needs review.** The draft text was written from the brief without sources. It makes no statistical or expert claims, but an editor must check it, and the crisis signposting is deliberately generic and international. Add local services if WSF prefers.
- **Social images:** a 4:5 poster used as a social image is cropped by each platform. A dedicated 1200×630 social image is recommended.
- **Homepage de-duplication** decides which section gets a story first (see step 8 in section 4).
- **Production topics are unknown.** The command's dry run is the source of truth for which topics are reused.
