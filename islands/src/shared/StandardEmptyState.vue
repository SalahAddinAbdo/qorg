<script setup>
import { Button } from "frappe-ui";
defineProps({ title: { type: String, required: true }, description: { type: String, default: "" }, actionLabel: { type: String, default: "" } });
const emit = defineEmits(["action"]);
</script>
<template>
  <div class="flex min-h-40 flex-col items-center justify-center px-6 py-10 text-center">
    <div class="text-base font-medium text-ink-gray-7">{{ title }}</div>
    <div v-if="description" class="mt-1 max-w-lg text-sm text-ink-gray-5">{{ description }}</div>
    <Button v-if="actionLabel" class="mt-4" variant="subtle" :label="actionLabel" @click="emit('action')" />
  </div>
</template>
