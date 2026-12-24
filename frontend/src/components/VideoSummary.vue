<template>
  <div class="bg-white rounded-2xl border border-border shadow-lg overflow-hidden h-full flex flex-col">
        <!-- 标签页导航 -->
        <div class="flex overflow-x-auto border-b border-border-light">
          <button
            v-for="tab in tabs"
            :key="tab.key"
            @click="activeTab = tab.key"
            :class="[
              'flex shrink-0 items-center gap-1 px-3 py-3.5 text-sm font-medium transition-all relative cursor-pointer',
              activeTab === tab.key
                ? 'text-primary'
                : 'text-text-secondary hover:text-text-primary'
            ]"
          >
            <span>{{ tab.icon }}</span>
            <span>{{ tab.label }}</span>
            <div
              v-if="activeTab === tab.key"
              class="absolute bottom-0 left-0 right-0 h-0.5 bg-primary"
            ></div>
          </button>
        </div>

        <!-- 内容区域 -->
        <div
          class="p-5 sm:p-6 min-h-[400px] flex-1 overflow-y-auto"
          :class="{ 'contain-size': activeTab === 'summary' }"
        >
          <!-- 加载状态 -->
          <div v-if="loading && !summaryText && activeTab === 'summary'" class="flex flex-col items-center justify-center py-16">
            <div class="w-12 h-12 border-4 border-primary/20 border-t-primary rounded-full animate-spin mb-4"></div>
            <p class="text-text-secondary text-sm" role="status">{{ loadingMessage }}</p>
            <p v-if="transcriptionFilename" class="mt-2 max-w-full break-words text-sm text-text-muted">{{ transcriptionFilename }}</p>
          </div>

          <!-- 总结摘要 Tab -->
          <div v-show="activeTab === 'summary'">
            <div v-if="summaryTaskMessage" class="mb-3 flex flex-wrap items-center gap-3 text-sm text-text-secondary" role="status">
              <span>{{ summaryTaskMessage }}</span>
              <button v-if="summaryRetryable && !loading" type="button" class="font-medium text-primary underline"
                @click="startSummarize(undefined, true)">重试总结</button>
            </div>
            <div
              v-if="summaryText"
              class="prose prose-slate prose-sm max-w-none summary-prose"
              v-html="renderMarkdown(summaryText)"
            ></div>
            <div v-if="loading && summaryText" class="mt-2 inline-flex items-center gap-1.5 text-xs text-text-muted">
              <span class="w-1.5 h-1.5 bg-primary rounded-full animate-pulse"></span>
              {{ loadingMessage }}
            </div>
            <div v-if="canTranscribe && !loading && !subtitleData.has_subtitle" class="mt-4 rounded-xl border border-border p-4 text-sm space-y-2">
              <p class="font-medium">未找到可用字幕</p>
              <p>选择有权处理的本地文件后，自动开始转录。</p>
              <button type="button" :class="uploadButtonClass" @click="transcriptionInput?.click()">选择音频或视频</button>
              <input ref="transcriptionInput" hidden type="file" accept="audio/*,video/*,.mkv,.m4a" @change="uploadForTranscription" />
              <p class="text-text-secondary">最多 64 MiB、10 分钟。音轨在本机转录，生成的字幕会发送给摘要模型。</p>
            </div>
            <!-- 免费用户剩余次数提示 -->
            <div v-if="quotaInfo && quotaInfo.remaining >= 0 && !loading" class="mt-4 p-3 rounded-xl bg-blue-50 border border-blue-100 flex items-center justify-between">
              <span class="text-sm text-blue-700">
                今日剩余 AI 总结次数：<strong>{{ quotaInfo.remaining }}</strong> / {{ quotaInfo.limit }}
              </span>
              <button v-if="quotaInfo.remaining <= 1" @click="emit('need-vip')" class="text-xs font-medium text-primary hover:underline cursor-pointer">
                升级 VIP 无限使用
              </button>
            </div>
          </div>

          <!-- 字幕文本 Tab -->
          <div v-show="activeTab === 'subtitle'">
            <div v-if="subtitleData.segments && subtitleData.segments.length > 0">
              <div class="flex items-center justify-between mb-4">
                <div class="text-sm text-text-secondary">
                  共 {{ subtitleData.segments.length }} 条字幕
                  <span v-if="subtitleData.language" class="ml-2 px-2 py-0.5 bg-primary-light text-primary rounded-full text-xs">
                    {{ subtitleSource }} · {{ subtitleData.language }}
                  </span>
                </div>
                <div class="flex items-center gap-3">
                  <!-- 下载字幕按钮 -->
                  <div class="relative" ref="subtitleDropdownRef">
                    <button
                      @click="showSubtitleDropdown = !showSubtitleDropdown"
                      class="flex items-center gap-1.5 text-xs text-primary hover:text-primary-dark transition-colors cursor-pointer px-2.5 py-1.5 rounded-lg hover:bg-primary-light"
                    >
                      <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                      </svg>
                      下载字幕
                      <svg class="w-3 h-3 transition-transform" :class="showSubtitleDropdown ? 'rotate-180' : ''" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
                      </svg>
                    </button>
                    <div
                      v-if="showSubtitleDropdown"
                      class="absolute right-0 top-full mt-1 bg-white rounded-lg shadow-lg border border-border-light py-1 z-10 min-w-[120px]"
                    >
                      <button
                        v-for="fmt in subtitleFormats"
                        :key="fmt.key"
                        @click="downloadSubtitle(fmt.key)"
                        class="w-full text-left px-3 py-2 text-xs text-text-primary hover:bg-bg-section transition-colors cursor-pointer flex items-center justify-between"
                      >
                        <span>{{ fmt.label }}</span>
                        <span class="text-text-muted">.{{ fmt.ext }}</span>
                      </button>
                    </div>
                  </div>
                  <button
                    @click="subtitleExpanded = !subtitleExpanded"
                    class="text-xs text-primary hover:text-primary-dark transition-colors cursor-pointer"
                  >
                    {{ subtitleExpanded ? '收起' : '展开全部' }}
                  </button>
                </div>
              </div>
              <div
                :class="['space-y-1 overflow-y-auto', subtitleExpanded ? 'max-h-none' : 'max-h-[500px]']"
              >
                <div
                  v-for="(seg, idx) in subtitleData.segments"
                  :key="idx"
                  class="flex gap-3 py-2 px-3 rounded-lg hover:bg-bg-section transition-colors group"
                >
                  <span class="flex-shrink-0 text-xs text-primary font-mono pt-0.5 min-w-[60px]">
                    {{ formatTime(seg.start) }}
                  </span>
                  <span class="text-sm text-text-primary leading-relaxed">{{ seg.text }}</span>
                </div>
              </div>
            </div>
            <div v-else-if="!loading" class="flex flex-col items-center justify-center py-16 text-text-muted">
              <svg class="w-12 h-12 mb-3 opacity-40" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
              <p class="text-sm">该视频暂无可用字幕</p>
            </div>
            <div v-else class="flex flex-col items-center justify-center py-16">
              <div class="w-10 h-10 border-4 border-primary/20 border-t-primary rounded-full animate-spin mb-3"></div>
              <p class="text-text-muted text-sm">正在提取字幕...</p>
            </div>
          </div>

          <!-- 思维导图 Tab -->
          <div v-show="activeTab === 'mindmap'">
            <div v-if="mindmapMarkdown" class="relative">
              <!-- 工具栏 -->
              <div class="flex items-center justify-end gap-2 mb-3">
                <button
                  @click="downloadMindmapPng"
                  class="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg text-primary hover:bg-primary-light transition-colors cursor-pointer"
                  title="下载 PNG 图片"
                >
                  <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                  </svg>
                  PNG
                </button>
                <button
                  @click="downloadMindmapSvg"
                  class="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg text-primary hover:bg-primary-light transition-colors cursor-pointer"
                  title="下载 SVG 矢量图"
                >
                  <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                  </svg>
                  SVG
                </button>
                <button
                  @click="toggleFullscreen"
                  class="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg text-primary hover:bg-primary-light transition-colors cursor-pointer"
                  :title="isFullscreen ? '退出全屏' : '全屏展示'"
                >
                  <svg v-if="!isFullscreen" class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" />
                  </svg>
                  <svg v-else class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 9V4.5M9 9H4.5M9 9L3.75 3.75M9 15v4.5M9 15H4.5M9 15l-5.25 5.25M15 9h4.5M15 9V4.5M15 9l5.25-5.25M15 15h4.5M15 15v4.5m0-4.5l5.25 5.25" />
                  </svg>
                  {{ isFullscreen ? '退出全屏' : '全屏' }}
                </button>
              </div>
              <div
                ref="mindmapContainer"
                class="mindmap-wrapper w-full border border-border-light rounded-xl bg-white overflow-hidden"
                :class="isFullscreen ? 'mindmap-fullscreen' : 'min-h-[500px]'"
              >
                <svg ref="mindmapSvg" class="w-full h-full" :style="isFullscreen ? 'height: 100%' : 'min-height: 500px'"></svg>
                <!-- 全屏模式下的退出按钮 -->
                <button
                  v-if="isFullscreen"
                  @click="toggleFullscreen"
                  class="fixed top-4 right-4 z-50 flex items-center gap-1.5 px-4 py-2 rounded-lg bg-white/90 backdrop-blur shadow-lg text-sm text-text-primary hover:bg-white transition-colors cursor-pointer border border-border-light"
                >
                  <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                  退出全屏
                </button>
              </div>
            </div>
            <div v-else-if="loading" class="flex flex-col items-center justify-center py-16">
              <div class="w-10 h-10 border-4 border-primary/20 border-t-primary rounded-full animate-spin mb-3"></div>
              <p class="text-text-muted text-sm">正在生成思维导图...</p>
            </div>
            <div v-else class="flex flex-col items-center justify-center py-16 text-text-muted">
              <svg class="w-12 h-12 mb-3 opacity-40" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6z" />
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6z" />
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2z" />
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z" />
              </svg>
              <p class="text-sm">请先生成总结以查看思维导图</p>
            </div>
          </div>

          <!-- 字幕报告 Tab -->
          <div v-if="activeTab === 'report'" class="space-y-3 text-sm">
            <p v-if="!reportText" class="py-8 text-center text-text-muted" role="status">
              {{ loading ? '等待可用字幕…' : '没有可用字幕，无法生成报告。' }}
            </p>
            <template v-else>
              <p class="text-text-muted">仅使用当前字幕，在浏览器内生成，不消耗摘要额度。</p>
              <div class="flex flex-wrap items-end gap-2">
                <label class="flex min-w-0 flex-1 flex-col gap-1">
                  关键词（可选）
                  <input v-model="reportKeyword" maxlength="80" type="text" placeholder="输入字幕中的词或短语" class="w-full rounded-lg border border-border bg-bg-section p-2" />
                </label>
                <button type="button" @click="downloadReport" class="rounded-lg bg-primary px-3 py-2 text-white">下载 TXT</button>
              </div>
              <div class="max-h-[400px] overflow-auto whitespace-pre-wrap break-words rounded-lg border border-border-light p-3">{{ reportText }}</div>
            </template>
          </div>

          <div v-if="activeTab === 'visual'" class="space-y-3 text-sm">
            <h2 class="font-semibold">分析本地视频</h2>
            <p class="text-text-muted">只分析所选文件，与当前链接无关。支持 MP4、MOV、WebM，最多 64 MiB、10 分钟；不扣摘要额度。</p>
            <button v-if="!user" type="button" class="text-primary underline" @click="emit('need-login')">登录后分析</button>
            <div v-else class="flex flex-wrap items-center gap-3">
              <button type="button" :class="uploadButtonClass" :disabled="visualLoading" @click="visualInput?.click()">
                {{ visualLoading ? '正在分析…' : visualFilename ? '更换本地视频' : '选择本地视频' }}
              </button>
              <input ref="visualInput" hidden type="file" accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm" @change="startVisual" />
              <span v-if="visualFilename" class="min-w-0 break-words text-text-secondary">{{ visualFilename }}</span>
            </div>
            <p v-if="user && !visualFilename" class="text-text-secondary">选择有权处理的文件后，自动开始分析。</p>
            <p v-if="visualLoading" role="status">正在抽取画面、识别文字和生成解读…</p>
            <p v-if="visualError" role="alert" class="text-red-600">{{ visualError }}</p>
            <template v-if="visualResult">
              <ul v-if="visualResult.warnings.length" class="text-text-muted" role="status">
                <li v-for="warning in visualResult.warnings" :key="warning">{{ warning }}</li>
              </ul>
              <section v-if="visualResult.interpretation" class="rounded-lg border border-border-light p-3">
                <h3 class="font-semibold">模型解读（仅基于下列画面）</h3>
                <div class="prose prose-slate prose-sm max-w-none break-words overflow-x-auto summary-prose" v-html="renderMarkdown(visualResult.interpretation)"></div>
              </section>
              <figure v-for="frame in visualResult.frames" :key="frame.seconds" class="rounded-lg border border-border-light p-3">
                <figcaption class="mb-2 font-medium">采样点 {{ frame.seconds }} 秒</figcaption>
                <img :src="'data:image/jpeg;base64,' + frame.image" :alt="`采样点 ${frame.seconds} 秒的画面`" class="max-h-64 max-w-full rounded object-contain" />
                <p class="mt-2 whitespace-pre-wrap break-words">OCR：{{ frame.text === null ? '识别不可用' : frame.text || '未识别到文字' }}</p>
              </figure>
            </template>
          </div>

          <!-- AI 问答 Tab -->
          <div v-show="activeTab === 'qa'">
            <div class="space-y-4">
              <!-- 对话列表 -->
              <div
                ref="chatContainer"
                class="space-y-4 max-h-[400px] overflow-y-auto pr-1"
              >
                <div v-if="chatMessages.length === 0" class="flex flex-col items-center justify-center py-12 text-text-muted">
                  <svg class="w-12 h-12 mb-3 opacity-40" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                  </svg>
                  <p class="text-sm mb-1">向 AI 提问关于这个视频的任何问题</p>
                  <p class="text-xs">例如："这个视频的核心观点是什么？"</p>
                </div>
                <div
                  v-for="(msg, idx) in chatMessages"
                  :key="idx"
                  :class="[
                    'flex',
                    msg.role === 'user' ? 'justify-end' : 'justify-start'
                  ]"
                >
                  <div
                    :class="[
                      'max-w-[80%] px-4 py-2.5 rounded-2xl text-sm leading-relaxed',
                      msg.role === 'user'
                        ? 'bg-primary text-white rounded-br-md'
                        : 'bg-bg-section text-text-primary rounded-bl-md border border-border-light'
                    ]"
                  >
                    <div v-if="msg.role === 'assistant'" class="prose prose-slate prose-sm max-w-none break-words overflow-x-auto summary-prose" v-html="renderMarkdown(msg.content)"></div>
                    <span v-else>{{ msg.content }}</span>
                    <details v-if="msg.sources?.length" class="mt-2 text-xs">
                      <summary class="cursor-pointer text-primary">检索到的字幕片段（{{ msg.sources.length }}）</summary>
                      <ul class="mt-2 space-y-2">
                        <li v-for="(source, index) in msg.sources" :key="index" class="break-words">
                          <strong>{{ formatTime(source.start) }} – {{ formatTime(source.end) }}</strong>
                          <p>{{ source.text }}</p>
                        </li>
                      </ul>
                    </details>
                    <span
                      v-if="msg.role === 'assistant' && msg.loading"
                      class="inline-block w-1.5 h-4 bg-primary/60 rounded-sm animate-pulse ml-0.5 align-text-bottom"
                    ></span>
                  </div>
                </div>
              </div>

              <!-- 输入区域 -->
              <div class="flex gap-2 pt-3 border-t border-border-light">
                <input
                  v-model="chatInput"
                  @keydown.enter.prevent="sendQuestion"
                  type="text"
                  placeholder="输入你的问题..."
                  class="flex-1 h-11 px-4 rounded-xl border border-border bg-white text-sm text-text-primary placeholder:text-text-muted focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary transition-all"
                  :disabled="chatLoading"
                />
                <button
                  @click="sendQuestion"
                  :disabled="!chatInput.trim() || chatLoading"
                  class="h-11 px-5 rounded-xl bg-primary hover:bg-primary-dark text-white text-sm font-medium transition-all disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer flex items-center gap-1.5"
                >
                  <svg v-if="chatLoading" class="animate-spin w-4 h-4" fill="none" viewBox="0 0 24 24">
                    <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                    <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  <svg v-else class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                  </svg>
                  发送
                </button>
              </div>
            </div>
          </div>
        </div>
  </div>
