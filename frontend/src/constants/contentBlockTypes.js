// Which block types each ArticleBlockEditor caller offers.
// Default (Resource/Person/Page/Event… descriptions): unchanged.
export const DEFAULT_CONTENT_BLOCK_TYPES = ['paragraph', 'heading', 'list', 'blockquote', 'pullquote', 'image', 'highlight', 'divider']

// Articles add the in-article CTA blocks and "Related article" (resolved
// live by ArticlePage, which is why other content types don't offer it).
export const ARTICLE_BLOCK_TYPES = [...DEFAULT_CONTENT_BLOCK_TYPES, 'cta', 'button', 'relatedBlock']

// Every lesson type (video and recording included) can carry these blocks.
export const LESSON_BLOCK_TYPES = [
  ...DEFAULT_CONTENT_BLOCK_TYPES,
  'keyTakeaways', 'caseStudy', 'reflection', 'tryThis', 'checklist', 'knowledgeCheck',
  'resourceLink', 'furtherReading',
  // Learning expansion Phase 2: lesson summary and a live article link.
  'summary', 'articleLink',
  // Phase 3: several videos per lesson, each with notes and a transcript.
  'video',
  // Phase 4: protected PDF/DOCX/XLSX/PPTX downloads from this course.
  'material',
  // Phase 5: several audio items per lesson (protected upload or podcast link).
  'audio',
  // Phase 6: one graded end-of-lesson quiz.
  'quiz',
  // Phase 7: written assignments reviewed by staff.
  'assignment',
]
