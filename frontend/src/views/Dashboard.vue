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
        <span>数据日期：{{ ranking.date || '--' }}</span>
      </div>
      <div class="page-grid two-cols">
        <RankingPanel type="bull" :list="ranking.bull" :loading="loading" />
        <RankingPanel type="bear" :list="ranking.bear" :loading="loading" />
      </div>
    </section>

    
<!-- 研报库：展示当前筛选条件下已解析观点对应的研报溯源信息 -->
<section v-else-if="activeNav === 'reports'" class="sub-page">
  <div class="page-heading">
    <div>
      <h2>研报库</h2>
      <p>当前品种与日期下，已解析观点对应的原文入口</p>
    </div>
    <span>查询日期：{{ date || '--' }}</span>
  </div>

  <div class="card report-card">
    <div class="report-head">
      <strong>研报溯源</strong>
      <span>当前筛选结果 {{ reportItems.length }} 条观点记录</span>
    </div>

    <div v-if="reportItems.length" class="report-list">
      <div
        v-for="(item, index) in reportItems"
        :key="item.reportId + '-' + index"
        class="report-row"
      >
        <div class="report-info">
          <strong>{{ item.title || item.org || '未命名研报' }}</strong>
          <small>
            {{ item.org || '未知机构' }}
            · {{ item.directionLabel }}
            · 报告编号：{{ item.reportId || '--' }}
          </small>
        </div>

        <a
          v-if="isNavigableUrl(item.url)"
          :href="item.url"
          target="_blank"
          rel="noopener noreferrer"
        >
          查看原文
        </a>

        <span
          v-else
          class="report-unavailable"
          :title="item.url || '后端未提供原文链接'"
        >
          暂无可访问链接
        </span>
      </div>
    </div>

    <div v-else class="page-empty">
      当前筛选条件下暂无可展示的研报记录
    </div>
  </div>
</section>

<StatusBar
  :overview="overview"
  :variety="variety"
  :date="date"
  :history="history"
/>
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
      variety: '',date: '',institution: 'all',range: {},
      updatedAt: '--', varieties: [], overview: {},
      views: { bull: [], bear: [], neutral: [] }, history: [],
      ranking: { bull: [], bear: [] }
    }
  },
  computed: {
  reportItems() {
    const groups = this.views || {}

    const allViews = [
      ...(groups.bull || []),
      ...(groups.bear || []),
      ...(groups.neutral || groups.flat || [])
    ]

    return allViews.map(item => ({
      reportId: item.reportId || '',
      title: item.title || '',
      org: item.institution || item.org || '',
      directionLabel:
        item.direction === 'BULL'
          ? '看多'
          : item.direction === 'BEAR'
            ? '看空'
            : '中性',
      url: item.sourceUrl || item.url || ''
    }))
  }
},
  mounted() { this.loadAll(true) },
  beforeDestroy() { if (this.toastTimer) clearTimeout(this.toastTimer) },
  methods: {
     isNavigableUrl(url) {
      if (!url || typeof url !== 'string') {
      return false
      }

     // 允许完整 HTTP/HTTPS 地址和网站根路径
      return /^https?:\/\//i.test(url) || url.startsWith('/')
    },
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

  try {
    // 第一步：先获取后端实际支持的品种
    const varieties = await getVarieties()

    if (seq !== this.requestSeq) return

    this.varieties = varieties || []

    if (!this.varieties.length) {
      throw new Error('后端没有返回可用的品种列表')
    }

    // 当前品种不存在时，自动选择第一个有效品种
    if (!this.varieties.some(v => v.code === this.variety)) {
      this.variety = this.varieties[0].code
    }

    // 第二步：请求市场概览
    // 首次加载 date 为空，让后端选择最新数据日期
    const requestedDate = this.date || undefined

    const overviewParams = {
      variety: this.variety
    }

    if (requestedDate) {
      overviewParams.date = requestedDate
    }

    const overview = await getOverview(overviewParams)

    if (seq !== this.requestSeq) return

    this.overview = overview || {}

    // 用户选择日期与实际数据日期分开保存
    const actualDate = this.overview.date || requestedDate || ''

    // 首次加载时，把实际最新日期填入日期选择器
    if (!requestedDate && actualDate) {
      this.date = actualDate
    }

    // 使用后端快照更新时间
    this.updatedAt = this.overview.updatedAt || '--'

    // 第三步：请求其他数据
    // 观点和排行榜传用户查询日期，让后端统一执行日期回退
    const queryDate = requestedDate || actualDate || undefined

    const viewParams = {
      variety: this.variety
    }

    if (queryDate) {
      viewParams.date = queryDate
    }

    // 历史数据以实际数据日期为结束日期
    const historyParams = {
      variety: this.variety
    }

    if (actualDate) {
      historyParams.end = actualDate
    }

    const rankingParams = {
      variety: this.variety,
      date: queryDate,
      limit: 10
    }

    const tasks = [
      {
        label: '/ranking',
  run: () => getRanking(rankingParams),
  apply: v => {
    console.log('排行榜接口返回：', v)
    console.log('看多排行：', v && v.bull)
    console.log('看空排行：', v && v.bear)

    this.ranking = v || {
      date: null,
      bull: [],
      bear: []
          }
        }
      },
      {
        label: '/history',
        run: () => getHistory(historyParams),
        apply: v => {
          this.history = v || []
        }
      },
      {
        label: '/ranking',
        run: () => getRanking(rankingParams),
        apply: v => {
          this.ranking = v || {
            date: null,
            bull: [],
            bear: []
          }
        }
      }
    ]

    const settled = await Promise.allSettled(
      tasks.map(t => t.run())
    )

    if (seq !== this.requestSeq) return

    const failed = []

    settled.forEach((result, index) => {
      if (result.status === 'fulfilled') {
        tasks[index].apply(result.value)
      } else {
        failed.push(tasks[index].label)
        console.error(
          tasks[index].label,
          result.reason
        )
      }
    })

    if (failed.length) {
      this.error =
        `${failed.join('、')} 未返回；其余数据已更新，请检查接口`
    } else {
      this.refreshSeq++

      if (!silent) {
        this.showToast(
          `数据已刷新 · ${this.updatedAt} · 第 ${this.refreshSeq} 次`
        )
      }
    }

  } catch (err) {
    if (seq === this.requestSeq) {
      this.error = err.message || '数据加载失败'
      console.error(err)
    }

  } finally {
    if (seq === this.requestSeq) {
      this.loading = false
    }
  }
}
}
}
</script>
