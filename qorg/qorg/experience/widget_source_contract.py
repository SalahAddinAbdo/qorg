"""Fixed provider allowlist. Generic widgets never accept arbitrary Python paths."""
PROVIDERS = {
    ('DocType', 'Metric'): 'qorg.qorg.experience.widget_data_sources.get_metric',
    ('DocType', 'Chart'): 'qorg.qorg.experience.widget_data_sources.get_metric',
    ('DocType', 'Table'): 'qorg.qorg.experience.widget_data_sources.get_metric',
    ('DocType', 'List'): 'qorg.qorg.experience.widget_record_list.get_record_list',
    ('Report', 'Metric'): 'qorg.qorg.experience.widget_data_sources.get_report_metric',
    ('Multiple DocTypes', 'Metric'): 'qorg.qorg.experience.widget_multi_sources.get_multi_metric',
}

def approved_provider(source_type, output_type):
    return PROVIDERS.get((source_type, output_type))
