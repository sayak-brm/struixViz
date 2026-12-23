"""Runs a program once and records every step, so that a page can move through it."""

import contextlib
import io
import json
import math
import os
import re
import sys

from . import engine

engine.load()

from pycparser import c_parser  # noqa: E402
from struixCC import CompilationError, StruixCC  # noqa: E402
from struixLang.struixMemory import UNSET, Block, Pointer  # noqa: E402
from struixLang.struixPrimitives import AddWords  # noqa: E402
from struixLang.struixTerp import ControlSignal, Observer, ProgramError, Terp  # noqa: E402

VERSION = 1
MAX_STEPS = 2000
MAX_OUTPUT = 100_000       # Characters
MAX_RECORDED = 2_000_000   # Cells in all recorded contents of arrays and structs
PROGRAM = 'program'      # Source name of the traced program, as opposed to libraries
NO_RESULT = object()
EXACT_INTEGERS = 2 ** 53  # JavaScript cannot represent all integers beyond this


class TraceError(Exception):
    """The program cannot be traced at all, for example because it does not compile."""


class StepLimit(ControlSignal):
    """Unwinds the program when enough is recorded."""


class Output(io.StringIO):
    """Collects the printed text, up to a limit."""

    def __init__(self, stop):
        super().__init__()
        self.stop = stop

    def write(self, text):
        room = MAX_OUTPUT - self.tell()
        super().write(text[:max(room, 0)])
        if len(text) > room:
            self.stop(f'{MAX_OUTPUT} characters of output')
        return len(text)


class Frame:
    """A running call of a user-defined word or C function."""

    def __init__(self, name, variables, saved, is_visible):
        self.name = name
        self.variables = variables
        self.saved = saved          # Values of the interrupted call of the same function
        self.is_visible = is_visible
        self.scope = []             # C: names of the variables in scope
        self.line = None


