import { describe, expect, it } from 'vitest'
import { ago, clockOf, dayOf, minuteNow, minutesOf, partOfDay } from '../src/clock.ts'
import { split } from '../src/names.tsx'
import { picture } from '../src/sample.ts'
import { listed, mentions, money, plural, roughly, seconds, sentence, size } from '../src/words.ts'

describe('numbers in words', () => {
  it('writes money the way the world does', () => {
    const rupees = { sign: '₹', one: 'rupee', many: 'rupees' }
    expect(money(1240, rupees)).toBe('₹1,240')
    expect(money(-20, rupees)).toBe('−₹20')
    expect(money(123456, rupees)).toBe('₹1,23,456')
    expect(money(1, { sign: '', one: 'shell', many: 'shells' })).toBe('1 shell')
    expect(money(12, { sign: '', one: 'shell', many: 'shells' })).toBe('12 shells')
    expect(money(3, null)).toBe('3 coins')
  })
  it('rounds what is only interesting roughly', () => {
    expect([roughly(950), roughly(4321), roughly(48_200), roughly(1_240_000), roughly(2_000_000)]).toEqual([
      '950',
      '4,300',
      '48,000',
      '1.2 million',
      '2 million',
    ])
    expect([seconds(0.4), seconds(6.44), seconds(75), seconds(200), seconds(null)]).toEqual([
      'less than a second',
      '6.4 seconds',
      '75 seconds',
      '3 minutes',
      '',
    ])
    expect([size(214), size(5300), size(2_400_000)]).toEqual(['214 bytes', '5 KB', '2.4 MB'])
  })
  it('makes lists and sentences', () => {
    expect(listed([])).toBe('')
    expect(listed(['Raju'])).toBe('Raju')
    expect(listed(['Sharda', 'Raju', 'Meera'])).toBe('Sharda, Raju and Meera')
    expect(plural(1, 'hour')).toBe('1 hour')
    expect(plural(3, 'hour')).toBe('3 hours')
    expect(sentence('2.9 of 7.6 GB')).toBe('2.9 of 7.6 GB.')
    expect(sentence('Done.')).toBe('Done.')
    expect(sentence('Why?')).toBe('Why?')
  })
})

describe('names in a text', () => {
  const people = [
    { id: 'raju', name: 'Raju' },
    { id: 'raj', name: 'Raj' },
    { id: 'joe', name: 'Old Joe' },
    { id: 'odd', name: 'A.*(b' },
  ]
  it('finds whole names only, the longest first', () => {
    expect(split('Raju texted Raj about Rajuna.', people).map((part) => part.who ?? null)).toEqual([
      'raju',
      null,
      'raj',
      null,
    ])
    expect(split('Old Joe left', people)[0]).toEqual({ text: 'Old Joe', who: 'joe' })
  })
  it('loses no letter, whatever a name looks like', () => {
    for (const text of ['', 'Raju', 'A.*(b and Raju, Raju!', 'नमस्ते Raju', '<b>Raju</b>']) {
      expect(
        split(text, people)
          .map((part) => part.text)
          .join(''),
      ).toBe(text)
    }
  })
  it('prefers a chat whose name holds the name of a person', () => {
    const chats = [{ id: 'secret', name: 'Not a word to Raju' }]
    expect(split('Raj texted Not a word to Raju.', people, chats)[2]).toEqual({
      text: 'Not a word to Raju',
      chat: 'secret',
    })
  })
  it('knows whether somebody is spoken about', () => {
    expect(mentions('ask JOE about it', 'Joe Miller')).toBe(true)
    expect(mentions('joefully', 'Joe')).toBe(false)
  })
})

describe('the clock of the world', () => {
  const now = Date.UTC(2026, 5, 1, 12, 0)
  const seen = picture(now, 23 * 60 + 58)
  it('reads and writes a clock', () => {
    expect(minutesOf('18:04')).toBe(1084)
    expect(minutesOf('nonsense')).toBeNull()
    expect(minutesOf('25:10')).toBeNull()
    expect(clockOf(1084)).toBe('18:04')
    expect(clockOf(1441)).toBe('00:01')
    expect([partOfDay(180), partOfDay(400), partOfDay(1110), partOfDay(1400)]).toEqual([
      'deep night',
      'morning',
      'dusk',
      'night',
    ])
  })
  it('goes on by itself, over midnight too', () => {
    expect(clockOf(minuteNow(seen, now, now))).toBe('23:58')
    expect(clockOf(minuteNow(seen, now, now + 5 * 60_000))).toBe('00:03')
  })
  it('stands still while the world is paused', () => {
    expect(clockOf(minuteNow({ ...seen, paused: 'you' }, now, now + 5 * 60_000))).toBe('23:58')
  })
  it("believes the engine when this computer's clock is wrong", () => {
    expect(clockOf(minuteNow({ ...seen, clock_ahead: 0 }, now, now + 60_000))).toBe('23:59')
    expect(clockOf(minuteNow({ ...seen, zone: 'Nowhere/Land' }, now, now + 60_000))).toBe('23:59')
  })
  it('knows on which day something was', () => {
    const third = { ...seen, day: 3 }
    expect(dayOf(now, third, now)).toBe(3)
    expect(dayOf(now - 25 * 3_600_000, third, now)).toBe(2)
    expect(dayOf(now - 90 * 3_600_000, third, now)).toBe(1)
  })
  it('says how long ago something was', () => {
    expect([ago(now, now), ago(now - 60_000, now), ago(now - 7_300_000, now), ago(null, now)]).toEqual([
      'just now',
      'a minute ago',
      '2 hours ago',
      '',
    ])
  })
})
