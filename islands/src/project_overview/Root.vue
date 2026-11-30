<script setup>
import { computed } from "vue";
import { Button, ErrorMessage, Skeleton, useCall } from "frappe-ui";
import { NumberCard } from "frappe-ui/charts";
const props = defineProps({ doctype:String, name:String, doc:{type:Object,default:()=>({})}, is_new:Boolean, read_only:Boolean });
const __ = window.__;
const api = useCall({ method:"GET", url:"/api/v2/method/qorg.qorg.project_management.complete_api.get_project_complete_overview", params:()=>({project:props.name}), immediate:true });
const sections = computed(() => api.data?.operations?.sections || {});
const finance = computed(() => api.data?.finance?.currency_groups?.[0]?.kpis || {});
const cards = computed(() => [
  { label:__("Task Progress"), value:`${Number(sections.value.tasks?.average_progress || 0).toFixed(1)}%` },
  { label:__("Physical Progress"), value:`${Number(sections.value.activities?.weighted_progress || 0).toFixed(1)}%` },
  { label:__("Overdue Tasks"), value:sections.value.tasks?.overdue || 0, color:(sections.value.tasks?.overdue || 0) ? "red" : "green" },
  { label:__("Delayed Activities"), value:sections.value.activities?.delayed || 0, color:(sections.value.activities?.delayed || 0) ? "orange" : "green" },
  { label:__("Open Risks"), value:sections.value.risks?.open || 0 },
  { label:__("Open Commitments"), value:finance.value.open_commitment ?? "—" },
  { label:__("Budget Utilization"), value:finance.value.utilization_percent == null ? "—" : `${Number(finance.value.utilization_percent).toFixed(1)}%` },
]);
</script>
<template>
  <div class="p-5 text-ink-gray-9">
    <div class="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div><h3 class="text-xl font-semibold">{{ __("Operational Overview") }}</h3><p class="text-sm text-ink-gray-5">{{ __("Delivery, risk and financial attention indicators") }}</p></div>
      <Button icon="refresh-cw" :loading="api.loading" @click="api.reload()">{{ __("Refresh") }}</Button>
    </div>
    <div v-if="api.loading && !api.data" class="grid grid-cols-2 gap-4 lg:grid-cols-4"><Skeleton v-for="n in 8" :key="n" class="h-28 rounded-lg" /></div>
    <ErrorMessage v-else-if="api.error" :message="api.error.message || __('Unable to load operational overview.')" />
    <div v-else class="grid grid-cols-2 gap-4 lg:grid-cols-4"><NumberCard v-for="card in cards" :key="card.label" class="h-full" :title="card.label" :value="card.value" :color="card.color" /></div>
  </div>
</template>
