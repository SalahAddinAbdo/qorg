<script setup>
import { TabButtons } from "frappe-ui";
defineProps({ options: { type: Array, required: true }, size: { type: String, default: "sm" } });
const model = defineModel({ type: [String, Number], required: true });
</script>
<template><TabButtons v-model="model" :options="options" :size="size" /></template>
