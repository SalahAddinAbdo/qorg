"""Canonical page content modes. No persisted settings or migrations required."""
MODES = ('Extend Defaults', 'Defaults Only', 'Configured Only', 'Hide')

def visibility(mode):
    mode = mode if mode in MODES else 'Extend Defaults'
    return {'native': mode in ('Extend Defaults', 'Defaults Only'),
            'configured': mode in ('Extend Defaults', 'Configured Only')}
