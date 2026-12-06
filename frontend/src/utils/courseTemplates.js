// Hardening Batch C7: optional starting structures for "Import a course".
// Empty structures only: bracketed titles to replace, no generated
// educational content, no assessments without questions. They fill the
// import box, where everything can be edited (add or remove modules and
// lessons freely) before checking and creating the draft course.
const lesson = (title, lessonType = 'text') => ({ title: `[${title}]`, lessonType, content: [] })
const module = (title, lessons) => ({ title: `[${title}]`, lessons })

const range = (n, fn) => Array.from({ length: n }, (_, i) => fn(i + 1))

export const COURSE_TEMPLATES = [
  {
    key: 'text', label: 'Text-based course', programType: 'course',
    hint: 'Three modules of reading lessons with a practice activity in each.',
    modules: () => range(3, (m) => module(`Module ${m} title`, [
      lesson(`Lesson ${m}.1 title`), lesson(`Lesson ${m}.2 title`), lesson(`Practice activity ${m}`, 'activity')])),
  },
  {
    key: 'mixed', label: 'Mixed-media course', programType: 'course',
    hint: 'Modules mixing reading, video and audio (added as blocks), and an activity.',
    modules: () => range(3, (m) => module(`Module ${m} title`, [
      lesson(`Introduction ${m}`), lesson(`Lesson ${m}.2 (add a Video block)`), lesson(`Lesson ${m}.3 (add an Audio block)`),
      lesson(`Activity ${m}`, 'activity')])),
  },
  {
    key: 'masterclass', label: 'Masterclass', programType: 'masterclass',
    hint: 'One focused module: introduction, main session, practice and next steps.',
    modules: () => [module('Masterclass title', [lesson('Introduction'), lesson('Main session'), lesson('Practice', 'activity'), lesson('Summary and next steps')])],
  },
  {
    key: 'series', label: 'Learning series', programType: 'learning_series',
    hint: 'Short episodes, one per module, that can be released in order.',
    modules: () => range(4, (m) => module(`Episode ${m} title`, [lesson(`Episode ${m}`), lesson(`Reflection ${m}`, 'activity')])),
  },
  {
    key: 'program', label: 'Comprehensive professional program', programType: 'program',
    hint: 'Several modules of lessons and activities, ending with a capstone module.',
    modules: () => [
      ...range(5, (m) => module(`Module ${m} title`, [lesson(`Lesson ${m}.1 title`), lesson(`Lesson ${m}.2 title`), lesson(`Lesson ${m}.3 title`), lesson(`Applied activity ${m}`, 'activity')])),
      module('Capstone', [lesson('Capstone brief'), lesson('Capstone submission (add an Assignment block)', 'activity')]),
    ],
  },
]

export function templateDocument(key) {
  const t = COURSE_TEMPLATES.find((x) => x.key === key)
  if (!t) return null
  return {
    format: 'wsf-program',
    version: 1,
    program: { title: `[${t.label} title]`, programType: t.programType, shortDescription: '', learningOutcomes: [] },
    modules: t.modules(),
  }
}