</template>

<script setup>
import { computed, ref, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { renderMarkdown } from '../api/renderMarkdown.js'
import { buildSubtitleReport, reportCues } from '../api/subtitleReport.mjs'
import { Transformer } from 'markmap-lib'
import { Markmap } from 'markmap-view'
import { summarizeVideo, summarizeUpload, chatWithVideo, analyzeVideoVisual } from '../api/summarize.js'

const props = defineProps({
  videoUrl: { type: String, required: true },
  videoTitle: { type: String, default: '' },
  user: { type: Object, default: null },
})
const emit = defineEmits(['loading-change', 'need-login', 'need-vip'])

const tabs = [
  { key: 'summary', label: '总结摘要', icon: '📝' },
  { key: 'subtitle', label: '字幕文本', icon: '📄' },
  { key: 'mindmap', label: '思维导图', icon: '🧠' },
  { key: 'qa', label: 'AI 问答', icon: '💬' },
  { key: 'report', label: '字幕报告', icon: '📋' },
  { key: 'visual', label: '视觉分析', icon: '🖼️' },
]

const activeTab = ref('summary')
const loading = ref(false)
const loadingMessage = ref('正在提取视频字幕...')

const summaryText = ref('')
const subtitleData = ref({ segments: [], has_subtitle: false })
const subtitleSource = computed(() => ({
  transcribed: '本地转录', manual: '人工字幕', auto: '自动字幕',
})[subtitleData.value.subtitle_type] || '平台字幕')
const reportKeyword = ref('')
const currentReportCues = computed(() => reportCues(subtitleData.value.segments))
const reportText = computed(() => buildSubtitleReport(currentReportCues.value, {
  title: props.videoTitle,
  source: [subtitleSource.value, subtitleData.value.language].filter(Boolean).join(' · '),
  keyword: reportKeyword.value,
  formatTime,
}))

function downloadReport() {
  if (!reportText.value) return
  triggerDownload(new Blob([reportText.value], { type: 'text/plain;charset=utf-8' }), `${getSafeFilename()} - 字幕报告.txt`)
}

const visualResult = ref(null)
const visualFilename = ref('')
const visualError = ref('')
const visualLoading = ref(false)
const visualScope = new AbortController()

async function startVisual(event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file || visualLoading.value) return
  visualResult.value = null
  visualError.value = ''
  if (!file.size || file.size > 64 * 1024 * 1024) {
    visualError.value = '请选择不超过 64 MiB 的非空视频文件'
    return
  }
  visualFilename.value = file.name
  visualLoading.value = true
  try {
    visualResult.value = await analyzeVideoVisual(file, visualScope.signal)
  } catch (error) {
    if (!visualScope.signal.aborted) visualError.value = error.message
  } finally {
    visualLoading.value = false
  }
}

