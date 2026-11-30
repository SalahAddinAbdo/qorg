<script setup>
import { Button } from "frappe-ui";
defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: "" },
  loading: { type: Boolean, default: false },
  refreshLabel: { type: String, default: "Refresh" },
});
const emit = defineEmits(["refresh"]);
</script>
<template>
  <header class="flex flex-wrap items-start justify-between gap-3">
    <div class="min-w-0">
      <h3 class="text-xl font-semibold text-ink-gray-9">{{ title }}</h3>
      <p v-if="subtitle" class="mt-0.5 text-sm text-ink-gray-5">{{ subtitle }}</p>
    </div>
    <div class="flex shrink-0 items-center gap-2">
      <slot name="actions" />
      <Button icon="refresh-cw" variant="subtle" :loading="loading" :label="refreshLabel" @click="emit('refresh')" />
    </div>
  </header>
</template>
