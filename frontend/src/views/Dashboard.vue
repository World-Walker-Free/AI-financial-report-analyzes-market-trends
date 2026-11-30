<template>
  <div class="app-shell">
    <div class="topline"></div>

    <FilterBar
      :varieties="varieties" :variety="variety" :date="date" :range="range"
      :institution="institution" :updated-at="updatedAt" :loading="loading"
      :active-nav="activeNav"
      @change="onFilter" @navigate="activeNav = $event" @refresh="loadAll()"
    />

    <div v-if="error" class="err-bar">
      {{ error }}
      <button @click="loadAll()">重试</button>
      <button @click="error = ''">关闭</button>
    </div>
    <div v-if="toast" class="toast"><i class="dot-live"></i>{{ toast }}</div>

    <!-- 修改④：市场概览原有内容完整保留，仅放入条件容器；其组件和数据接口不变 -->
    <template v-if="activeNav === 'overview'">
      <KpiCards :overview="overview" />
      <main>
        <div class="col-left">
          <div class="row1">
            <!-- overview.date 是接口返回的实际数据日期，可能早于用户选择日期（如周末） -->
            <Gauge :value="overview.index" :date="overview.date" :loading="loading" />
            <ViewColumns :views="views" :institution="institution" :loading="loading" />
          </div>
          <HistoryTable :history="history" :loading="loading" />
          <TrendChart :history="history" :loading="loading" />
        </div>
        <aside>
          <RankingPanel type="bull" :list="ranking.bull" :loading="loading" />
          <RankingPanel type="bear" :list="ranking.bear" :loading="loading" />
        </aside>
      </main>
    </template>

    <!-- 修改⑤：机构观点页复用原有 ViewColumns，避免复制一套机构数据和筛选逻辑 -->
    <section v-else-if="activeNav === 'institutions'" class="sub-page">
      <div class="page-heading">
        <div><h2>机构观点</h2><p>按当前品种、查询日期和机构方向筛选观点</p></div>
        <span>查询日期：{{ date }} · 数据日期：{{ overview.date || '--' }}</span>
      </div>
      <KpiCards :overview="overview" />
      <ViewColumns :views="views" :institution="institution" :loading="loading" />
    </section>

    <!-- 修改⑥：品种排行页复用已有排行图表组件，后续可继续增加品种维度筛选 -->
    <section v-else-if="activeNav === 'ranking'" class="sub-page">
      <div class="page-heading">
        <div><h2>品种排行</h2><p>按一致性预期指数展示看多和看空品种</p></div>
        <span>数据日期：{{ overview.date || '--' }}</span>
      </div>
      <div class="page-grid two-cols">
        <RankingPanel type="bull" :list="ranking.bull" :loading="loading" />
        <RankingPanel type="bear" :list="ranking.bear" :loading="loading" />
      </div>
    </section>

    <!-- 修改⑦：当前接口契约没有研报分页列表接口，因此先展示当前筛选结果中的研报溯源入口；
         不伪造研报标题、作者或总量。接入列表 API 后可在此替换为分页表格。 -->
    <section v-else-if="activeNav === 'reports'" class="sub-page">
      <div class="page-heading">
        <div><h2>研报库</h2><p>当前品种与日期下，已解析观点对应的原文入口</p></div>
        <span>查询日期：{{ date }}</span>
      </div>
      <div class="card report-card">
        <div class="report-head"><strong>研报溯源</strong><span>当前筛选结果 {{ reportItems.length }} 条观点记录</span></div>
        <div v-if="reportItems.length" class="report-list">
          <div v-for="(item, index) in reportItems" :key="item.reportId + '-' + index" class="report-row">
            <div><strong>{{ item.title || item.org }}</strong><small>{{ item.org }} · {{ item.directionLabel }} · {{ item.reportId }}</small></div>
            <a :href="item.url" target="_blank" rel="noopener">查看原文</a>
          </div>
        </div>
        <div v-else class="page-empty">当前筛选条件下暂无可展示的研报记录</div>
      </div>
    </section>

    <StatusBar :overview="overview" />
  </div>
