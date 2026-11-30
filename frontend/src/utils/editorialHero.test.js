import { test } from 'node:test'
import assert from 'node:assert/strict'
import { HERO_MAX_HEIGHTS, HERO_ORIENTATION_CLASSES, heroDisplaySize, heroImageClass, heroOrientation } from './editorialHero.js'

const FRAMES = { mobile: 358, tablet: 704, desktop: 1064 }

test('orientation thresholds', () => {
  assert.equal(heroOrientation(2 / 3), 'portrait')
  assert.equal(heroOrientation(0.87), 'portrait')
  assert.equal(heroOrientation(1), 'square')
  assert.equal(heroOrientation(1.1), 'square')
  assert.equal(heroOrientation(1.15), 'landscape')
  assert.equal(heroOrientation(16 / 9), 'landscape')
  assert.equal(heroOrientation(undefined), 'landscape')
})

test('portraits and squares are larger than before but capped; never stretched', () => {
  assert.deepEqual(heroDisplaySize(2 / 3, FRAMES.desktop, 'desktop'), { width: 427, height: 640 })
  assert.deepEqual(heroDisplaySize(2 / 3, FRAMES.tablet, 'tablet'), { width: 347, height: 520 })
  assert.deepEqual(heroDisplaySize(2 / 3, FRAMES.mobile, 'mobile'), { width: 280, height: 420 })
  assert.deepEqual(heroDisplaySize(1, FRAMES.desktop, 'desktop'), { width: 620, height: 620 })
  assert.deepEqual(heroDisplaySize(1, FRAMES.mobile, 'mobile'), { width: 358, height: 358 })
})

test('landscapes fill the frame up to their cap', () => {
  assert.deepEqual(heroDisplaySize(16 / 9, FRAMES.desktop, 'desktop'), { width: 924, height: 520 })
  assert.deepEqual(heroDisplaySize(3, FRAMES.desktop, 'desktop'), { width: 1064, height: 355 })
  assert.deepEqual(heroDisplaySize(16 / 9, FRAMES.mobile, 'mobile'), { width: 358, height: 201 })
})

test('classes carry the caps for each orientation and never crop', () => {
  for (const [o, caps] of Object.entries(HERO_MAX_HEIGHTS)) {
    const cls = HERO_ORIENTATION_CLASSES[o]
    assert.ok(cls.includes(`max-h-[${caps.mobile}px]`) && cls.includes(`md:max-h-[${caps.tablet}px]`) && cls.includes(`lg:max-h-[${caps.desktop}px]`), o)
  }
  assert.ok(heroImageClass(0.5).includes('object-contain') && !heroImageClass(0.5).includes('object-cover'))
})
