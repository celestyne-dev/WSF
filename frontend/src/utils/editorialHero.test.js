import { test } from 'node:test'
import assert from 'node:assert/strict'
import { HERO_IMAGE_CLASS, HERO_MAX_HEIGHTS, heroDisplaySize } from './editorialHero.js'

const COLUMNS = { mobile: 358, tablet: 704, desktop: 1120 }

test('portraits are capped in height and keep their proportions (no stretch to full width)', () => {
  for (const [device, column] of Object.entries(COLUMNS)) {
    const size = heroDisplaySize(2 / 3, column, HERO_MAX_HEIGHTS[device])
    assert.ok(size.height <= HERO_MAX_HEIGHTS[device], device)
    assert.ok(size.width < column, `${device}: portrait narrower than the column`)
    assert.equal(Math.round(size.width / size.height * 100), 67)
  }
})

test('landscape, square and unusual shapes respect the cap without cropping', () => {
  assert.deepEqual(heroDisplaySize(16 / 9, 1120, 450), { width: 800, height: 450 })
  assert.deepEqual(heroDisplaySize(1, 1120, 450), { width: 450, height: 450 })
  assert.deepEqual(heroDisplaySize(3, 1120, 450), { width: 1120, height: 373 })
  assert.deepEqual(heroDisplaySize(16 / 9, 358, 300), { width: 358, height: 201 })
})

test('the image class caps 300/380/450 and never crops', () => {
  for (const token of ['max-h-[300px]', 'md:max-h-[380px]', 'lg:max-h-[450px]', 'object-contain', 'max-w-full', 'w-auto'])
    assert.ok(HERO_IMAGE_CLASS.includes(token), token)
  assert.ok(!HERO_IMAGE_CLASS.includes('object-cover'))
})
