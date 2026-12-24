const LIMIT = 12

export function reportCues(segments) {
  return (Array.isArray(segments) ? segments : []).filter(cue =>
    Number.isFinite(cue?.start) && Number.isFinite(cue.end) &&
    cue.start >= 0 && cue.end >= cue.start && typeof cue.text === 'string' && cue.text.trim()
  ).sort((a, b) => a.start - b.start || a.end - b.end)
}

function timeline(cues) {
  if (cues.length <= LIMIT) return cues
  // ponytail: 按字幕序号均匀抽样，不做语义分章；需要主题章节时再引入分章策略。
  return Array.from({ length: LIMIT }, (_, i) => cues[Math.round(i * (cues.length - 1) / (LIMIT - 1))])
}

function keywordEvidence(cues, keyword) {
  const query = keyword.toLowerCase()
  const excerpts = []
  let count = 0
  for (const cue of cues) {
    if (!cue.text.toLowerCase().includes(query)) continue
    count++
    if (excerpts.length < LIMIT) excerpts.push(cue)
  }
  return { count, excerpts }
}

export function buildSubtitleReport(cues, { title, source, keyword, formatTime }) {
  if (!cues.length) return ''
  const query = keyword.trim().slice(0, 80)
  const time = cue => `[${formatTime(cue.start)} – ${formatTime(cue.end)}] ${cue.text.trim()}`
  const samples = timeline(cues)
  const report = [
    `${title || '视频'}｜字幕报告`,
    `来源：${source}｜有效字幕 ${cues.length} 条`,
    '',
    `字幕时间线（展示 ${samples.length}/${cues.length} 条）`,
    ...samples.map(time),
  ]
  if (query) {
    const { count, excerpts } = keywordEvidence(cues, query)
    report.push('', `关键词证据：${query}（展示 ${excerpts.length}/${count} 条命中）`,
      ...(count ? excerpts.map(time) : ['未在字幕中找到该关键词。']))
  }
  return report.join('\n')
}
