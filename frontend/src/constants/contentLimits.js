// Platform hardening Batch B3: Studio content limits, mirrored from
// backend/app/services/content_limits.py (backend/tests/test_content_limits.py
// keeps the two in step). The server refuses over-limit content with a 422
// naming the block and field; the editors show the same limits as counters
// and stop the save first, so nothing is ever silently cut off.
// fields: characters (tags removed); lists: [max items, max characters per item or null];
// questions: max questions; links: [max links, max label characters].
export const QUESTION_LIMITS = { prompt: 300, option: 200, explanation: 600, scenario: 1500, options: 6 }
export const QUIZ_SETTING_RANGES = { passingScore: [1, 100], maxAttempts: [1, 50], timeLimitMinutes: [1, 240] }
export const ASSIGNMENT_WORD_RANGES = { minWords: [1, 5000], maxWords: [1, 20000] }
export const FINAL_ASSESSMENT_MAX_QUESTIONS = 25

export const BLOCK_LIMITS = {
  cta: { fields: { eyebrow: 80, title: 160, text: 600, buttonLabel: 60 } },
  button: { fields: { label: 80 } },
  relatedBlock: { fields: { heading: 80 }, lists: { articleSlugs: [3, null] } },
  keyTakeaways: { fields: { title: 80 }, lists: { items: [12, null] } },
  tryThis: { fields: { title: 80 } },
  reflection: { fields: { title: 80 }, lists: { prompts: [5, 300] } },
  caseStudy: { fields: { title: 160 }, lists: { questions: [5, 300] } },
  checklist: { fields: { title: 80 }, lists: { items: [20, 200] } },
  knowledgeCheck: { fields: { title: 80 }, questions: 5 },
  resourceLink: { fields: { label: 120, note: 300 } },
  furtherReading: { fields: { title: 80 }, links: [8, 160] },
  summary: { fields: { title: 80 } },
  articleLink: { fields: { label: 160, note: 300 } },
  video: { fields: { title: 160, transcript: 50000 } },
  audio: { fields: { title: 160, transcript: 50000 } },
  material: { fields: { label: 160, note: 300 } },
  quiz: { fields: { title: 160 }, questions: 25 },
  assignment: { fields: { title: 160, scenario: 3000 } },
}