class Tracer(Observer):
    """
    Base of the tracers for C and struixLang.

    Each step describes the state before the word or line at its position runs. Its
    reads, writes and printed text are those of the step before it.
    """

    language = None

    def __init__(self, code, max_steps=MAX_STEPS):
        self.code = code
        self.max_steps = max_steps
        self.steps = []
        self.frames = []
        self.is_done = False
        self.has_failed = False
        self.reads, self.writes = [], []
        self.printed = Output(self.stop)
        self.recorded = 0       # Number of cells in the contents
        self.printed_length = 0
        self.blocks = {}        # Python id -> (list, block number). Keeps the lists alive.
        self.contents = []      # Every distinct content of a block
        self.last_content = {}  # Block number -> index of its last content
        self.calls = {}         # JSON of a call with its values -> its index in the trace
        self.terp = Terp()
        AddWords(self.terp)
        self.library_words = set(self.terp.dictionary)
        self.terp.addWords({'ITEM': self.item, 'STORE_ITEM': self.store_item})
        self.terp.observer = self

    # Running

    def trace(self, name, stdin=''):
        """Run the program and return the trace as a dict that can be written as JSON."""
        outer_input, sys.stdin = sys.stdin, io.StringIO(stdin)
        try:
            with contextlib.redirect_stdout(self.printed), contextlib.redirect_stderr(io.StringIO()):
                try:
                    self.run()
                except StepLimit:
                    pass
                except SystemExit:
                    self.record('end')
                except Exception as error:
                    self.fail(error)
        finally:
            sys.stdin = outer_input
        return {
            'version': VERSION,
            'language': self.language,
            'name': name,
            'code': self.code,
            'contents': self.contents,
            'calls': [json.loads(call) for call in self.calls],
            'steps': self.steps,
            **self.describe()
        }

    def run(self):
        raise NotImplementedError

    def describe(self):
        """Return what the page has to know besides the steps."""
        return {}

    # Observer

    def enter(self, terp, name, variables, saved, code):
        positions = getattr(code, 'positions', None)
        is_visible = bool(positions) and positions[0][0] == PROGRAM
        self.frames.append(Frame(name, variables, saved, is_visible))

    def leave(self, terp, error):
        try:
            if isinstance(error, Exception):
                self.fail(error)
            elif error is None and self.frames[-1].is_visible:
                self.record('return', result=terp.stack[-1])
        finally:
            self.frames.pop()

    # Arrays

    def item(self, terp):
        """Replacement for ITEM that records the access."""
        terp.stack.require(2)
        index, items = terp.stack.pop(), terp.stack.pop()
        value = items[index]
        self.note(self.reads, items, index)
        terp.stack.append(value)

    def store_item(self, terp):
        """Replacement for STORE_ITEM that records the access."""
        terp.stack.require(3)
        index, items, value = terp.stack.pop(), terp.stack.pop(), terp.stack.pop()
        items[index] = value
        self.note(self.writes, items, index)
        terp.stack.append(items)

    def note(self, accesses, items, index):
        if isinstance(items, list) and isinstance(index, int):
            accesses.append([self.block_number(items), index % len(items)])

    def block_number(self, items):
        """Return the number of a list, which stays the same while its content changes."""
        if id(items) not in self.blocks:
            self.blocks[id(items)] = (items, len(self.blocks))
        return self.blocks[id(items)][1]

    # Values

    def encode(self, value, found):
        """
        Turn a value into JSON: an integer, None, {'ref': block number}, or {'text': ..., 'number': ...}.

        Lists that the value refers to are appended to found.
        """
        if value is None:
            return None
        if isinstance(value, bool):
            return {'text': str(value).lower() if self.language == 'c' else str(value)}
        if isinstance(value, int):
            return value if abs(value) < EXACT_INTEGERS else {'text': self.text_of_integer(value)}
        if isinstance(value, float):
            return {'text': repr(value), 'number': value} if math.isfinite(value) else {'text': repr(value)}
        if isinstance(value, list):
            found.append(value)
            return {'ref': self.block_number(value)}
        return {'text': self.text_of(value)}

    @staticmethod
    def text_of_integer(value):
        """Return a large integer as text. Python refuses to write out very large ones."""
        if value.bit_length() <= 200:
            return str(value)
        return f"{'-' if value < 0 else ''}(about {int(value.bit_length() * math.log10(2)) + 1} digits)"

    def text_of(self, value):
        """Return the text for a value that is not a number or a list."""
        return repr(value)

    def snapshot_blocks(self, found):
        """Describe all lists that can be reached from the given ones."""
        blocks = {}
        while found:
            items = found.pop()
            number = self.block_number(items)
            if number in blocks:
                continue
            content = self.encode_items(items, found)
            index = self.last_content.get(number)
            if index is None or self.contents[index] != content:
                index = self.last_content[number] = len(self.contents)
                self.contents.append(content)
                self.recorded += len(content)
            blocks[number] = index
        return blocks

    def snapshot_memory(self, found):
        """Return the parts of a step that describe the lists."""
        return {'blocks': self.snapshot_blocks(found)}

    def encode_items(self, items, found):
        return [self.encode(item, found) for item in items]

    # Steps

    def record(self, event, result=NO_RESULT, **details):
        """Add a step with the current state, and the result if a function returns one."""
        if self.is_done:
            return
        if len(self.steps) >= self.max_steps:
            self.stop(f'{self.max_steps} steps')
        if self.recorded > MAX_RECORDED:
            self.stop(f'{len(self.steps)} steps, as the arrays are large')
        found = []
        text = self.printed.getvalue()
        step = {'event': event, 'frames': self.snapshot_frames(found), **self.state(found), **details}
        if result is not NO_RESULT:
            step['value'] = self.encode(result, found)
        step.update(self.snapshot_memory(found))
        for key, value in (('reads', self.reads), ('writes', self.writes),
                           ('printed', text[self.printed_length:])):
            if value:
                step[key] = value
        self.reads, self.writes, self.printed_length = [], [], len(text)
        self.steps.append(step)

    def stop(self, reason):
        """End the recording and the program. The last step says why."""
        if not self.is_done:
            self.is_done = True
            if self.steps:
                self.steps[-1]['limit'] = reason
        raise StepLimit()

    def state(self, found):
        """Return the parts of a step that only one language has."""
        return {}

    def snapshot_frames(self, found):
        """Return the indexes of all visible calls, outermost first, with the values of their own variables."""
        interrupted = {}  # Values that a later call of the same function has replaced
        snapshots = []
        for frame in reversed(self.frames):
            if frame.is_visible:
                call = json.dumps({
                    'function': frame.name,
                    'line': frame.line,
                    **self.encode_variables({variable.name: interrupted.get(variable, variable.val)
                                             for variable in self.frame_variables(frame)}, found)
                })
                snapshots.append(self.calls.setdefault(call, len(self.calls)))
            interrupted.update(frame.saved)
        return snapshots[::-1]

    def encode_variables(self, values, found):
        return {'variables': {name: self.encode(value, found) for name, value in values.items()}}

    def frame_variables(self, frame):
        return frame.variables

    def fail(self, error):
        """Record the last step of a program that stops with an error."""
        if self.has_failed or self.is_done:
            return
        while error.__cause__ is not None:
            error = error.__cause__
        try:
            self.record('error', message=self.explain(error))
        except StepLimit:
            return
        except RecursionError:
            return  # No room left at this depth. The calling function reports the error.
        self.has_failed = self.is_done = True

    @staticmethod
    def explain(error):
        """Describe an error for a learner."""
        if isinstance(error, RecursionError):
            return 'Too many nested calls. Does the recursion ever stop?'
        if isinstance(error, ZeroDivisionError):
            return 'Division by zero.'
        if isinstance(error, TypeError) and 'NoneType' in str(error):
            return 'A variable is used before it has a value.'
        if isinstance(error, MemoryError):
            return 'The program needs too much memory.'
        if isinstance(error, EOFError):
            return 'The program asks for more input than was given.'
        return str(error) or type(error).__name__


