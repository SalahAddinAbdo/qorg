<script setup>
import {computed} from 'vue'; import {Button,ErrorMessage,Skeleton,useCall} from 'frappe-ui';
const props = defineProps({
  doctype: { type: String, default: null },
  name: { type: String, default: null },
  doc: { type: Object, default: () => ({}) },
  is_new: { type: Boolean, default: false },
  read_only: { type: Boolean, default: false },
});
const __ = window.__; const project=computed(()=>props.name);
const api=useCall({method:'GET',url:'/api/v2/method/qorg.qorg.project_management.complete_api.get_project_complete_overview',params:()=>({project:project.value}),immediate:true});
const s=computed(()=>api.data?.operations?.sections||{}); const f=computed(()=>api.data?.finance?.currency_groups?.[0]?.kpis||{});
const cards=computed(()=>[[__('Task Progress'),`${Number(s.value.tasks?.average_progress||0).toFixed(1)}%`],[__('Physical Progress'),`${Number(s.value.activities?.weighted_progress||0).toFixed(1)}%`],[__('Overdue Tasks'),s.value.tasks?.overdue||0],[__('Delayed Activities'),s.value.activities?.delayed||0],[__('Open Risks'),s.value.risks?.open||0],[__('Open Commitments'),f.value.open_commitment??'—'],[__('Budget Utilization'),f.value.utilization_percent==null?'—':`${Number(f.value.utilization_percent).toFixed(1)}%`]]);
</script><template><div class="p-5"><div class="mb-4 flex justify-between"><div><h3 class="text-xl font-semibold">{{__('QOrg Operational Overview')}}</h3><p class="text-sm text-ink-gray-5">{{__('Delivery, risk and financial attention indicators')}}</p></div><Button icon="refresh-cw" :loading="api.loading" @click="api.reload()">{{__('Refresh')}}</Button></div><Skeleton v-if="api.loading&&!api.data" class="h-32"/><ErrorMessage v-else-if="api.error" :message="api.error.message"/><div v-else class="grid grid-cols-2 gap-4 md:grid-cols-4"><div v-for="c in cards" :key="c[0]" class="rounded-lg border border-outline-gray-2 p-4"><div class="text-xs text-ink-gray-5">{{c[0]}}</div><div class="mt-1 text-2xl font-semibold">{{c[1]}}</div></div></div></div></template>
