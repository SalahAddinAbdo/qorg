<script setup>
import { List, ListCell, ListHeader, ListHeaderCell, ListRow } from "frappe-ui/list";
defineProps({ columns: { type: Array, required: true }, rows: { type: Array, default: () => [] }, tracks: { type: Array, required: true }, rowHeight: { type: Number, default: 44 }, rowKey: { type: String, default: "name" } });
const emit = defineEmits(["row-click"]);
</script>
<template>
  <div class="qorg-standard-list-scroll -mx-1 overflow-x-auto px-1">
    <div class="qorg-standard-list-content" :style="{ width: `max(100%, ${columns.length * 8}rem)`, minWidth: '100%' }">
      <List class="qorg-standard-list list-row-px-3" :columns="tracks" :row-height="rowHeight">
        <ListHeader><ListHeaderCell v-for="column in columns" :key="column.fieldname" :class="column.align === 'right' ? 'justify-end' : ''">{{ column.label }}</ListHeaderCell></ListHeader>
        <ListRow v-for="row in rows" class="qorg-themed-list-row" :key="row[rowKey]" role="button" tabindex="0" @click="emit('row-click', row)" @keydown.enter="emit('row-click', row)">
          <ListCell v-for="column in columns" :key="column.fieldname" :class="column.align === 'right' ? 'justify-end' : ''"><slot :name="`cell-${column.fieldname}`" :row="row" :value="row[column.fieldname]"><span class="truncate text-sm text-ink-gray-8">{{ row[column.fieldname] ?? '—' }}</span></slot></ListCell>
        </ListRow>
      </List>
    </div>
  </div>
</template>
