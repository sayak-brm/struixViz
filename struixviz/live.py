"""
Runs a program that is not trusted: one that was typed into the page, or one that an agent renders.

In the page, this runs in a web worker. render.py runs it as a process of its own. The program has
no access to files, networks or Python, but it can use up memory. So there are limits, in addition
to those of the tracer. The page and render.py end a program that takes too long.
"""

import json
import os
import re
import sys

from .tracer import MAX_STEPS, CTracer, ProgramError, TraceError, ViewCompiler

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
            self.error(f"'{name}' is too large: a variable can have {MAX_VARIABLE} bytes here",
                       self.declaration)
        return super().declare_variable(name, var_type, *args, **options)


class LiveTracer(CTracer):
    """Traces a program without access to anything but its own memory."""

    compiler_class = LiveCompiler
    compiler_options = {'restrict_includes': True}

    def __init__(self, code, max_steps=MAX_STEPS):
        super().__init__(code, max_steps)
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
            return 'Python code, files and networks are not available here'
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
                    raise ProgramError(f'{name[2:].lower()}: There are only {MAX_HEAP} bytes here')
                helper(terp)
            terp.stack.append(allocate)
        word.immediate = True
        return word


def explain(message):
    """Turn an error of the compiler into a message and a line, which is None if it is unknown."""
    syntax = re.fullmatch(r'Syntax error: .*?:(\d+):\d+: (?:before: (.*)|(.*))', message)
    if syntax:
        line, token, other = syntax.groups()
        if token == '}':
            return {'message': 'There is a } too much, or something is missing before it', 'line': int(line)}
        return {'message': f"Something is wrong before '{token}'. Is a ; or a bracket missing?" if token else other, 'line': int(line)}
    if message.startswith('Syntax error') and re.search(r'end of (input|file)', message, re.IGNORECASE):
        return {'message': 'The program ends too early. Is a } missing?', 'line': None}
    message = re.sub(r'\s+', ' ', re.sub(r'^Syntax error[ :]*', 'This cannot be understood: ', message))
    message = re.sub(r"(Header '.*?') not found in the allowed folders", rf'\1 is not available. You can use {HEADERS}.', message)
    text, line = re.fullmatch(r'(.*?)(?: \((?:.*, )?line (\d+)\))?', message, re.DOTALL).groups()
    return {'message': text, 'line': int(line) if line else None}


def run(code, stdin, name='your program', max_steps=MAX_STEPS):
    """Compile and run a program. Returns JSON with either the trace or a list of errors."""
    try:
        return json.dumps({'trace': LiveTracer(code.replace('\r\n', '\n'), max_steps).trace(name, stdin)})
    except TraceError as e:
        messages = str(e).removeprefix('Compilation failed:\nError: ').split('\nError: ')
        return json.dumps({'errors': [explain(message) for message in messages]})
    except RecursionError:
        return json.dumps({'errors': [{'message': 'The program has too many parts inside each other', 'line': None}]})
    except Exception as e:  # A mistake in the compiler, which should not look like a crash of the page
        return json.dumps({'errors': [{'message': f'The compiler cannot handle this program ({type(e).__name__}: {e})', 'line': None}]})


if __name__ == '__main__':  # Started by render.py
    sys.stdout.write(run(**json.loads(sys.stdin.read())))
