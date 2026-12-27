"""Independent action modes; page indicators always use configured rows."""
CONFIGURED_METRIC_MODE = "Configured Only"
MODES = ('Extend Defaults', 'Defaults Only', 'Configured Only', 'Hide')

def visibility(mode):
    mode = mode if mode in MODES else 'Extend Defaults'
    return {'native': mode in ('Extend Defaults', 'Defaults Only'),
            'configured': mode in ('Extend Defaults', 'Configured Only')}
