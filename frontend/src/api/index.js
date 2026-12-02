import axios from 'axios'
import * as mock from '@/mock/dashboard'

// ============================================================
// 数据源开关：改 .env.local 的 VUE_APP_DATA_SOURCE，不用动代码
//   'mock'  : D1~D2，读本地假数据，不等 C（默认）
//   'api'   : D3 起，走 vue.config.js 代理到 C 的 FastAPI
//   'planb' : 后端没做完的兜底，读 public/mock/dashboard.json
// 想临时硬切，也可以直接改下面这行的默认值
// ============================================================
export const DATA_SOURCE = process.env.VUE_APP_DATA_SOURCE || 'mock'

// D2 验收用：VUE_APP_FORCE_EMPTY=1 时所有 Mock 返回空，专测「空数据不白屏」
// D2 验收用：VUE_APP_FAIL_ONE=/views,/ranking 时指定接口抛错，专测「部分降级」
// ⚠️ 两个开关验完都要关掉并重启，别带着它们进 D3 联调
const FORCE_EMPTY = process.env.VUE_APP_FORCE_EMPTY === '1'
const FAIL_LIST = (process.env.VUE_APP_FAIL_ONE || '')
  .split(',').map(s => s.trim()).filter(Boolean)

// Mock 是瞬时返回的：loading 会在同一次渲染批次里被设 true 又设 false，
// 骨架屏与按钮「加载中…」根本来不及显示，点刷新就像死了一样。
// 给 mock 模式加一点最小延迟（默认 400ms），让加载态真的可见。
// 仅 mock 生效，真实接口 / planb 不受影响；设 0 可关掉。
const MOCK_DELAY = Math.max(0, Number(process.env.VUE_APP_MOCK_DELAY ?? 400) || 0)

const http = axios.create({ baseURL: '/api/v1', timeout: 8000 })

// 检查后端业务响应，code 必须等于 0
function unwrapBody(res) {
  const body = res && res.data

  if (!body || body.code !== 0) {
    throw new Error(
      (body && (body.msg || body.detail)) || '接口返回异常'
    )
  }

  return body
}

// 提取统一响应中的 data
function unwrap(res) {
  return unwrapBody(res).data
}

// ---------- 字段适配层：后端字段名 → 页面视图模型 ----------
// 契约变了只改这里，组件一行都不用动。字段名在 D1 下午和 C 定死。
function adaptVarieties(list = []) {
  return list.map(v => ({ code: v.code || v.variety_code, name: v.name || v.variety_name }))
}
function adaptOverview(d = {}) {
  return {
    variety: d.variety || '',
    date: d.date || null,
    requestedDate: d.requestedDate || null,

    bull: d.bull ?? 0,
    bear: d.bear ?? 0,
    flat: d.flat ?? 0,

    institutions: d.institutionCount ?? d.institutions ?? d.total ?? null,
    reports: d.reportCount ?? d.reports ?? null,

    parseRate: d.parseRate ?? null,
    index: d.consensusIndex ?? d.index ?? null,

    // 后端 delta 是数字，不是对象
    delta: typeof d.delta === 'number' ? d.delta : null,

    closePrice: d.closePrice ?? null,
    changePct: d.changePct ?? null,

    updatedAt: d.updatedAt ?? null
  }
}
function adaptViews(d = {}) {
  // 兼容后端 groups 嵌套结构和原来的 Mock 结构
  const groups = d.groups || d

  const adapt = list => (list || []).map(v => ({
    ...v,

    org: v.institution || v.org || '',
    reportId: v.reportId || v.report_id || '',

    title: v.title || '',
    direction: v.direction || '',
    confidence: v.confidence ?? null,
    horizon: v.horizon || '',
    reason: v.reason || '',
    evidence: v.evidence || '',

    url: v.sourceUrl || v.url || v.source_url || ''
  }))

  return {
    date: d.date || null,
    requestedDate: d.requestedDate || null,
    variety: d.variety || '',
    total: d.total ?? null,

    bull: adapt(groups.bull),
    bear: adapt(groups.bear),
    neutral: adapt(groups.flat || groups.neutral)
  }
}
function adaptHistory(data = {}) {
  // 兼容 Mock 原来的对象数组结构
  if (Array.isArray(data)) {
    return data.map(d => ({
      date: d.date,
      bull: d.bull ?? 0,
      bear: d.bear ?? 0,
      flat: d.flat ?? 0,
      reports: d.reports ?? d.report_count ?? null,
      price: d.price ?? null,
      index: d.index ?? d.consensusIndex ?? null
    }))
  }

  // 后端真实接口：并行数组转为对象数组
  const dates = data.dates || []

  return dates.map((date, i) => ({
    date,
    bull: data.bull?.[i] ?? 0,
    bear: data.bear?.[i] ?? 0,
    flat: data.flat?.[i] ?? 0,
    reports: data.reports?.[i] ?? null,
    price: data.price?.[i] ?? null,
    index: data.index?.[i] ?? null
  }))
}
function adaptRanking(d = {}) {
  const pick = key => (d[key] || []).map(v => ({
    name: v.name || v.variety_name,
    value: Number(v.value ?? v.consensus_index)
  }))
  return { bull: pick('bull'), bear: pick('bear') }
}
function adaptRankingList(list = []) {
  return list.map(v => ({
    name: v.name || v.variety,
    value: Number(v.consensusIndex ?? v.consensus_index)
  }))
}
// ---------- Plan B：B 用 Python 导出的静态 JSON ----------
let planBCache = null
async function planB() {
  if (!planBCache) {
    const { data } = await axios.get('/mock/dashboard.json')
    planBCache = data
  }
  return planBCache
}

