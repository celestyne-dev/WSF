import { test } from 'node:test'
import assert from 'node:assert/strict'
import { historyQuery, removalNeedsReassignment, storyPlaces, storyWomen } from './womenHistory.js'

test('places and names come only from the published women on the story', () => {
  const story = { women: [{ name: 'A', country: { name: 'Malawi' } }, { name: 'B', country: { name: 'Malawi' } }, { name: 'C', country: null }] }
  assert.equal(storyPlaces(story), 'Malawi')
  assert.equal(storyWomen(story), 'A, B, C')
  assert.equal(storyPlaces({}), '')
})

test('query keeps only the filters set', () => {
  assert.deepEqual(historyQuery({ q: '  edu ', period: '20th-century', page: 1 }), { q: 'edu', period: '20th-century' })
  assert.deepEqual(historyQuery({ page: 3 }), { page: 3 })
})

test('in-use vocabulary entries need a reassignment before removal', () => {
  assert.equal(removalNeedsReassignment({ edu: 2 }, 'edu'), true)
  assert.equal(removalNeedsReassignment({ edu: 0 }, 'edu'), false)
})
