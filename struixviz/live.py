"""
Runs a program that was typed into the page. This runs in the browser, in a web worker.

The program cannot leave the worker, but it can use up its memory. So there are limits, in
addition to those of the tracer. The page ends the worker if a program takes too long.
"""

import json
import os
import re

from .tracer import CTracer, ProgramError, TraceError, ViewCompiler

from struixCPP import INCLUDE_DIR  # noqa: E402  The tracer makes it importable

MAX_VARIABLE = 40_000   # Bytes of one array or struct
MAX_HEAP = 1_000_000    # Bytes from malloc that are not freed
HEADERS = ', '.join(sorted(os.listdir(INCLUDE_DIR)))


class LiveCompiler(ViewCompiler):
    """Rejects arrays that are too large to show."""

    declaration = None  # The declaration that is being compiled, for error messages

    def visit_Decl(self, node):
        self.declaration = node
        super().visit_Decl(node)

    def declare_variable(self, name, var_type, *args, **options):
        if (self.is_array(var_type) or self.is_struct(var_type)) and self.size_of(var_type) > MAX_VARIABLE:
            self.error(f"'{name}' is too large for this page, which has room for {MAX_VARIABLE} bytes in a variable",
                       self.declaration)
        return super().declare_variable(name, var_type, *args, **options)


class LiveTracer(CTracer):
    """Traces a program without access to anything but its own memory."""

    compiler_class = LiveCompiler
    compiler_options = {'restrict_includes': True}

    def __init__(self, code):
        super().__init__(code)
        self.terp.addWords({
            'REQUESTUNSAFE': self.refuse,
            'C.MALLOC': self.limit('C.MALLOC', lambda stack: stack[-1]),
            'C.CALLOC': self.limit('C.CALLOC', lambda stack: stack[-1] * stack[-2])
        })

    @staticmethod
    def refuse(terp):
        """Replacement for the word that allows programs to run Python code."""
        raise PermissionError()

    def explain(self, error):
        if isinstance(error, PermissionError):
            return 'Python code, files and networks are not available on this page'
        return super().explain(error)

    def limit(self, name, size_of):
        """Return a replacement for a word that allocates memory, which checks the size first."""
        original = self.terp.lookup(name)

        def word(terp):
            original(terp)
            helper = terp.stack.pop()

            def allocate(terp):
                used = sum(block.heap.size for block in terp.heap.values())
                if used + size_of(terp.stack) > MAX_HEAP:
                    raise ProgramError(f'{name[2:].lower()}: This page has room for {MAX_HEAP} bytes')
                helper(terp)
            terp.stack.append(allocate)
        word.immediate = True
        return word


def explain(message):
    """Turn an error of the compiler into a message and a line, which is None if it is unknown."""
    syntax = re.fullmatch(r'Syntax error: .*?:(\d+):\d+: (?:before: (.*)|(.*))', message)
    if syntax:
        line, token, other = syntax.groups()
        return {'message': f"Something is wrong before '{token}'. Is a ; or a bracket missing?" if token else other, 'line': int(line)}
    if message.startswith('Syntax error') and re.search(r'end of (input|file)', message, re.IGNORECASE):
        return {'message': 'The program ends too early. Is a } missing?', 'line': None}
    message = re.sub(r'\s+', ' ', re.sub(r'^Syntax error[ :]*', 'This cannot be understood: ', message))
    message = re.sub(r"(Header '.*?') not found in the allowed folders", rf'\1 is not available. You can use {HEADERS}.', message)
    text, line = re.fullmatch(r'(.*?)(?: \((?:.*, )?line (\d+)\))?', message, re.DOTALL).groups()
    return {'message': text, 'line': int(line) if line else None}


def run(code, stdin):
    """Compile and run a program. Returns JSON with either the trace or a list of errors."""
    try:
        return json.dumps({'trace': LiveTracer(code.replace('\r\n', '\n')).trace('your program', stdin)})
    except TraceError as e:
        messages = str(e).removeprefix('Compilation failed:\nError: ').split('\nError: ')
        return json.dumps({'errors': [explain(message) for message in messages]})
