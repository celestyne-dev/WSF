import test from 'node:test'
import assert from 'node:assert/strict'
import { duplicateBlock, duplicateLesson, duplicateModule, emptyLessons, insertAfter, MAX_NEW_LESSONS } from './curriculumDuplicate.js'

const lesson = {
  id: 7, title: 'Intro', lessonType: 'text', isPreview: true, articleSlug: 'a-1',
  content: [
    { type: 'paragraph', text: 'Hi' },
    { type: 'quiz', id: 'quiz-abc', questions: [{ id: 'q1', options: [{ id: 'a', correct: true }] }] },
    { type: 'assignment', id: 'assignment-x' },
    { type: 'video', id: 'video-1', url: 'https://youtu.be/x' },
    { type: 'material', materialId: 3, public: true },
    { type: 'audio', id: 'audio-1', source: 'upload', materialId: 4, public: true },
  ],
}

test('a duplicated lesson is new, private and keeps legitimate references', () => {
  const copy = duplicateLesson(lesson)
  assert.equal(copy.id, undefined)
  assert.ok(copy._uid)
  assert.equal(copy.title, 'Intro (copy)')
  assert.equal(copy.isPreview, false)
  assert.equal(copy.articleSlug, 'a-1')
  const [p, quiz, assignment, video, material, audio] = copy.content
  assert.deepEqual(p, lesson.content[0])
  assert.notEqual(quiz.id, 'quiz-abc')
  assert.notEqual(assignment.id, 'assignment-x')
  assert.notEqual(video.id, 'video-1')
  assert.match(quiz.id, /^quiz-[a-z0-9]{10}$/)
  assert.deepEqual(quiz.questions, lesson.content[1].questions) // question ids are scoped to the quiz
  assert.equal(material.materialId, 3)
  assert.equal(material.public, false)
  assert.equal(audio.public, false)
  // The original is untouched (deep copy).
  assert.equal(lesson.content[4].public, true)
  copy.content[0].text = 'changed'
  assert.equal(lesson.content[0].text, 'Hi')
})

test('a duplicated module copies its lessons and assessment as new items', () => {
  const module = { id: 2, title: 'M', assessment: { questions: [{ id: 'q1' }] }, lessons: [lesson, { ...lesson, id: 8 }] }
  const copy = duplicateModule(module)
  assert.equal(copy.id, undefined)
  assert.ok(copy._uid)
  assert.equal(copy.title, 'M (copy)')
  assert.equal(copy.lessons.length, 2)
  assert.ok(copy.lessons.every((l) => l.id === undefined && l._uid && !l.isPreview))
  assert.notEqual(copy.lessons[0]._uid, copy.lessons[1]._uid)
  assert.deepEqual(copy.assessment, module.assessment)
  assert.notEqual(copy.assessment, module.assessment)
})

test('block copies regenerate ids only where needed; titles stay within limits', () => {
  assert.deepEqual(duplicateBlock({ type: 'heading', level: 2, text: 'x' }), { type: 'heading', level: 2, text: 'x' })
  assert.ok(duplicateLesson({ title: 'x'.repeat(200), content: [] }).title.length <= 200)
  assert.equal(duplicateLesson({ title: '', content: [] }).title, 'Untitled (copy)')
})

test('several empty lessons, numbered on from the module, capped', () => {
  const made = emptyLessons(3, 4)
  assert.deepEqual(made.map((l) => l.title), ['Lesson 5', 'Lesson 6', 'Lesson 7'])
  assert.ok(made.every((l) => l._uid && l.id === undefined && l.isPreview === false))
  assert.equal(emptyLessons(500).length, MAX_NEW_LESSONS)
  assert.equal(emptyLessons(0).length, 1)
  assert.deepEqual(insertAfter([1, 2, 3], 0, 9), [1, 9, 2, 3])
})
