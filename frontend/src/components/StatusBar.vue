<template>
  <footer>
    <span>查询品种：<b>{{ variety || '--' }}</b></span>

    <span>查询日期：<b>{{ date || '--' }}</b></span>

    <span>
      实际数据日期：
      <b>{{ overview.date || '--' }}</b>
    </span>

    <span>历史区间：<b>{{ rangeText }}</b></span>

    <span class="sp">
      观点由 AI 抽取自公开研报，仅供研究参考，不构成投资建议
    </span>

    <span>v1.0.0</span>
  </footer>
</template>

<script>
import { EMPTY } from '@/utils/format'

export default {
  name: 'StatusBar',

  props: {
    overview: {
      type: Object,
      default: () => ({})
    },
    variety: {
      type: String,
      default: ''
    },
    date: {
      type: String,
      default: ''
    },
    history: {
      type: Array,
      default: () => []
    }
  },

  computed: {
    rangeText() {
      const rows = this.history || []

      if (!rows.length) return EMPTY

      return `${rows[0].date} ~ ${rows[rows.length - 1].date}`
    }
  }
}
</script>