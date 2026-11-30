<script setup>
import { ListFooter } from "@framework/ui/experimental/List";
defineProps({ rowCount:Number, totalCount:Number, hasCounts:Boolean, totalCapped:Boolean, hasNextPage:Boolean, pageSizeOptions:Array });
const pageSize = defineModel("pageSize", { type: Number, default: 20 });
const emit = defineEmits(["load-more", "page-size"]);
</script>
<template><ListFooter v-model:pageSize="pageSize" :row-count="rowCount" :total-count="totalCount" :has-counts="hasCounts" :total-capped="totalCapped" :has-next-page="hasNextPage" :page-size-options="pageSizeOptions" @load-more="emit('load-more')" @page-size="emit('page-size', $event)" /></template>
