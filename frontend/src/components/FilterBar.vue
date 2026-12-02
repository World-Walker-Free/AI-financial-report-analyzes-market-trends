<template>
  <header>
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
        <label>查询日期</label>
        <input type="date" :value="date" @change="emitChange('date', $event.target.value)">
      </div>
      <div class="field">
        <label>观点方向</label>
        <select :value="institution" @change="emitChange('institution', $event.target.value)">
          <option value="all">全部方向</option>
          <option value="bull">仅看多</option>
          <option value="bear">仅看空</option>
          <option value="flat">仅看平</option>
        </select>
      </div>
      <button class="btn primary" :disabled="loading" @click="$emit('refresh')">
        {{ loading ? '加载中…' : '刷新数据' }}
      </button>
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
    institution: { type: String, default: 'all' },
    loading: { type: Boolean, default: false },
    activeNav: { type: String, default: 'overview' }
  },
  data() {
    return {
      navItems: [
        { key: 'overview', label: '市场概览' },
        { key: 'institutions', label: '机构观点' },
        { key: 'ranking', label: '品种排行' },
        { key: 'reports', label: '研报库' }
      ]
    }
  },
  methods: {
    emitChange(key, value) {
      if (value || key === 'date') {
        this.$emit('change', { key, value })
      }
    }
  }
}
</script>
