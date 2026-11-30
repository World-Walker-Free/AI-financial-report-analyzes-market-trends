<template>
  <header>
    <div class="brand">
      <div class="logo">AI</div>
      <div>
        <div class="t">AI 研报观点 · 市场走势看板</div>
        <div class="s">FUTURES RESEARCH CONSENSUS DASHBOARD</div>
      </div>
    </div>
    <!-- 修改①：导航由静态 a 标签改为按钮，点击后向 Dashboard 发送页面切换事件 -->
    <nav aria-label="主导航">
      <button
        v-for="item in navItems"
        :key="item.key"
        type="button"
        :class="{ on: activeNav === item.key }"
        :aria-current="activeNav === item.key ? 'page' : null"
        @click="$emit('navigate', item.key)"
      >{{ item.label }}</button>
    </nav>
    <div class="filters">
      <div class="field">
        <label>品种</label>
        <select :value="variety" @change="emitChange('variety', $event.target.value)">
          <option v-for="v in varieties" :key="v.code" :value="v.code">{{ v.name }} {{ v.code }}</option>
        </select>
      </div>
      <div class="field">
        <!-- 修改②：明确这里是用户选择的查询日期，不暗示它一定是交易数据日期 -->
        <label>查询日期</label>
        <input type="date" :value="date" :min="range.min || range.start"
          :max="range.end" @change="emitChange('date', $event.target.value)">
      </div>
      <div class="field">
        <label>机构</label>
        <select :value="institution" @change="emitChange('institution', $event.target.value)">
          <option value="all">全部机构</option>
          <option value="bull">仅看多</option>
          <option value="bear">仅看空</option>
          <option value="flat">仅看平</option>
        </select>
      </div>
      <button class="btn primary" :disabled="loading" @click="$emit('refresh')">
        {{ loading ? '加载中…' : '刷新数据' }}
      </button>
      <span class="updated"><i class="dot-live"></i>更新于 {{ updatedAt }}</span>
    </div>
  </header>
</template>

<script>
export default {
  name: 'FilterBar',
  props: {
    varieties: { type: Array, default: () => [] },
    variety: { type: String, default: '' },
    date: { type: String, default: '' },
    range: { type: Object, default: () => ({ start: '--', end: '--' }) },
    institution: { type: String, default: 'all' },
    updatedAt: { type: String, default: '--' },
    loading: { type: Boolean, default: false },
    // 修改③：当前导航项由父组件统一管理，保证切换页面后高亮状态同步
    activeNav: { type: String, default: 'overview' }
  },
  data() {
    return {
      navItems: [
        { key: 'overview', label: '市场概览' },
        { key: 'institutions', label: '机构观点' },
        { key: 'ranking', label: '品种排行' },
        { key: 'reports', label: '研报库' },
      ]
    }
  },
  methods: {
    emitChange(key, value) {
      if (value) this.$emit('change', { key, value })
    }
  }
}
</script>
