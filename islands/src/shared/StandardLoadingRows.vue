<script setup>
import { Skeleton } from "frappe-ui";
defineProps({ rows: { type: Number, default: 6 }, columns: { type: Number, default: 4 } });
</script>
<template>
  <div class="divide-y divide-outline-gray-1 border-y border-outline-gray-1">
    <div v-for="row in rows" :key="row" class="grid min-h-11 items-center gap-4 px-3" :style="{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }">
      <Skeleton v-for="column in columns" :key="column" class="h-3 rounded-1" :class="column === 1 ? 'w-4/5' : 'w-3/5'" />
    </div>
  </div>
</template>
