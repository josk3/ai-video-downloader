import assert from 'node:assert/strict'
import { renderMarkdown } from './src/api/renderMarkdown.js'

const answer = renderMarkdown('1. **重点**：说明\n2. 第二项\n\n---\n\n- **画面**\n  - 可见文字')
assert.match(answer, /<ol>[\s\S]*<strong>重点<\/strong>/)
assert.match(answer, /<hr>/)
assert.match(answer, /<ul>[\s\S]*<strong>画面<\/strong>[\s\S]*<ul>\s*<li>可见文字/)
assert.match(renderMarkdown('[文档](https://example.test)'), /href="https:\/\/example\.test"/)
const untrusted = renderMarkdown('<b>原始标签</b>\n\n![图片](https://example.test/image.png)\n\n[未知地址](data:text/plain,example)')
assert.match(untrusted, /&lt;b&gt;/)
assert.doesNotMatch(untrusted, /<(?:b|img|a)\b/)
console.log('Markdown 排版与内容安全检查通过')