VIEWS = {  # The form of each kind of view, and its possible numbers of names
    'range': ('range <array> <low> <high>', (3,)),
    'tree': ('tree <array> <size>', (2,)),
    'graph': ('graph <matrix>, optionally followed by <visited>', (1, 2))
}


class LocatingParser(c_parser.CParser):
    """Gives a line to the errors that pycparser reports without one. Uses its internals, so its version is fixed."""

    def _parse_error(self, msg, coord):
        if not isinstance(coord, c_parser.Coord) and msg != 'At end of input':
            token = self._peek()
            if token is not None:
                msg, coord = f'before: {token.value}', self._tok_coord(token)
        super()._parse_error(msg, coord)

    def _pop_scope(self):
        if len(self._scope_stack) == 1:  # pycparser itself stops with an AssertionError
            raise c_parser.ParseError(f'{self.clex.filename}:{self.clex._lineno}:1: before: }}')
        super()._pop_scope()


class ViewCompiler(StruixCC):
    """
    Also reads the lines '#pragma viz <kind> <names>', which say how to draw an array.

    'range a low high' shows which cells of the array a function works on.
    'tree a size' draws the first cells of an array as a binary tree, as in a heap.
    'graph edges visited' draws a square matrix as a graph, with the visited nodes marked.

    The names mean the variables that C code at the same place would use. The compiler
    never sees lines that the preprocessor leaves out.

    Attributes:
        views (list): For each view, a dict with the file, the kind and the arguments. A
            variable is given as [function, name in the generated code].
    """

    def reset(self):
        super().reset()
        self.views = []

    def parse(self, *args):
        original, c_parser.CParser = c_parser.CParser, LocatingParser
        try:
            return super().parse(*args)
        finally:
            c_parser.CParser = original

    def visit_Pragma(self, node):
        """Read a view. Other pragmas have no effect."""
        word, *names = re.sub(r'//.*|/\*.*?\*/', '', node.string).split() or ['']
        if word != 'viz':
            super().visit_Pragma(node)
            return
        kind, *names = names or ['']
        forms, counts = VIEWS.get(kind, (' or '.join(VIEWS), ()))
        if len(names) not in counts:
            self.error(f"Expected '#pragma viz {forms}'", node)
            return
        self.views.append({'file': node.coord.file, 'kind': kind,
                           'arguments': [self.find_viewed(name, node) for name in names]})

    def find_viewed(self, name, node):
        """Return the function and the generated name of a C variable."""
        variable = self.lookup_variable(name)
        if variable is None:
            self.error(f"'#pragma viz' needs a variable '{name}' that is declared before it", node)
            return None
        return ['' if self.scopes[0].get(name) is variable else self.traced_function(), variable.name]


