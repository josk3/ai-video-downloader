import assert from 'node:assert/strict'
import { buildSubtitleReport, reportCues } from './src/api/subtitleReport.mjs'

const rows = Array.from({ length: 30 }, (_, i) => ({
  start: i * 5, end: i * 5 + 3, text: `Alpha 学习 ${i}`,
})).reverse()
rows.push(null, { start: -1, end: 2, text: 'invalid' }, { start: 2, end: 1, text: 'invalid' },
  { start: 3, end: 4, text: '  ' }, { start: 4, end: Infinity, text: 'invalid' })
const cues = reportCues(rows)
const options = { title: '验收视频', source: '本地转录 · zh', keyword: '', formatTime: String }
const baseline = buildSubtitleReport(cues, options)
assert.equal(cues.length, 30)
assert.equal(rows[0].start, 145)
assert.match(baseline, /本地转录 · zh/)
assert.match(baseline, /展示 12\/30 条/)
assert.match(baseline, /\[0 – 3\] Alpha 学习 0/)
assert.match(baseline, /\[145 – 148\] Alpha 学习 29/)
assert.ok(!baseline.includes('关键词证据'))
const evidence = buildSubtitleReport(cues, { ...options, keyword: ' ALPHA 学习 ' }).split('关键词证据：')[1]
assert.match(evidence, /展示 12\/30 条命中/)
assert.equal(evidence.split('\n').filter(line => line.startsWith('[')).length, 12)
assert.match(evidence, /\[55 – 58\] Alpha 学习 11/)
assert.match(buildSubtitleReport(cues, { ...options, keyword: '.*' }), /未在字幕中找到/)
assert.equal(buildSubtitleReport(reportCues(undefined), options), '')
assert.equal(buildSubtitleReport(reportCues([rows[0]]), { ...options, keyword: '  ' }).includes('关键词证据'), false)
console.log('字幕报告验收通过')