const subtitleExpanded = ref(false)
const mindmapMarkdown = ref('')
const mindmapSvg = ref(null)
const mindmapContainer = ref(null)
let markmapInstance = null

const chatMessages = ref([])
const chatInput = ref('')
const chatLoading = ref(false)
const chatContainer = ref(null)

const uploadButtonClass = 'rounded-lg bg-primary px-4 py-2 font-medium text-white hover:bg-primary-dark focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:opacity-50'
const transcriptionInput = ref(null)
const visualInput = ref(null)
const transcriptionFilename = ref('')

// 思维导图全屏状态
const isFullscreen = ref(false)

// 字幕下载下拉菜单
const showSubtitleDropdown = ref(false)
const subtitleDropdownRef = ref(null)
const subtitleFormats = [
  { key: 'srt', label: 'SRT 字幕', ext: 'srt' },
  { key: 'vtt', label: 'VTT 字幕', ext: 'vtt' },
  { key: 'txt', label: '纯文本', ext: 'txt' },
]

watch(loading, (val) => {
  emit('loading-change', val)
})

watch(mindmapMarkdown, async (val) => {
  if (val) {
    await nextTick()
    renderMindmap(val)
  }
})

function renderMindmap(md) {
  if (!mindmapSvg.value) return
  try {
    mindmapSvg.value.innerHTML = ''
    const transformer = new Transformer()
    const { root } = transformer.transform(md)
    markmapInstance = Markmap.create(mindmapSvg.value, { autoFit: true }, root)
  } catch (e) {
    console.warn('思维导图渲染失败:', e)
  }
}

