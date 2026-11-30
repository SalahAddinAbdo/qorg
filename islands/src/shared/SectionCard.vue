<script setup>
defineProps({ title:{type:String,required:true}, subtitle:{type:String,default:""} });
</script>
<template>
  <section class="qorg-themed-card overflow-hidden rounded-lg border border-outline-gray-1 bg-surface-white">
    <header class="flex flex-wrap items-center justify-between gap-3 border-b border-outline-gray-1 px-3 py-2.5">
      <div class="min-w-0"><div class="font-medium text-ink-gray-8">{{ title }}</div><div v-if="subtitle" class="text-sm text-ink-gray-5">{{ subtitle }}</div></div><slot name="actions" />
    </header>
    <slot />
    <div v-if="$slots.footer" class="px-3"><slot name="footer" /></div>
  </section>
</template>
