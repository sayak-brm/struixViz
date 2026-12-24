"""
Makes recursive.woff2, the typeface of the pages. It is only needed to change the font, not to use struixViz.

Needs: pip install fonttools brotli, and Recursive[CASL,CRSV,MONO,slnt,wght].ttf from
https://github.com/google/fonts/tree/main/ofl/recursive

Usage: python make_font.py FILE.ttf

The result has the letters of Western European languages and the signs that the pages use. The axis MONO
switches between text (0) and code (1), and wght gives the weights 400 to 800. Everything else is fixed.
"""

import os
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

CHARACTERS = [*range(0x20, 0x7f), *range(0xa0, 0x100), *map(ord, 'ıŒœŠšŸŽž–—‘’‚“”„•…‹›€←↑→↓−≠≤≥✓×')]


def main():
    options = subset.Options()
    options.layout_features = ['kern', 'mark', 'mkmk', 'ccmp', 'locl']
    options.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]
    options.hinting = False
    font = TTFont(sys.argv[1], recalcTimestamp=False)
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=CHARACTERS)
    subsetter.subset(font)
    font = instancer.instantiateVariableFont(font, {'CASL': .35, 'CRSV': 0, 'slnt': 0, 'wght': (400, 800)})
    font.flavor = 'woff2'
    font.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'recursive.woff2'))


if __name__ == '__main__':
    main()