function formatTime(seconds) {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  return `${m}:${String(s).padStart(2, '0')}`
}

// ===== 思维导图全屏 =====
function toggleFullscreen() {
  if (!mindmapContainer.value) return

  if (!isFullscreen.value) {
    if (mindmapContainer.value.requestFullscreen) {
      mindmapContainer.value.requestFullscreen()
    } else if (mindmapContainer.value.webkitRequestFullscreen) {
      mindmapContainer.value.webkitRequestFullscreen()
    }
  } else {
    if (document.exitFullscreen) {
      document.exitFullscreen()
    } else if (document.webkitExitFullscreen) {
      document.webkitExitFullscreen()
    }
  }
}

function onFullscreenChange() {
  isFullscreen.value = !!document.fullscreenElement
  nextTick(() => {
    if (markmapInstance) {
      markmapInstance.fit()
    }
  })
}

// ===== 构建可导出的纯 SVG（将 foreignObject 替换为 text） =====
function buildExportableSvg() {
  if (!mindmapSvg.value) return null

  const cloned = mindmapSvg.value.cloneNode(true)

  cloned.querySelectorAll('[transform]').forEach(el => {
    const t = el.getAttribute('transform')
    if (t && t.includes('NaN')) {
      el.setAttribute('transform', 'translate(0,0) scale(1)')
    }
  })

  cloned.querySelectorAll('foreignObject').forEach(fo => {
    const textContent = fo.textContent?.trim() || ''
    if (!textContent) { fo.remove(); return }

    const x = parseFloat(fo.getAttribute('x')) || 0
    const y = parseFloat(fo.getAttribute('y')) || 0
    const h = parseFloat(fo.getAttribute('height')) || 20

    const textEl = document.createElementNS('http://www.w3.org/2000/svg', 'text')
    textEl.setAttribute('x', String(x + 4))
    textEl.setAttribute('y', String(y + h / 2 + 5))
    textEl.setAttribute('font-size', '14')
    textEl.setAttribute('font-family', 'sans-serif')
    textEl.setAttribute('fill', '#333')
    textEl.setAttribute('dominant-baseline', 'middle')
    textEl.textContent = textContent

    fo.parentNode.replaceChild(textEl, fo)
  })

  return cloned
}