class CTracer(Tracer):
    """Records the lines of a struixC program."""

    language = 'c'
    compiler_class = ViewCompiler
    compiler_options = {}

    def __init__(self, code, max_steps=MAX_STEPS, path=None):
        super().__init__(code, max_steps)
        compiler = self.compiler_class()
        errors = io.StringIO()
        try:
            with contextlib.redirect_stderr(errors):
                self.compiled = compiler.compile(code, filename=path, trace=True, **self.compiler_options)
        except CompilationError as e:
            raise TraceError(str(e)) from None
        main = compiler.linked_functions.get('main')
        if main is None or not main.is_defined:
            raise TraceError("The program has no function 'main'.")
        if main.param_types:
            raise TraceError("Parameters of 'main' are not supported.")
        self.info = compiler.trace
        self.struct_codes, self.is_same_type = compiler.struct_codes, compiler.is_same_type
        self.is_ending = False
        self.functions = {function.word: function for function in compiler.linked_functions.values()}
        # Steps in headers are not shown, as the page only has the code of one file
        self.main_file = next(step['file'] for step in self.info.steps if step['function'] == 'main')
        self.views = [{'kind': view['kind'], 'arguments': view['arguments']}
                      for view in compiler.views if view['file'] == self.main_file]
        self.globals = []
        self.terp.addWords({
            'V.STEP': self.step,
            'M.ITEM': self.watch('M.ITEM', self.reads_of, 2),
            'M.PUT': self.watch('M.PUT', self.writes_of, 3)
        })

    def run(self):
        self.terp.run(self.compiled, PROGRAM)
        self.globals = [self.terp.lookup(name).__self__ for name in self.info.variables['']]
        self.reads, self.writes = [], []  # Those of global initializers belong to no line
        self.terp.run('main')

    def enter(self, terp, name, variables, saved, code):
        super().enter(terp, name, variables, saved, code)
        for variable in variables:
            variable.val = None  # Otherwise a local variable keeps its value from an earlier call

    def step(self, terp):
        """The word V.STEP, which the compiler puts before each statement."""
        number = terp.stack.pop()
        step = self.info.steps[number]
        if step['file'] != self.main_file:
            self.frames[-1].is_visible = False
            return
        self.frames[-1].line = step['line']
        self.frames[-1].scope = step['variables']
        self.record('call' if step['kind'] == 'call' else 'line', step=number)

    def leave(self, terp, error):
        if error is None and len(self.frames) == 1:
            self.is_ending = True
        super().leave(terp, error)

    # Memory

    def reads_of(self):
        return self.reads

    def writes_of(self):
        return self.writes

    def watch(self, name, accesses_of, count):
        """
        Return a replacement for a word that uses a cell, which records the access.

        The word reads its C position when the program is loaded and leaves a helper that does the work.
        """
        original = self.terp.lookup(name)

        def word(terp):
            if not terp.isCompiling():
                original(terp)  # A global initializer
                return
            original(terp)
            helper = terp.stack.pop()

            def watched(terp):
                terp.stack.require(count)
                base, index = terp.stack[-2:]
                helper(terp)
                self.note(accesses_of(), base, index)
            terp.stack.append(watched)
        word.immediate = True
        return word

    @staticmethod
    def find_cell(base, index):
        """Return the block and index of a value, or None for a row of a matrix or a whole struct."""
        if isinstance(base, Pointer):
            base, index = base.block, base.index + index
        return (base, index) if isinstance(base, Block) and not isinstance(base[index], Block) else None

    def note(self, accesses, items, index):
        cell = self.find_cell(items, index)
        if cell:
            accesses.append([self.block_number(cell[0]), cell[1]])

    def encode(self, value, found):
        """Turn a C value into JSON. A pointer is {'to': [block number, index]}."""
        if value is UNSET:
            return None
        if isinstance(value, Pointer):
            found.append(value.block)
            return {'to': [self.block_number(value.block), value.index]}
        return super().encode(value, found)

    def encode_variables(self, values, found):
        """Also tell which variables have a block of their own, because a pointer can refer to them."""
        boxes = {name: self.block_number(value) for name, value in values.items()
                 if isinstance(value, Block) and value.is_variable}
        for name in boxes:
            found.append(values[name])
        encoded = super().encode_variables({name: value[0] if name in boxes else value for name, value in values.items()}, found)
        return {**encoded, 'boxes': boxes} if boxes else encoded

    def snapshot_memory(self, found):
        """Also tell which blocks are gone, and which memory from malloc no variable leads to."""
        # Values that the program is still working with, such as the result of a function, are not lost
        values = [*found, *(value for stack in self.terp.scopedStacks for value in stack)]
        values += [variable.val for frame in self.frames if not frame.is_visible for variable in frame.variables]
        used = set()
        while values:
            value = values.pop()
            block = value.block if isinstance(value, Pointer) else value
            if isinstance(block, Block) and id(block) not in used:
                used.add(id(block))
                if block.alive:  # A program cannot follow the pointers in freed memory
                    values += block
        lost = [block for block in self.terp.heap.values() if id(block) not in used]
        blocks = self.snapshot_blocks(found)
        blocks.update(self.snapshot_blocks(list(lost)))
        gone = [block for block, number in self.blocks.values() if number in blocks and not block.alive]
        memory = {'blocks': blocks}
        for key, found_blocks in (('gone', gone), ('lost', lost)):
            if found_blocks:
                memory[key] = [self.block_number(block) for block in found_blocks]
        return memory

    def record(self, event, **details):
        if self.is_ending and event == 'return' and self.terp.heap:
            details['leaks'] = sorted({self.shorten(block.heap.place) for block in self.terp.heap.values()})
        super().record(event, **details)

    def explain(self, error):
        """Describe an error without its position, which the step has."""
        return re.sub(r' \((?:.*, )?line \d+\)$', '', self.shorten(super().explain(error)))

    def shorten(self, text):
        """Leave out the name of the only file that the page shows, and the folders of the others."""
        for file in {step['file'] for step in self.info.steps} - {''}:
            if file == self.main_file:
                text = text.replace(f'{file}, line', 'line')
            else:
                text = text.replace(file, os.path.basename(file))
        return text

    def describe_block(self, block):
        """Return what does not change about a block."""
        return {
            'name': block.name,
            'origin': block.origin,
            'type': block.type[0],
            'isVariable': block.is_variable,
            'struct': block.type if block.members is not None else None,
            'place': self.shorten(block.heap.place) if block.heap else None
        }

    def describe_structs(self):
        """Return the members of each struct. isSelf marks pointers to the same struct, as in lists and trees."""
        structs = {}
        for struct_type, code in self.struct_codes:
            struct = struct_type[1]
            structs[code] = {
                'name': type_name(struct_type),
                'members': [{'name': name, 'type': type_name(member_type),
                             'isSelf': isinstance(member_type, tuple) and member_type[0] == 'pointer'
                             and self.is_same_type(member_type[1], struct_type)}
                            for name, member_type in struct.members.items()]
            }
        return structs

    def frame_variables(self, frame):
        return [variable for variable in frame.variables if variable.name in frame.scope]

    def state(self, found):
        encoded = self.encode_variables({variable.name: variable.val for variable in self.globals}, found)
        state = {'globals': encoded['variables']}
        if 'boxes' in encoded:
            state['global_boxes'] = encoded['boxes']
        return state

    def describe(self):
        steps = [{key: step[key] for key in ('line', 'kind', 'text', 'function')} for step in self.info.steps]
        variables = {
            function: {name: {'name': variable['name'], 'type': type_name(variable['type']),
                              'isParameter': variable['parameter']}
                       for name, variable in known.items()}
            for function, known in self.info.variables.items()
        }
        returns = {name: '' if self.functions[name].return_type == 'void' else type_name(self.functions[name].return_type)
                   for name in variables if name in self.functions}
        return {'code_steps': steps, 'variables': variables, 'returns': returns,
                'markers': find_markers(self.info), 'views': self.views, 'structs': self.describe_structs(),
                'memory': [self.describe_block(block) for block, _ in self.blocks.values()]}


