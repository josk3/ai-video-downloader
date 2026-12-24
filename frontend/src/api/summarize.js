/**
 * AI 视频总结 API 封装
 * 使用原生 fetch + ReadableStream 处理 SSE 流式响应
 */

import { getToken } from './auth'

async function handleSSEStream(response, callbacks) {
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let currentEvent = ''
  let dataLines = []
  let hasData = false
  let finished = false

  function dispatch() {
    if (hasData && currentEvent) {
      finished = currentEvent === 'done' || currentEvent === 'error'
      const handler = callbacks[currentEvent]
      if (handler) handler(dataLines.join('\n'))
    }
    dataLines = []
    hasData = false
    currentEvent = ''
  }

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const rawLine of lines) {
        const line = rawLine.replace(/\r$/, '')
        if (line === '') {
          dispatch()
          if (finished) return
          continue
        }

        if (line.startsWith(':')) continue

        const colonIdx = line.indexOf(':')
        if (colonIdx < 0) continue

        const field = line.slice(0, colonIdx)
        let val = line.slice(colonIdx + 1)
        if (val.startsWith(' ')) val = val.slice(1)

        if (field === 'event') {
          currentEvent = val
        } else if (field === 'data') {
          hasData = true
          dataLines.push(val)
        }
      }
    }
    dispatch()
    if (!finished) throw new Error('连接已断开，未收到完成信号')
  } finally {
    reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

function authHeaders() {
  const token = getToken()
  const headers = { 'Content-Type': 'application/json' }
  if (token) headers['Authorization'] = `Bearer ${token}`
  return headers
}

export async function summarizeVideo(url, language = 'zh', callbacks = {}, { retry = false, signal } = {}) {
  const response = await fetch('/api/summary-task', {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ url, language, retry }),
    signal,
  })

  if (!response.ok) {
    throw new Error(`请求失败: ${response.status}`)
  }

  await handleSSEStream(response, callbacks)
}

export async function chatWithVideo(url, question, subtitleText = '', callbacks = {}) {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ url, question, subtitle_text: subtitleText }),
  })

  if (!response.ok) {
    throw new Error(`请求失败: ${response.status}`)
  }

  await handleSSEStream(response, callbacks)
}


export async function summarizeUpload(file, callbacks = {}) {
  const response = await fetch('/api/summarize-upload', {
    method: 'POST',
    headers: { ...authHeaders(), 'Content-Type': 'application/octet-stream' },
    body: file,
  })
  if (!response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
    throw new Error(`请求失败: ${response.status}`)
  }
  await handleSSEStream(response, callbacks)
}

export async function analyzeVideoVisual(file, signal) {
  const response = await fetch('/api/video-visual', {
    method: 'POST',
    headers: { ...authHeaders(), 'Content-Type': 'application/octet-stream' },
    body: file,
    signal,
  })
  const data = await response.json()
  if (!response.ok) throw new Error(data.detail || `请求失败: ${response.status}`)
  return data
}
