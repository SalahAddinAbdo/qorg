<script setup>
import { Tooltip } from "frappe-ui";
import { NumberCard } from "frappe-ui/charts";
defineProps({
  items: { type: Array, required: true },
  loading: { type: Boolean, default: false },
});
const COLUMNS = { 2: "lg:grid-cols-2", 3: "lg:grid-cols-3", 5: "lg:grid-cols-5", 6: "lg:grid-cols-6" };
</script>
<template>
  <div class="grid grid-cols-2 gap-4" :class="COLUMNS[items.length] || 'lg:grid-cols-4'">
    <NumberCard
      v-for="item in items"
      :key="item.key || item.label"
      class="qorg-themed-kpi-card h-full"
      :title="item.label"
      :value="item.value"
      :color="item.color"
      :loading="loading || item.loading"
      :progress="item.progress"
    >
      <template v-if="item.hint" #title-suffix>
        <Tooltip :text="item.hint"><span class="lucide-info size-[1em] text-ink-gray-4" role="img" :aria-label="item.hint" /></Tooltip>
      </template>
      <template v-if="item.caption" #caption><span :class="item.captionClass || 'text-ink-gray-5'">{{ item.caption }}</span></template>
      <template v-if="$slots.actions" #actions><slot name="actions" :item="item" /></template>
    </NumberCard>
  </div>
</template>
