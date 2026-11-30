import { computed, reactive } from "vue";
export const DEFAULT_PAGE_SIZES = Object.freeze([20, 100, 500]);
export function createPageState(pageSize = 20) { return reactive({ rows: [], start: 0, pageSize, totalCount: 0, totalCapped: false, hasNextPage: false, hasCounts: false, loading: false, error: null }); }
export function replacePage(state, payload = {}) { state.rows = payload.rows || []; state.start = state.rows.length; state.totalCount = Number(payload.total_count || 0); state.totalCapped = Boolean(payload.total_capped); state.hasNextPage = Boolean(payload.has_next_page); state.hasCounts = true; }
export function appendPage(state, payload = {}) { state.rows.push(...(payload.rows || [])); state.start = state.rows.length; state.totalCount = Number(payload.total_count || state.totalCount || 0); state.totalCapped = Boolean(payload.total_capped); state.hasNextPage = Boolean(payload.has_next_page); state.hasCounts = true; }
export function pageCount(state) { return computed(() => state.rows.length); }