class CounterC(CTracer):
    """Runs a struixC program and only counts its work, without recording steps."""

    def count(self, measure):
        """Run the program. Returns the number of cells read ('reads') or of function calls ('calls')."""
        self.counts = {'reads': 0, 'calls': 0}
        self.trace('count')
        if self.has_failed:
            raise TraceError(f"The program that counts the work failed: {self.message}")
        return self.counts[measure]

    def enter(self, terp, name, variables, saved, code):
        super().enter(terp, name, variables, saved, code)
        self.counts['calls'] += self.frames[-1].is_visible and name != 'main'

    def step(self, terp):
        terp.stack.pop()

    def note(self, accesses, items, index):
        cell = self.find_cell(items, index)
        self.counts['reads'] += accesses is self.reads and cell is not None and not cell[0].is_variable

    def record(self, event, **details):
        self.message = details.get('message')


class SxTracer(Tracer):
    """Records the words of a struixLang program."""

    language = 'sx'

    def __init__(self, code, max_steps=MAX_STEPS):
        super().__init__(code, max_steps)
        self.positions = {}
        self.code_lines = code.split('\n')
        self.word_names = {}

    def run(self):
        self.terp.run(self.code, PROGRAM)
        self.record('end')

    def word(self, terp, position):
        if position[0] != PROGRAM or self.source_text(position) == '#':
            return
        number = self.positions.setdefault(position[1:], len(self.positions))
        if self.frames and self.frames[-1].is_visible:
            self.frames[-1].line = position[1]
        self.record('word', step=number)

    def state(self, found):
        """Describe the stacks of the open blocks, and the variables outside of words."""
        in_frames = {variable for frame in self.frames for variable in frame.variables}
        variables = {}
        for scope in self.terp.scopedDictionaries:
            for name, word in scope.items():
                holder = getattr(word, '__self__', None)
                if name not in self.library_words and hasattr(holder, 'val') and holder not in in_frames:
                    variables[name] = self.encode(holder.val, found)
        stacks = [[self.encode(value, found) for value in stack] for stack in self.terp.scopedStacks]
        return {'globals': variables, 'stacks': [stack for stack in stacks if stack]}

    def encode_items(self, items, found):
        """Show the words in a block of code by their source text."""
        positions = getattr(items, 'positions', None) or []
        encoded = []
        for index, item in enumerate(items):
            if callable(item) and index < len(positions) and positions[index][0] == PROGRAM:
                encoded.append({'text': self.source_text(positions[index]), 'isCode': True})
            else:
                encoded.append(self.encode(item, found))
        return encoded

    def source_text(self, position):
        _, line, column, end_line, end_column = position
        end = end_column - 1 if line == end_line else None
        return self.code_lines[line - 1][column - 1:end]

    def text_of(self, value):
        if isinstance(value, str):
            return f'"{value}"'
        name = getattr(getattr(value, '__self__', value), 'name', None)
        if name:
            return f'variable {name}'  # The reference that a variable's name puts on the stack
        return getattr(value, '__name__', repr(value)) if callable(value) else repr(value)

    def describe(self):
        return {
            'code_steps': [{'line': line, 'column': column, 'end_line': end_line, 'end_column': end_column,
                            'kind': 'word', 'text': self.source_text((PROGRAM, line, column, end_line, end_column))}
                           for line, column, end_line, end_column in self.positions],
            'variables': {}, 'markers': {}
        }


