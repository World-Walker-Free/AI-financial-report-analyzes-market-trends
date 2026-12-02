<template>
  <section class="kpis">
    <div class="kpi bull">
      <div class="k">看多机构</div>
      <div class="v">{{ num(o.bull) }}<small>家</small></div>
    </div>

    <div class="kpi bear">
      <div class="k">看空机构</div>
      <div class="v">{{ num(o.bear) }}<small>家</small></div>
    </div>

    <div class="kpi neutral">
      <div class="k">看平机构</div>
      <div class="v">{{ num(o.flat) }}<small>家</small></div>
    </div>

    <div class="kpi">
      <div class="k">覆盖机构总数</div>
      <div class="v">{{ num(o.institutions) }}<small>家</small></div>
    </div>

    <div class="kpi price">
      <div class="k">当日研报</div>
      <div class="v">{{ num(o.reports) }}<small>份</small></div>
    </div>

    <div class="kpi">
      <div class="k">一致性预期指数</div>
      <div class="v" :style="{ color: indexColor }">
        {{ signed(o.index, 1) }}
      </div>
    </div>
  </section>
</template>

<script>
import { num, signed, isEmpty } from '@/utils/format'

export default {
  name: 'KpiCards',
  props: { overview: { type: Object, default: () => ({}) } },
  computed: {
    o() { return this.overview || {} },
    indexColor() {
      if (isEmpty(this.o.index)) return '#8b939e'
      return this.o.index > 0 ? '#d9741f' : this.o.index < 0 ? '#218a55' : '#6b7280'
    }
  },
  methods: {
    num,
    signed,
    isEmpty
  }
}
</script>