</template>

<script>
import FilterBar from '@/components/FilterBar.vue'
import KpiCards from '@/components/KpiCards.vue'
import Gauge from '@/components/Gauge.vue'
import ViewColumns from '@/components/ViewColumns.vue'
import HistoryTable from '@/components/HistoryTable.vue'
import TrendChart from '@/components/TrendChart.vue'
import RankingPanel from '@/components/RankingPanel.vue'
import StatusBar from '@/components/StatusBar.vue'
import { getVarieties, getOverview, getViews, getHistory, getRanking } from '@/api'

export default {
  name: 'Dashboard',
  components: { FilterBar, KpiCards, Gauge, ViewColumns, HistoryTable, TrendChart, RankingPanel, StatusBar },
  data() {
    return {
      activeNav: 'overview', // 修改⑨：导航状态放在父页面，筛选和数据状态跨页面共享
      loading: false, error: '', toast: '', toastTimer: null,
      refreshSeq: 0, requestSeq: 0,
      variety: 'RB2405', date: '2024-03-29', institution: 'all',
      range: { start: '2024-03-01', end: '2024-03-29', min: '2024-03-18' },
      updatedAt: '--', varieties: [], overview: {},
      views: { bull: [], bear: [], neutral: [] }, history: [],
      ranking: { bull: [], bear: [] }
    }
  },
  computed: {
    // 从当前观点数据生成溯源列表；没有列表 API 的情况下只呈现已取得的记录
    reportItems() {
      const groups = [
        { key: 'bull', label: '看多', items: this.views.bull || [] },
        { key: 'bear', label: '看空', items: this.views.bear || [] },
        { key: 'neutral', label: '看平', items: this.views.neutral || [] }
      ]
      return groups.flatMap(group => group.items.map(item => ({
        ...item, directionLabel: group.label,
        title: item.title || item.org, url: item.url || item.sourceUrl || '#'
      })))
    }
  },
  mounted() { this.loadAll(true) },
  beforeDestroy() { if (this.toastTimer) clearTimeout(this.toastTimer) },
  methods: {
    onFilter({ key, value }) {
      this[key] = value
      this.loadAll(true)
    },
    showToast(text) {
      this.toast = text
      if (this.toastTimer) clearTimeout(this.toastTimer)
      this.toastTimer = setTimeout(() => { this.toast = '' }, 1800)
    },
    async loadAll(silent = false) {
      const seq = ++this.requestSeq
      this.loading = true
      this.error = ''
      const params = { variety: this.variety, date: this.date, start: this.range.start,
        end: this.date, institution: this.institution }
      const tasks = [
        { label: '/varieties', run: () => getVarieties(), apply: v => { this.varieties = v || [] } },
        { label: '/overview', run: () => getOverview(params), apply: v => { this.overview = v || {} } },
        { label: '/views', run: () => getViews(params), apply: v => { this.views = v || { bull: [], bear: [], neutral: [] } } },
        { label: '/history', run: () => getHistory(params), apply: v => { this.history = v || [] } },
        { label: '/ranking', run: () => getRanking(params), apply: v => { this.ranking = v || { bull: [], bear: [] } } }
      ]
      const settled = await Promise.allSettled(tasks.map(t => t.run()))
      if (seq !== this.requestSeq) return
      const failed = []
      settled.forEach((r, i) => {
        if (r.status === 'fulfilled') tasks[i].apply(r.value)
        else failed.push(tasks[i].label)
      })
      if (failed.length) {
        this.error = `${failed.join('、')} 未返回；其余数据已更新，未返回的区块保留上一次数据`
      } else {
        this.refreshSeq++
        this.updatedAt = new Date().toLocaleTimeString('zh-CN', { hour12: false })
        if (!silent) this.showToast(`数据已刷新 · ${this.updatedAt} · 第 ${this.refreshSeq} 次`)
      }
      this.loading = false
    }
  }
}
</script>