function clone(v) {
  return JSON.parse(JSON.stringify(v))
}

// ---------- D2 验收辅助：造空数据 / 造单接口失败 ----------
const EMPTY = {
  varieties: [],
  overview: {},
  views: { bull: [], bear: [], neutral: [] },
  history: [],
  ranking: { bull: [], bear: [] }
}
function mockData(key, build) {
  return FORCE_EMPTY ? clone(EMPTY[key]) : clone(build())
}
async function simulate(label, build) {
  if (MOCK_DELAY) await new Promise(r => setTimeout(r, MOCK_DELAY))
  if (DATA_SOURCE === 'mock' && FAIL_LIST.includes(label)) {
    throw new Error('模拟失败（' + label + '）')
  }
  return build()
}

// ---------- 5 个接口（与 docs/接口约定.md 一一对应） ----------
export async function getVarieties() {
  if (DATA_SOURCE === 'mock') {
    return simulate('/varieties', () => mockData('varieties', () => mock.varieties))
  }
  if (DATA_SOURCE === 'planb') return adaptVarieties((await planB()).varieties)
  return adaptVarieties(unwrap(await http.get('/varieties')))
}

export async function getOverview(params = {}) {
  if (DATA_SOURCE === 'mock') {
    return simulate('/overview', () =>
      mockData('overview', () => adaptOverview(mock.buildOverview(params.variety, params.date))))
  }
  if (DATA_SOURCE === 'planb') return adaptOverview((await planB()).overview)
  return adaptOverview(unwrap(await http.get('/overview', { params })))
}

export async function getViews(params = {}) {
  if (DATA_SOURCE === 'mock') {
    return simulate('/views', () =>
      mockData('views', () => adaptViews(mock.buildViews(params.variety, params.date))))
  }
  if (DATA_SOURCE === 'planb') return adaptViews((await planB()).views)
  return adaptViews(unwrap(await http.get('/views', { params })))
}

export async function getHistory(params = {}) {
  if (DATA_SOURCE === 'mock') {
    return simulate('/history', () =>
      mockData('history', () => adaptHistory(mock.buildHistory(params.variety, params.start, params.end))))
  }
  if (DATA_SOURCE === 'planb') return adaptHistory((await planB()).history)
  return adaptHistory(unwrap(await http.get('/history', { params })))
}

export async function getRanking(params = {}) {
  // Mock 模式
  if (DATA_SOURCE === 'mock') {
    return simulate('/ranking', () =>
      mockData(
        'ranking',
        () => adaptRanking(mock.buildRanking(params.variety, params.date))
      )
    )
  }

  // Plan B 模式
  if (DATA_SOURCE === 'planb') {
    return adaptRanking((await planB()).ranking)
  }

  // 真实 API：分别请求看多和看空
  const [bullRes, bearRes] = await Promise.all([
    http.get('/ranking', {
      params: {
        date: params.date,
        type: 'bull',
        limit: params.limit || 10
      }
    }),
    http.get('/ranking', {
      params: {
        date: params.date,
        type: 'bear',
        limit: params.limit || 10
      }
    })
  ])

  // 必须先检查完整响应，不能直接 unwrap
  const bullBody = unwrapBody(bullRes)
  const bearBody = unwrapBody(bearRes)

  return {
    date: bullBody.date || bearBody.date || null,

    requestedDate:
      bullBody.requestedDate ||
      bearBody.requestedDate ||
      params.date ||
      null,

    bull: adaptRankingList(bullBody.data || []),
    bear: adaptRankingList(bearBody.data || [])
  }
}