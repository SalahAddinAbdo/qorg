<script setup>
import { useHost } from "@framework/ui/island";
import { computed, ref } from "vue";
import { Badge, Button, ErrorMessage, Skeleton, useCall } from "frappe-ui";
import { NumberCard } from "frappe-ui/charts";
const props = defineProps({
  doctype: { type: String, default: null },
  name: { type: String, default: null },
  doc: { type: Object, default: () => ({}) },
  is_new: { type: Boolean, default: false },
  read_only: { type: Boolean, default: false },
});
const __ = window.__;
const host = useHost();
const project = computed(() => props.name);
const api = useCall({ method: "GET", url: "/api/v2/method/qorg.qorg.project_management.complete_api.get_project_finance_workspace", params: () => ({ project: project.value }), immediate: true });
const data = computed(() => api.data || {});
const groups = computed(() => data.value.currency_groups || []);
const lines = computed(() => data.value.budget_lines || []);
const tab = ref("budget");
const maxv = computed(() => Math.max(1,...(data.value.charts?.by_currency||[]).flatMap(x=>[x.budget,x.commitment,x.actual])));
const fmt = (v, c) => v == null ? "—" : new Intl.NumberFormat(undefined,{style:"currency",currency:c || "USD",maximumFractionDigits:2}).format(v);
const open = (dt, dn) => dt && dn && host.navigate?.(`Form/${dt}/${encodeURIComponent(dn)}`);
</script>
<template>
  <div class="p-5 text-ink-gray-9">
    <div class="mb-5 flex items-center justify-between"><div><h3 class="text-xl font-semibold">{{ __('Budget and Funding') }}</h3><p class="text-sm text-ink-gray-5">{{ __('Budget lines, commitments and posted actuals') }}</p></div><Button icon="refresh-cw" :loading="api.loading" @click="api.reload()">{{ __('Refresh') }}</Button></div>
    <Skeleton v-if="api.loading && !api.data" class="h-40 w-full" />
    <ErrorMessage v-else-if="api.error" :message="api.error.message || __('Unable to load project finance.')" />
    <template v-else>
      <div v-if="groups.length" class="space-y-6">
        <section v-for="g in groups" :key="g.currency" class="space-y-3"><h4 class="font-medium">{{ g.currency || __('Currency not set') }}</h4><div class="grid grid-cols-2 gap-4 lg:grid-cols-5">
          <NumberCard :title="__('Approved Budget')" :value="fmt(g.kpis?.approved_budget,g.currency)"/><NumberCard :title="__('Open Commitment')" :value="fmt(g.kpis?.open_commitment,g.currency)"/><NumberCard :title="__('Posted Actual')" :value="fmt(g.kpis?.posted_actual,g.currency)"/><NumberCard :title="__('Available')" :value="fmt(g.kpis?.available_balance,g.currency)"/><NumberCard :title="__('Utilization')" :value="g.kpis?.utilization_percent == null ? '—' : `${Number(g.kpis.utilization_percent).toFixed(2)}%`"/>
        </div></section>
      </div><div v-else class="rounded-lg border border-outline-gray-2 p-8 text-center text-ink-gray-5">{{ __('No readable financial summary was found.') }}</div>
      <div class="mt-8 grid gap-5 lg:grid-cols-2"><section class="rounded-lg border border-outline-gray-2 p-4"><h4 class="mb-4 font-semibold">{{__('Budget vs Commitment vs Actual')}}</h4><div v-for="c in data.charts?.by_currency||[]" :key="c.currency" class="mb-4"><div class="mb-2 text-sm font-medium">{{c.currency||__('Currency not set')}}</div><div v-for="x in [[__('Budget'),c.budget,'bg-surface-blue-3'],[__('Commitment'),c.commitment,'bg-surface-orange-3'],[__('Actual'),c.actual,'bg-surface-green-3']]" :key="x[0]" class="mb-2 flex items-center gap-2"><span class="w-24 text-xs">{{x[0]}}</span><div class="h-3 flex-1 rounded bg-surface-gray-2"><div class="h-3 rounded" :class="x[2]" :style="{width:`${Math.max(1,x[1]/maxv*100)}%`}"></div></div><span class="w-28 text-right text-xs">{{fmt(x[1],c.currency)}}</span></div></div></section><section class="rounded-lg border border-outline-gray-2 p-4"><h4 class="mb-3 font-semibold">{{__('Funding Agreements and Donors')}}</h4><button v-for="a in data.funding_agreements||[]" :key="a.name" class="mb-2 flex w-full justify-between rounded p-2 text-left hover:bg-surface-gray-1" @click="open('Funding Agreement',a.name)"><span>{{a.agreement_title||a.name}} · {{a.donor||__('No donor')}}</span><Badge :label="__(a.status||'')" theme="blue"/></button><div v-if="!(data.funding_agreements||[]).length" class="p-4 text-center text-ink-gray-5">{{__('No funding agreements found.')}}</div></section></div><div class="mt-8 flex gap-2"><Button v-for="x in [['budget',__('Budget Lines')],['periods',__('Budget Periods')],['commitments',__('Commitments')],['actuals',__('Actuals')]]" :key="x[0]" :variant="tab===x[0]?'solid':'subtle'" @click="tab=x[0]">{{x[1]}}</Button></div><div v-if="tab==='budget'" class="mt-4"><h4 class="mb-3 text-base font-semibold">{{ __('Budget Lines') }}</h4><div class="max-h-[28rem] overflow-auto rounded-lg border border-outline-gray-2 border-outline-gray-2"><table class="w-full text-sm"><thead class="bg-surface-gray-1 text-left"><tr><th class="p-3">{{ __('Budget Line') }}</th><th class="p-3">{{ __('Status') }}</th><th class="p-3 text-right">{{ __('Budget') }}</th><th class="p-3 text-right">{{ __('Projected Commitment') }}</th><th class="p-3 text-right">{{ __('Projected Actual') }}</th><th class="p-3 text-right">{{ __('Projected Available') }}</th></tr></thead><tbody><tr v-for="r in lines" :key="r.name" class="border-t border-outline-gray-2 hover:bg-surface-gray-1"><td class="p-3"><button class="text-ink-blue-3 hover:underline" @click="open('Budget Line',r.name)">{{ r.name1 || r.budget_line || r.name }}</button></td><td class="p-3"><Badge :label="__(r.status || '')" :theme="r.status === 'Approved' ? 'green' : 'gray'"/></td><td class="p-3 text-right">{{ fmt(r.line_cost,r.currency) }}</td><td class="p-3 text-right">{{ fmt(r.projected_commitment,r.currency) }}</td><td class="p-3 text-right">{{ fmt(r.projected_actual,r.currency) }}</td><td class="p-3 text-right">{{ fmt(r.projected_available,r.currency) }}</td></tr><tr v-if="!lines.length"><td colspan="6" class="p-8 text-center text-ink-gray-5">{{ __('No budget lines found.') }}</td></tr></tbody></table></div></div>
    <div v-if="tab==='periods'" class="mt-4 max-h-[28rem] overflow-auto rounded-lg border border-outline-gray-2"><table class="w-full text-sm"><tr><th class="p-3">{{__('Budget Line')}}</th><th>{{__('Budget Period')}}</th><th>{{__('Amount')}}</th></tr><tr v-for="r in data.periods||[]" :key="r.parent+r.budget_period"><td class="p-3">{{r.parent}}</td><td>{{r.budget_period}}</td><td>{{fmt(r.allocated_amount,r.currency)}}</td></tr></table></div><div v-if="tab==='commitments'" class="mt-4 max-h-[28rem] overflow-auto rounded-lg border border-outline-gray-2"><table class="w-full text-sm"><tr><th class="p-3">{{__('Ledger')}}</th><th>{{__('Source')}}</th><th>{{__('Stage')}}</th><th>{{__('Amount')}}</th></tr><tr v-for="r in data.commitments||[]" :key="r.name"><td class="p-3"><button class="text-ink-blue-3" @click="open('Commitment Ledger',r.name)">{{r.name}}</button></td><td><button class="text-ink-blue-3" @click="open(r.last_reference_doctype,r.last_reference_name)">{{r.last_reference_name||'—'}}</button></td><td>{{r.lifecycle_status}}</td><td>{{fmt(r.open_commitment,r.currency)}}</td></tr></table></div><div v-if="tab==='actuals'" class="mt-4 max-h-[28rem] overflow-auto rounded-lg border border-outline-gray-2"><table class="w-full text-sm"><tr><th class="p-3">{{__('Date')}}</th><th>{{__('Account')}}</th><th>{{__('Voucher')}}</th><th>{{__('Net')}}</th></tr><tr v-for="r in data.actuals||[]" :key="r.name"><td class="p-3">{{r.posting_date}}</td><td>{{r.account}}</td><td><button class="text-ink-blue-3" @click="open(r.voucher_type,r.voucher_no)">{{r.voucher_no}}</button></td><td>{{fmt(Number(r.debit||0)-Number(r.credit||0),r.account_currency)}}</td></tr></table></div></template>
  </div>
</template>
