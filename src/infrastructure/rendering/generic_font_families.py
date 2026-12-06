"""The font each generic family stands for on this host, as PlantUML's Java resolves it.

PlantUML measures every label in Java's logical `SansSerif` (and `Serif`, `Monospaced`), and on Linux
Java asks fontconfig what those are; the SVG it writes then names only the generic family —
`font-family="sans-serif"` — and positions each run to the width Java measured. resvg resolves a generic
family from a fixed default of its own (`Arial` for sans-serif) and, where that is not installed, falls
back to some other face: the letters are narrower or wider than the space PlantUML left for them and the
bold of a title is drawn in a family that lacks it. Rasterising with the fonts fontconfig names draws
PlantUML's picture in the faces it was measured in.

Asked of fontconfig itself (`libfontconfig`, the library Java loads), not of `fc-match`, which the
runtime image does not install. Where there is no fontconfig — Windows, macOS — Java's logical fonts are
the platform's own and resvg's defaults are what this module leaves in place.
"""

from __future__ import annotations

import ctypes
import ctypes.util
from functools import cache

#: resvg's option for each generic family, and the name fontconfig resolves for it.
_GENERIC_FAMILIES = {"sans_serif_family": b"sans-serif", "serif_family": b"serif", "monospace_family": b"monospace"}

_FC_MATCH_PATTERN = 0
_FC_RESULT_MATCH = 0


def _fontconfig() -> ctypes.CDLL | None:
    name = ctypes.util.find_library("fontconfig") or "libfontconfig.so.1"
    try:
        library = ctypes.CDLL(name)
    except OSError:
        return None
    library.FcNameParse.restype = ctypes.c_void_p
    library.FcNameParse.argtypes = [ctypes.c_char_p]
    library.FcConfigSubstitute.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
    library.FcDefaultSubstitute.argtypes = [ctypes.c_void_p]
    library.FcFontMatch.restype = ctypes.c_void_p
    library.FcFontMatch.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
    library.FcPatternGetString.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ctypes.c_char_p),
    ]
    library.FcPatternDestroy.argtypes = [ctypes.c_void_p]
    return library


def _matched_family(fontconfig: ctypes.CDLL, generic: bytes) -> str | None:
    pattern = fontconfig.FcNameParse(generic)
    if not pattern:
        return None
    fontconfig.FcConfigSubstitute(None, pattern, _FC_MATCH_PATTERN)
    fontconfig.FcDefaultSubstitute(pattern)
    result = ctypes.c_int()
    matched = fontconfig.FcFontMatch(None, pattern, ctypes.byref(result))
    fontconfig.FcPatternDestroy(pattern)
    if not matched:
        return None
    family = ctypes.c_char_p()
    found = fontconfig.FcPatternGetString(matched, b"family", 0, ctypes.byref(family)) == _FC_RESULT_MATCH
    named = family.value.decode("utf-8") if found and family.value else None
    fontconfig.FcPatternDestroy(matched)
    return named


@cache
def host_generic_families() -> dict[str, str]:
    """resvg's generic-family options, each set to the family this host's fontconfig names for it.

    Empty where fontconfig cannot be loaded; a family fontconfig cannot name is left to resvg's default.
    """
    fontconfig = _fontconfig()
    if fontconfig is None:
        return {}
    matched = {option: _matched_family(fontconfig, generic) for option, generic in _GENERIC_FAMILIES.items()}
    return {option: family for option, family in matched.items() if family}
