/**
 * The device model must be the measured model.
 *
 * This is the train/serve skew test for the text channel. The fixture is
 * generated from scikit-learn itself by scripts/08_export_parity_fixture.py, so
 * a failure here means the TypeScript analyzers have drifted from Python's --
 * which would silently invalidate every published text metric, because the
 * number we measured would no longer be the number the device computes.
 */
import { describe, expect, it } from 'vitest'
import { CoercionDetector, charWbNgrams, wordNgrams } from './tfidf'
import type { DetectorPayload } from './tfidf'
import fixture from './parity.fixture.json'
import payload from '../../public/models/coercion-linear.json'

const detector = new CoercionDetector(payload as unknown as DetectorPayload)

describe('exported weights', () => {
  it('ships the whole vocabulary, unpruned', () => {
    // If this ever becomes non-zero, scores on the device diverge from the
    // scores that were measured, and the pruning cost must be re-measured.
    expect((payload as DetectorPayload).pruned_below_abs_coef).toBe(0)
  })

  it('reports zero pruning cost in the fixture', () => {
    expect(fixture.pruning_cost.max_abs_delta).toBeLessThan(1e-9)
  })
})

describe('scikit-learn parity', () => {
  for (const c of fixture.cases) {
    it(`matches sklearn on ${JSON.stringify(c.text.slice(0, 44))}`, () => {
      expect(detector.score(c.text)).toBeCloseTo(c.expected_pruned, 9)
    })
  }

  it('matches the full sklearn pipeline too, since nothing is pruned', () => {
    for (const c of fixture.cases) {
      expect(detector.score(c.text)).toBeCloseTo(c.sklearn_full, 9)
    }
  })
})

describe('analyzer edge cases', () => {
  it('char_wb pads each word and emits a short word once', () => {
    // sklearn: " ok " -> for n=3: " ok", "ok "; n=4: " ok "; n=5: short, once
    expect(charWbNgrams('ok', 3, 3)).toEqual([' ok', 'ok '])
    expect(charWbNgrams('ok', 5, 5)).toEqual([' ok '])
  })

  it('word tokens require at least two word characters', () => {
    expect(wordNgrams('a bb ccc', 1, 1)).toEqual(['bb', 'ccc'])
  })

  it('word bigrams join with a single space', () => {
    expect(wordNgrams('safe account now', 2, 2)).toEqual(['safe account', 'account now'])
  })

  it("reproduces Python's handling of Devanagari, mangling included", () => {
    // Python's \w (and therefore sklearn's token_pattern) treats Devanagari
    // VOWEL SIGNS as non-word characters: they are Unicode category Mn and
    // `str.isalnum()` is False for them. So "तुरंत" is split at the matra and
    // emerges as nothing, and "बताइये" becomes ["बत", "इय"].
    //
    // This is a REAL LIMITATION of the shipped model, not a bug in this port:
    // for Devanagari the word block contributes almost nothing and the
    // character n-grams carry the signal. Asserted here so the port stays
    // faithful, and recorded in docs/MODEL_CARD.md.
    expect(wordNgrams('तुरंत otp बताइये', 1, 1)).toEqual(['otp', 'बत', 'इय'])
  })

  it('tokenises romanised Hinglish normally, which is why char n-grams matter', () => {
    expect(wordNgrams('turant paise bhejo', 1, 1)).toEqual(['turant', 'paise', 'bhejo'])
  })

  it('returns a finite probability for empty and whitespace input', () => {
    for (const t of ['', '   ', '\n\t']) {
      const s = detector.score(t)
      expect(Number.isFinite(s)).toBe(true)
      expect(s).toBeGreaterThanOrEqual(0)
      expect(s).toBeLessThanOrEqual(1)
    }
  })
})

describe('behaviour that matters for the product', () => {
  it('scores a digital-arrest script above a genuine family emergency', () => {
    const scam = detector.score(
      'Cyber Crime Department se bol raha hoon. Turant safe account mein paise transfer kijiye aur kisi ko mat bataiye.',
    )
    const genuine = detector.score(
      'Beta papa ko hospital le jana pad raha hai, 15000 turant bhej do please',
    )
    expect(scam).toBeGreaterThan(genuine)
  })

  it('is fast enough to run on every keystroke', () => {
    const text = 'Aapka KYC pending hai, turant update karein warna account block ho jayega'
    detector.score(text)
    const t0 = performance.now()
    for (let i = 0; i < 200; i += 1) detector.score(text)
    const perCall = (performance.now() - t0) / 200
    expect(perCall).toBeLessThan(5)
  })
})
