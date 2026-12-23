"""Finds struixLang, which holds the interpreter and the struixCC compiler."""

import os
import sys

REPOSITORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class EngineError(Exception):
    """struixLang is missing or too old."""


def load():
    """
    Make struixLang importable.

    The struixLang submodule is used, unless the environment variable STRUIXLANG
    names another checkout.
    """
    root = os.environ.get('STRUIXLANG') or os.path.join(REPOSITORY, 'struixLang')
    source = os.path.join(root, 'src')
    if not os.path.isfile(os.path.join(source, 'struixCC.py')):
        raise EngineError(f"struixLang was not found in {root}.\nRun: git submodule update --init")
    if source not in sys.path:
        sys.path.insert(0, source)
    try:
        import struixCC
        import struixLang.struixMemory
        from struixLang import struixTerp
    except ModuleNotFoundError as e:
        if e.name == 'struixLang.struixMemory':
            raise EngineError(f"struixLang in {root} is too old.\nRun: git submodule update --init") from e
        if e.name not in ('pcpp', 'pycparser'):
            raise
        raise EngineError(f"{e.name} is not installed.\nRun: python -m pip install -r requirements.txt") from e
    if not hasattr(struixTerp, 'Observer') or not hasattr(struixCC.StruixCC, 'compile_files'):
        raise EngineError(f"struixLang in {root} is too old.\nRun: git submodule update --init")
