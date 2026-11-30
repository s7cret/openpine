"""String value limits for ordinary Pine script execution."""

LEGACY_LENGTH = 4096
MODERN_LENGTH = 40960
SCALAR_NAMES = (
    'contains', 'startswith', 'endswith', 'pos', 'length', 'lower', 'upper',
    'substring', 'replace', 'replace_all', 'repeat', 'trim', 'tonumber',
)


def length_limit(version):
    return MODERN_LENGTH if version >= 5 else LEGACY_LENGTH
