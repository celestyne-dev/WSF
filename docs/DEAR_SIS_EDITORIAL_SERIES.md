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
- `components/cards/ArticleCard.jsx`: an opt-in `posterAware` grid card shows a portrait hero in a 4:5 frame on blush, uncropped. It is used by series archives and the homepage Series section only; every other grid is unchanged.
- `pages/SeriesDetailPage.jsx`:
  - `?page=` pagination using the existing `Pagination` component.
  - Topic filter chips, shown only when there are two or more topics (`?topic=`).
  - The "Start here" featured story on a blush panel.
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

- **Backend:** `tests/test_dear_sis_series.py` (19 new tests) covers:
  - the command's dry run and apply, idempotency, no overwrite, topic reuse without duplication or renaming, taken slugs, an unknown author, and the CLI;
  - draft invisibility in the API and sitemap;
  - publish blocked by review and then by the poster;
  - scheduling blocked, and the scheduler refusing;
  - placeholder sanitizing;
  - empty-archive noindex and sitemap exclusion;
  - the topics facet, the topic filter combined with the series, and draft topics not becoming filters;
  - homepage picks first and outside picks ignored with a warning;
  - a hidden module not being served.

  `tests/test_sitemap.py` was **updated on purpose**. Its "published series included" test now gives the series a story (an empty series is no longer listed, by design), and a new test covers that exclusion. The targeted regression results are recorded in the progress log.
- **Frontend:** full `node --test` **564/564**; oxlint 0 errors (66 warnings, one more of the existing `set-state-in-effect` kind, in `SeriesDetailPage`); production build passes. `src/utils/dearSis.test.js` (8 tests): aspect helpers, picks ordering, the uncropped portrait and placeholder branches, posterAware cards, archive pagination, filters, related coverage and noindex, homepage section options, and preview noindex.
- **Browser** (local fixture, Chromium, 1440×900 and 390×844): **33/33**. Checks:
  - one H1 and no horizontal scroll on the series page and article;
  - archive indexable with stories, poster cards exactly 4:5, topic filters and URL state;
  - the article poster uncropped at 4:5;
  - the homepage section present, featured pick first, archive link;
  - an anonymous draft returning 404;
  - the editor preview showing the placeholder with `noindex, nofollow`;
  - no page errors.

## 8. Deployment checklist (requires owner approval; nothing done yet)

1. Merge the branch through review.
2. Deploy as usual (no migration in this change). Rebuild the frontend.
3. Run the read-only checks before writing anything:
   ```
   cd /var/www/womenshapingfutures/backend && sudo -u womenshapingfutures .venv/bin/flask --app run:app dear-sis-drafts --author-slug <author-slug>
   ```
   ```
   curl -s https://womenshapingfutures.org/api/v1/topics | python3 -c "import sys,json; [print(t['slug'], '|', t['name']) for t in json.load(sys.stdin)['data']]"
   ```
4. With approval, rerun step 3's command with `--apply`. Then follow section 4.
5. After publishing: check `/series/dear-sis`, each story, `/sitemap.xml` and the homepage on mobile and desktop.

## 9. Limitations

- **Edits to published articles still go live on save.** This is the existing workflow; there is no staged-revision copy. The publish checks (body, review, alt text, poster) still apply on every save of a published article, and unsaved local edits are recoverable. A full "pending changes" revision system was out of scope and would be a larger change.
- **Article content needs review.** The draft text was written from the brief without sources. It makes no statistical or expert claims, but an editor must check it, and the crisis signposting is deliberately generic and international. Add local services if WSF prefers.
- **Social images:** a 4:5 poster used as a social image is cropped by each platform. A dedicated 1200×630 social image is recommended.
- **Homepage de-duplication** decides which section gets a story first (see step 8 in section 4).
- **Production topics are unknown.** The command's dry run is the source of truth for which topics are reused.