function serializeSvg(svgEl) {
  const serializer = new XMLSerializer()
  let svgString = serializer.serializeToString(svgEl)

  if (!svgString.includes('xmlns=')) {
    svgString = svgString.replace('<svg', '<svg xmlns="http://www.w3.org/2000/svg"')
  }

  const styles = document.querySelectorAll('style')
  let markmapCss = ''
  styles.forEach(s => {
    if (s.textContent.includes('.markmap')) {
      markmapCss += s.textContent
    }
  })
  if (markmapCss) {
    svgString = svgString.replace('>', `><defs><style>${markmapCss}</style></defs>`)
  }

  return svgString
}

// ===== 获取思维导图完整内容边界（不受用户缩放/平移影响） =====
function getContentBBox() {
  const svgEl = mindmapSvg.value
  const gRoot = svgEl.querySelector('g')
  if (gRoot) {
    try {
      const bbox = gRoot.getBBox()
      if (bbox.width > 0 && bbox.height > 0) {
        const transform = gRoot.getAttribute('transform') || ''
        const translateMatch = transform.match(/translate\(\s*([-\d.e]+)\s*[,\s]\s*([-\d.e]+)\s*\)/)
        const scaleMatch = transform.match(/scale\(\s*([-\d.e]+)/)
        const tx = translateMatch ? parseFloat(translateMatch[1]) : 0
        const ty = translateMatch ? parseFloat(translateMatch[2]) : 0
        const sc = scaleMatch ? parseFloat(scaleMatch[1]) : 1
        return {
          x: bbox.x * sc + tx,
          y: bbox.y * sc + ty,
          width: bbox.width * sc,
          height: bbox.height * sc,
        }
      }
    } catch {}
  }
  try {
    const bbox = svgEl.getBBox()
    if (bbox.width > 0 && bbox.height > 0) return bbox
  } catch {}
  return { x: 0, y: 0, width: 800, height: 600 }
}

// ===== 为导出 SVG 设置完整内容的 viewBox =====
function setFullViewBox(svgClone) {
  const dims = getContentBBox()
  const padding = 60
  const vx = dims.x - padding
  const vy = dims.y - padding
  const vw = dims.width + padding * 2
  const vh = dims.height + padding * 2
  svgClone.setAttribute('viewBox', `${vx} ${vy} ${vw} ${vh}`)
  svgClone.setAttribute('width', String(vw))
  svgClone.setAttribute('height', String(vh))
  return { vw, vh }
}

// ===== 思维导图下载 PNG（4K 超清，完整内容） =====
async function downloadMindmapPng() {
  if (!mindmapSvg.value) return

  const exportSvg = buildExportableSvg()
  if (!exportSvg) return

  const { vw, vh } = setFullViewBox(exportSvg)
  const scale = Math.max(4, Math.ceil(3840 / vw))

  let svgString = serializeSvg(exportSvg)

  const canvas = document.createElement('canvas')
  canvas.width = vw * scale
  canvas.height = vh * scale
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#ffffff'
  ctx.fillRect(0, 0, canvas.width, canvas.height)

  const img = new Image()
  const blob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' })
  const url = URL.createObjectURL(blob)

  return new Promise((resolve) => {
    img.onload = () => {
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
      URL.revokeObjectURL(url)
      canvas.toBlob((pngBlob) => {
        if (pngBlob) {
          triggerDownload(pngBlob, getSafeFilename() + ' - 思维导图.png')
        }
        resolve()
      }, 'image/png')
    }
    img.onerror = () => {
      URL.revokeObjectURL(url)
      alert('PNG 导出失败，请使用 SVG 下载')
      resolve()
    }
    img.src = url
  })
}

// ===== 思维导图下载 SVG（完整内容，不受视口影响） =====
function downloadMindmapSvg() {
  if (!mindmapSvg.value) return

  const cloned = mindmapSvg.value.cloneNode(true)
  cloned.querySelectorAll('[transform]').forEach(el => {
    const t = el.getAttribute('transform')
    if (t && t.includes('NaN')) {
      el.setAttribute('transform', 'translate(0,0) scale(1)')
    }
  })

  setFullViewBox(cloned)

  const svgString = serializeSvg(cloned)
  const blob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' })
  triggerDownload(blob, getSafeFilename() + ' - 思维导图.svg')
}

// ===== 字幕文件下载 =====
function downloadSubtitle(format) {
  showSubtitleDropdown.value = false
  const segments = subtitleData.value.segments
  if (!segments || segments.length === 0) return

  let content = ''
  let ext = format
  const filename = getSafeFilename()

  if (format === 'srt') {
    content = segmentsToSrt(segments)
  } else if (format === 'vtt') {
    content = segmentsToVtt(segments)
  } else {
    content = segmentsToTxt(segments)
  }

  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
  triggerDownload(blob, `${filename} - 字幕.${ext}`)
}

function segmentsToSrt(segments) {
  return segments.map((seg, i) => {
    const start = formatSrtTime(seg.start)
    const end = formatSrtTime(seg.end)
    return `${i + 1}\n${start} --> ${end}\n${seg.text}\n`
  }).join('\n')
}

function segmentsToVtt(segments) {
  const header = 'WEBVTT\n\n'
  const body = segments.map((seg) => {
    const start = formatVttTime(seg.start)
    const end = formatVttTime(seg.end)
    return `${start} --> ${end}\n${seg.text}\n`
  }).join('\n')
  return header + body
}

function segmentsToTxt(segments) {
  return segments.map((seg) => seg.text).join('\n')
}

function formatSrtTime(seconds) {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  const ms = Math.round((seconds % 1) * 1000)
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')},${String(ms).padStart(3, '0')}`
}

function formatVttTime(seconds) {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  const ms = Math.round((seconds % 1) * 1000)
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}.${String(ms).padStart(3, '0')}`
}

// ===== 通用工具函数 =====
function getSafeFilename() {
  return (props.videoTitle || '视频').replace(/[\\/*?:"<>|]/g, '_').substring(0, 80)
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

function handleClickOutside(e) {
  if (subtitleDropdownRef.value && !subtitleDropdownRef.value.contains(e.target)) {
    showSubtitleDropdown.value = false
  }
}

const quotaInfo = ref(null)

const canTranscribe = ref(false)
const summaryTaskMessage = ref('')
const summaryRetryable = ref(false)
const summaryScope = new AbortController()

function uploadForTranscription(event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file) return
  if (!file.size || file.size > 64 * 1024 * 1024) {
    summaryTaskMessage.value = '请选择不超过 64 MiB 的非空音频或视频文件'
    return
  }
  startSummarize(file)
}

async function startSummarize(file, retry = false) {
  if (loading.value) return
  summaryTaskMessage.value = ''
  summaryRetryable.value = false
  subtitleData.value = { segments: [], has_subtitle: false }
  reportKeyword.value = ''
  chatMessages.value = []
  loading.value = true
  summaryText.value = ''
  mindmapMarkdown.value = ''
  quotaInfo.value = null
  if (!file) canTranscribe.value = false
  transcriptionFilename.value = file?.name || ''
  loadingMessage.value = file ? '正在上传并在本机转录语音…' : '正在提取视频字幕...'

  try {
    const callbacks = {
      task: (data) => {
        if (JSON.parse(data).status === 'restored') summaryTaskMessage.value = '已恢复上次总结，本次不扣额度'
      },
      subtitle: (data) => {
        try {
          subtitleData.value = JSON.parse(data)
          if (subtitleData.value.has_subtitle) {
            loadingMessage.value = 'AI 正在分析视频内容...'
          }
        } catch (e) { /* ignore parse error */ }
      },
      summary: (data) => {
        try { summaryText.value += JSON.parse(data) } catch { summaryText.value += data }
      },
      mindmap: (data) => {
        try {
          const parsed = JSON.parse(data)
          mindmapMarkdown.value = parsed.markdown || ''
          loadingMessage.value = file ? '摘要和导图已生成，正在收尾…' : '摘要和导图已生成，正在完成处理…'
        } catch (e) { /* ignore parse error */ }
      },
      quota: (data) => {
        try { quotaInfo.value = JSON.parse(data) } catch {}
      },
      done: () => {
        loading.value = false
      },
      error: (data) => {
        loading.value = false
        try {
          const parsed = JSON.parse(data)
          if (parsed.need_login) {
            emit('need-login')
            return
          }
          if (parsed.need_vip) {
            emit('need-vip')
            return
          }
          if (parsed.retryable) {
            summaryTaskMessage.value = parsed.message
            summaryRetryable.value = true
            return
          }
          if (parsed.can_transcribe) {
            canTranscribe.value = true
            return
          }
          alert(parsed.message || '总结失败')
        } catch (e) {
          alert('总结失败: ' + data)
        }
      },
    }
    if (file) await summarizeUpload(file, callbacks)
    else await summarizeVideo(props.videoUrl, 'zh', callbacks, { retry, signal: summaryScope.signal })
  } catch (err) {
    if (summaryScope.signal.aborted) return
    summaryTaskMessage.value = '总结连接中断：' + err.message
    summaryRetryable.value = !file
  } finally {
    loading.value = false
  }
}

async function sendQuestion() {
  const question = chatInput.value.trim()
  if (!question || chatLoading.value) return

  chatInput.value = ''
  chatMessages.value.push({ role: 'user', content: question })

  chatMessages.value.push({ role: 'assistant', content: '', loading: true, sources: [] })
  const aiMessage = chatMessages.value.at(-1)
  chatLoading.value = true

  let pendingText = ''
  let frame = null
  function flushAnswer() {
    if (frame !== null) cancelAnimationFrame(frame)
    frame = null
    if (!pendingText) return
    const container = chatContainer.value
    const atBottom = !container || container.scrollHeight - container.scrollTop - container.clientHeight < 48
    aiMessage.content += pendingText
    pendingText = ''
    if (atBottom) scrollChatToBottom()
  }

  scrollChatToBottom()
  try {
    await chatWithVideo(
      subtitleData.value.subtitle_type === 'transcribed' ? '' : props.videoUrl,
      question,
      subtitleData.value.full_text || '',
      {
        answer: (data) => {
          try { pendingText += JSON.parse(data) } catch { pendingText += data }
          if (frame === null) frame = requestAnimationFrame(flushAnswer)
        },
        sources: (data) => {
          flushAnswer()
          aiMessage.sources = JSON.parse(data)
        },
        error: (data) => {
          flushAnswer()
          let message = '回答失败'
          try { message = JSON.parse(data).message || message } catch {}
          aiMessage.content += (aiMessage.content ? '\n\n' : '') + '❌ ' + message
        },
      }
    )
  } catch (err) {
    flushAnswer()
    aiMessage.content += (aiMessage.content ? '\n\n' : '') + '❌ 请求失败: ' + err.message
  } finally {
    flushAnswer()
    aiMessage.loading = false
    chatLoading.value = false
  }
}

function scrollChatToBottom() {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight
    }
  })
}

onMounted(() => {
  startSummarize()
  document.addEventListener('fullscreenchange', onFullscreenChange)
  document.addEventListener('webkitfullscreenchange', onFullscreenChange)
  document.addEventListener('click', handleClickOutside)
})

onBeforeUnmount(() => {
  summaryScope.abort()
  visualScope.abort()
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  document.removeEventListener('webkitfullscreenchange', onFullscreenChange)
  document.removeEventListener('click', handleClickOutside)
})
</script>

<style scoped>
/* 总结摘要 Markdown 排版定制 */
.summary-prose :deep(h1) {
  font-size: 1.25rem;
  font-weight: 700;
  margin-top: 1.5rem;
  margin-bottom: 0.75rem;
  color: var(--color-text-primary);
  padding-bottom: 0.5rem;
  border-bottom: 2px solid var(--color-primary-light);
}
.summary-prose :deep(h2) {
  font-size: 1.125rem;
  font-weight: 700;
  margin-top: 1.5rem;
  margin-bottom: 0.75rem;
  color: var(--color-text-primary);
  padding-bottom: 0.5rem;
  border-bottom: 1px solid var(--color-border-light);
}
.summary-prose :deep(h3) {
  font-size: 1rem;
  font-weight: 600;
  margin-top: 1.25rem;
  margin-bottom: 0.5rem;
  color: var(--color-text-primary);
}
.summary-prose :deep(p) {
  margin-bottom: 0.75rem;
  line-height: 1.8;
  color: var(--color-text-primary);
}
.summary-prose :deep(ul), .summary-prose :deep(ol) {
  margin-bottom: 0.75rem;
  padding-left: 1.5rem;
}
.summary-prose :deep(li) {
  margin-bottom: 0.35rem;
  line-height: 1.8;
}
.summary-prose :deep(li::marker) {
  color: var(--color-primary);
}
.summary-prose :deep(strong) {
  color: var(--color-text-primary);
  font-weight: 600;
}
.summary-prose :deep(hr) {
  margin: 1.5rem 0;
  border-color: var(--color-border-light);
}
.summary-prose :deep(blockquote) {
  border-left: 3px solid var(--color-primary);
  padding-left: 1rem;
  color: var(--color-text-secondary);
  font-style: normal;
  margin: 1rem 0;
  background: var(--color-bg-section);
  border-radius: 0 8px 8px 0;
  padding: 0.75rem 1rem;
}
.summary-prose :deep(code) {
  background: var(--color-bg-section);
  padding: 0.15rem 0.4rem;
  border-radius: 4px;
  font-size: 0.85em;
  color: var(--color-primary-dark);
  font-weight: 500;
}
.summary-prose :deep(pre) {
  background: #1e293b;
  color: #e2e8f0;
  border-radius: 8px;
  padding: 1rem;
  overflow-x: auto;
  margin: 1rem 0;
}
.summary-prose :deep(pre code) {
  background: none;
  padding: 0;
  color: inherit;
  font-weight: normal;
}
.summary-prose :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 1rem 0;
  font-size: 0.875rem;
}
.summary-prose :deep(th) {
  background: var(--color-bg-section);
  padding: 0.5rem 0.75rem;
  text-align: left;
  font-weight: 600;
  border-bottom: 2px solid var(--color-border);
}
.summary-prose :deep(td) {
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid var(--color-border-light);
}
.summary-prose :deep(a) {
  color: var(--color-primary);
  text-decoration: none;
}
.summary-prose :deep(a:hover) {
  text-decoration: underline;
}

/* 思维导图：确保 markmap 的 foreignObject 文字正常显示 */
.mindmap-wrapper :deep(.markmap-foreign) {
  display: inline-block !important;
}
.mindmap-wrapper :deep(foreignObject) {
  overflow: visible !important;
}
.mindmap-wrapper :deep(foreignObject div) {
  font: 300 16px/20px sans-serif;
  color: #333;
}

/* 思维导图全屏样式 */
.mindmap-fullscreen {
  position: fixed !important;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 40;
  border-radius: 0 !important;
  border: none !important;
  background: #ffffff;
}
</style>
