/* Phase 3: pure presentation grouping. No DOM mutations or page overrides. */
(function () {
    'use strict';
    function group(items) {
        const groups = {standard: [], summary: [], visualizations: []};
        const ordered = (Array.isArray(items) ? items : []).filter(item => item && item.label)
            .slice().sort((a, b) => (Number(a.order) || 0) - (Number(b.order) || 0));
        ordered.forEach(item => {
            if (item.content_type === 'Chart' || item.content_type === 'Table') groups.visualizations.push(item);
            else if (item.content_type === 'Metric' && item.card_design === 'Summary Card') groups.summary.push(item);
            else if (item.content_type === 'Metric') groups.standard.push(item);
        });
        return groups;
    }
    window.qorgPageContentOrder = Object.freeze({group});
})();