def type_name(value_type):
    """Return the C name of a type of the compiler."""
    suffix = ''
    while isinstance(value_type, tuple) and value_type[0] == 'array':
        suffix += f"[{value_type[2] if value_type[2] is not None else ''}]"
        value_type = value_type[1]
    if isinstance(value_type, tuple) and value_type[0] == 'struct':
        return f"struct {value_type[1].name or ''}".strip() + suffix
    if isinstance(value_type, tuple):
        element = value_type[1]
        if isinstance(element, tuple) and element[0] == 'array':  # A pointer to the rows of a grid
            return type_name(element).replace('[', ' (*)[', 1) + suffix
        return f"{type_name(element)} *{suffix}".replace('* *', '**')
    return f'{value_type}{suffix}'


def find_markers(info):
    """
    Decide which variables to show as markers under the cells of each array.

    These are the variables in its subscripts, and those that depend on them both ways:
    in a binary search, mid is computed from low and high, and low and high from mid.
    A comparison low <= high of two such bounds gives the range that is still searched.

    Returns:
        dict: By function and array, a dict with a list of variables per dimension and
            the range as a pair of variables or None.
    """
    markers = {}
    for function, arrays in info.indexes.items():
        sources = info.sources.get(function, {})
        markers[function] = {}
        for array, dimensions in arrays.items():
            bounds = []
            for index in dimensions[0]:
                bounds += [name for name in sources.get(index, []) if index in sources.get(name, [])
                           and name not in dimensions[0] and name not in bounds]
            searched = next((list(pair) for pair in info.ranges.get(function, [])
                             if pair[0] in bounds and pair[1] in bounds), None)
            markers[function][array] = {'dimensions': [dimensions[0] + bounds, *dimensions[1:]],
                                        'range': searched}
    # A global position in a global array, such as the top of a stack, matters in every function
    shared = markers.setdefault('', {})
    known = info.variables['']
    for function, arrays in list(markers.items()):
        for array, found in arrays.items():
            if function and array in known:
                dimensions = shared.setdefault(array, {'dimensions': [], 'range': None})['dimensions']
                for dimension, names in enumerate(found['dimensions']):
                    if dimension == len(dimensions):
                        dimensions.append([])
                    dimensions[dimension] += [name for name in names if name in known and name not in dimensions[dimension]]
    return markers


def language_of(filename):
    """Return the language of a file, by its extension."""
    extension = filename.lower().rpartition('.')[2]
    if extension not in ('c', 'sx'):
        raise TraceError(f"{filename}: expected a C file (.c) or a struixLang file (.sx).")
    return extension


def trace_program(code, language, name, stdin='', max_steps=MAX_STEPS, path=None):
    """Run a program and return its trace. The path of a C file is needed to find its headers."""
    code = code.replace('\r\n', '\n')
    tracer = CTracer(code, max_steps, path) if language == 'c' else SxTracer(code, max_steps)
    return tracer.trace(name, stdin)
