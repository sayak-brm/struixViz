import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from struixviz import live, page
from struixviz.tracer import TraceError, trace_program


def trace(code, language='c', **options):
    return trace_program(code, language, 'test', **options)


def lines(result):
    """Return the C lines in the order in which they run."""
    return [result['code_steps'][step['step']]['line'] for step in result['steps'] if 'step' in step]


def values(result, step, name):
    """Return the values of a variable in all calls of a step."""
    return [result['calls'][call]['variables'].get(name) for call in step['frames']]


def lesson(name, file='program.c'):
    return trace(page.read(page.LESSONS, name, file))


class ExpectedStepsTest(unittest.TestCase):
    """The order of lines, worked out by hand."""

    def test_binary_search(self):
        self.assertEqual(lines(lesson('binary-search')), [
            20, 21, 22,                 # main
            3, 4, 5, 6, 7, 8, 11, 12,   # mid = 4: 16 is too small
            6, 7, 8, 9,                 # mid = 6: found
            23])

    def test_bubble_sort(self):
        result = trace('int main() {\nint a[3] = {3, 1, 2};\nfor (int p = 0; p < 2; p++)\n'
                       'for (int j = 0; j < 2 - p; j++)\nif (a[j] > a[j + 1]) {\nint t = a[j];\n'
                       'a[j] = a[j + 1];\na[j + 1] = t;\n}\nreturn a[0];\n}')
        self.assertEqual(lines(result), [
            1, 2, 3, 3,
            4, 4, 5, 6, 7, 8, 4, 4, 5, 6, 7, 8, 4, 4,  # Two comparisons, both with a swap
            3, 3, 4, 4, 5, 4, 4,                       # One comparison without a swap
            3, 3, 10])
        self.assertEqual(result['steps'][-1]['value'], 1)

    def test_factorial(self):
        result = lesson('factorial')
        self.assertEqual(lines(result), [10, 11, 3, 4, 7, 3, 4, 7, 3, 4, 7, 3, 4, 5, 12])
        deepest = next(step for step in result['steps'] if step['event'] == 'return')
        self.assertEqual(values(result, deepest, 'n'), [None, 4, 3, 2, 1])
        returned = [step['value'] for step in result['steps'] if step['event'] == 'return']
        self.assertEqual(returned, [1, 2, 6, 24, 0])


class CTraceTest(unittest.TestCase):

    def test_swap_reads_and_writes(self):
        result = trace('int main() {\nint a[2] = {1, 2};\nint t = a[0];\na[0] = a[1];\na[1] = t;\nreturn 0;\n}')
        steps = result['steps'][3:6]
        self.assertEqual([step.get('reads') for step in steps], [[[0, 0]], [[0, 1]], None])
        self.assertEqual([step.get('writes') for step in steps], [None, [[0, 0]], [[0, 1]]])
        self.assertEqual(result['contents'][steps[-1]['blocks'][0]], [2, 1])

    def test_shared_array_has_one_number(self):
        result = trace('int f(int b[]) { return b[0]; }\nint main() { int a[2] = {1, 2}; int c[2] = {1, 2}; return f(a) + f(c); }')
        call = next(step for step in result['steps'] if step['event'] == 'call' and len(step['frames']) == 2)
        outer, inner = (result['calls'][index]['variables'] for index in call['frames'])
        self.assertEqual(inner['b'], {'to': [outer['a']['ref'], 0]})
        self.assertNotEqual(outer['a'], outer['c'])

    def test_variable_without_value(self):
        code = 'int f(int set) { int x; if (set) x = 7; int y = 0; return y; }\nint main() { f(1); return f(0); }'
        result = trace(code)
        last = [step for step in result['steps'] if len(step['frames']) == 2][-1]
        self.assertIsNone(values(result, last, 'x')[1])
        result = trace('int main() { int x; return x + 1; }')
        self.assertIn('before it has a value', result['steps'][-1]['message'])

    def test_errors(self):
        for body, message in (('int a[2]; return a[-1];', "Index -1 is outside 'a'"),
                              ('int a[2]; int i = 2; a[i] = 1; return 0;', 'elements 0 to 1'),
                              ('int x = 0; return 5 / x;', 'Division by zero'),
                              ('return INPUT();', 'more input')):
            with self.subTest(body):
                last = trace(f'#include <struix.h>\nint main() {{ {body} }}')['steps'][-1]
                self.assertEqual(last['event'], 'error')
                self.assertIn(message, last['message'])
                self.assertEqual(len(last['frames']), 1)

    def test_endless_recursion(self):
        result = lesson('factorial', 'changed.c')
        self.assertEqual(result['steps'][-1]['event'], 'error')
        self.assertIn('nested calls', result['steps'][-1]['message'])

    def test_step_limit(self):
        steps = trace('int main() { while (1) ; }', max_steps=10)['steps']
        self.assertEqual(len(steps), 10)
        self.assertEqual(steps[-1]['limit'], '10 steps')
        self.assertNotIn('limit', trace('int main() { return 0; }', max_steps=3)['steps'][-1])

    def test_input_and_output(self):
        result = trace('#include <struix.h>\nint main() { int x = INPUT(); PRINT(x * 2); return 0; }', stdin='21\n')
        self.assertEqual(''.join(step.get('printed', '') for step in result['steps']), '42\n')

    def test_large_and_special_numbers(self):
        result = trace('int main() { int x = 1 << 60; float y = 2.0; return 0; }')
        step = result['steps'][-1]
        self.assertEqual(values(result, step, 'x'), [{'text': str(1 << 60)}])
        self.assertEqual(values(result, step, 'y'), [{'text': '2.0', 'number': 2.0}])

    def test_markers(self):
        found = lesson('binary-search')['markers']['find']['a']
        self.assertEqual(found, {'dimensions': [['mid', 'low', 'high']], 'range': ['low', 'high']})
        found = lesson('bubble-sort')['markers']['sort']['a']
        self.assertEqual(found, {'dimensions': [['j']], 'range': None})

    def test_printf(self):
        result = trace('#include <stdio.h>\nint main() {\nprintf("%d and ", 1);\nputs("two");\nreturn 0;\n}')
        self.assertEqual(''.join(step.get('printed', '') for step in result['steps']), '1 and two\n')
        self.assertEqual(lines(result), [2, 3, 4, 5])

    def test_header_code_is_not_shown(self):
        with tempfile.TemporaryDirectory() as folder:
            page.write(os.path.join(folder, 'twice.h'), '\n\nint twice(int x) {\nint y = 2 * x;\nreturn y;\n}\n')
            code = '#include "twice.h"\n/* two\nlines */\nint main() {\nint z = twice(4);\nreturn z;\n}'
            result = trace(code, path=os.path.join(folder, 'main.c'))
        self.assertEqual(lines(result), [4, 5, 6])
        self.assertEqual({call['function'] for call in result['calls']}, {'main'})
        self.assertEqual(result['steps'][-1]['value'], 8)
        self.assertNotIn(os.path.basename(folder), json.dumps(result))

    def test_exit(self):
        steps = trace('#include <stdlib.h>\nint main() { exit(3); return 0; }')['steps']
        self.assertEqual(steps[-1]['event'], 'end')

    def test_types(self):
        result = trace('int f(int a[], int g[][3], char s[], int *p) { return 0; }\n'
                       'int main() { int a[2]; int g[2][3]; float m[4]; return f(a, g, "x", a); }')
        types = {name: variable['type'] for name, variable in result['variables']['f'].items()}
        self.assertEqual(types, {'a': 'int *', 'g': 'int (*)[3]', 's': 'char *', 'p': 'int *'})
        types = {name: variable['type'] for name, variable in result['variables']['main'].items()}
        self.assertEqual(types, {'a': 'int[2]', 'g': 'int[2][3]', 'm': 'float[4]'})

    def test_rejected_programs(self):
        for code, message in (('int main() { return b; }', "Undefined variable 'b'"),
                              ('int f() { return 1; }', "no function 'main'"),
                              ('int main(int n) { return n; }', "Parameters of 'main'")):
            with self.subTest(code), self.assertRaisesRegex(TraceError, message):
                trace(code)


class MemoryTest(unittest.TestCase):
    """Pointers, memory from malloc and structs."""

    HEAD = '#include <stdlib.h>\nstruct Node { int value; struct Node *next; };\n'

    def last(self, body, **options):
        result = trace(f'{self.HEAD}int main() {{\n{body}\n}}', **options)
        return result, result['steps'][-1]

    def test_pointer_to_variable(self):
        result = trace('void set(int *p) { *p = 5; }\nint main() { int x = 1; set(&x); return x; }')
        write = next(step for step in result['steps'] if len(step['frames']) == 2 and 'writes' in step)
        outer, inner = (result['calls'][call] for call in write['frames'])
        self.assertEqual(outer['variables'], {'x': 5})
        self.assertEqual(inner['variables'], {'p': {'to': [outer['boxes']['x'], 0]}})
        self.assertEqual(write['writes'], [[outer['boxes']['x'], 0]])
        self.assertTrue(result['memory'][outer['boxes']['x']]['isVariable'])

    def test_unset_cells(self):
        result, step = self.last('int a[2]; int *p = malloc(8); a[1] = 3; p[0] = 4; return 0;')
        self.assertCountEqual([result['contents'][content] for content in step['blocks'].values()], [[None, 3], [4, None]])

    def test_struct(self):
        result, step = self.last('struct Node n = {1}; struct Node *p = malloc(sizeof *p); p->value = 2; p->next = &n; return 0;')
        (code, struct), = result['structs'].items()
        self.assertEqual(struct['name'], 'struct Node')
        self.assertEqual([member['isSelf'] for member in struct['members']], [False, True])
        nodes = [number for number, block in enumerate(result['memory']) if block['struct'] == code]
        self.assertEqual([result['contents'][step['blocks'][number]][0] for number in nodes], [1, 2])

    def test_freed_and_lost_memory(self):
        result, step = self.last('int *p = malloc(4); int *q = p; free(p); p = malloc(4); p = 0; return 0;')
        self.assertEqual([result['memory'][number]['place'] for number in step['gone'] + step['lost']], ['line 4', 'line 4'])
        self.assertEqual(step['leaks'], ['line 4'])

    def test_freed_memory_leads_nowhere(self):
        _, step = self.last('struct Node *p = malloc(sizeof *p); p->value = 1; p->next = malloc(sizeof *p);\nfree(p); return 0;')
        self.assertEqual((len(step['lost']), step['leaks']), (1, ['line 4']))

    def test_result_of_a_call_is_not_lost(self):
        result = trace(self.HEAD + 'struct Node *make(int n) { struct Node *p = malloc(sizeof *p); p->value = n; p->next = 0; return p; }\n'
                       'struct Node *join(struct Node *a, struct Node *b) { a->next = b; return a; }\n'
                       'int main() { struct Node *list = join(make(1), make(2)); free(list->next); free(list); return 0; }')
        self.assertTrue(all('lost' not in step for step in result['steps']))
        self.assertNotIn('leaks', result['steps'][-1])

    def test_error_texts(self):
        with tempfile.TemporaryDirectory() as folder:
            for body, message in (('int *p = 0;\nreturn *p;', 'Null pointer used'),
                                  ('int *p = malloc(4);\nfree(p); return *p;', 'The memory allocated in line 4 has already been freed'),
                                  ('int *p;\nreturn *p;', "Variable 'p' is used before it has a value"),
                                  ('int *p = malloc(4);\nfree(p); free(p); return 0;', 'free: The memory allocated in line 4 has already been freed')):
                with self.subTest(body):
                    result, step = self.last(body, path=os.path.join(folder, 'main.c'))
                    self.assertEqual(step['message'], message)
                    self.assertEqual(result['calls'][step['frames'][-1]]['line'], 5)
                    self.assertNotIn(os.path.basename(folder), json.dumps(result))

    def test_same_function_in_a_recursion(self):
        result = trace('void f(int n) { int x = n; int *p = &x; if (n) f(n - 1); *p = 9; }\nint main() { f(1); return 0; }')
        step = [step for step in result['steps'] if len(step['frames']) == 3 and step['event'] == 'return'][0]
        calls = [result['calls'][call] for call in step['frames'][1:]]
        self.assertEqual([call['variables']['x'] for call in calls], [1, 9])
        for call in calls:
            self.assertEqual(call['variables']['p'], {'to': [call['boxes']['x'], 0]})


class LiveTest(unittest.TestCase):
    """Programs that are typed into the page. Here they run outside of the browser."""

    def run_live(self, code, stdin=''):
        result = json.loads(live.run(code, stdin))
        return result.get('errors') or result['trace']['steps'][-1]

    def test_run(self):
        step = self.run_live('#include <stdio.h>\r\nint main() { int a; scanf("%d", &a); return a * 2; }', '21')
        self.assertEqual((step['event'], step['value']), ('return', 42))

    def test_mistakes(self):
        for code, line, text in (('int main() {\nint x = 1\nreturn x; }', 3, "wrong before 'return'"), ('int main() {', None, 'too early'),
                                 ('#include <foo.h>\nint main() { return 0; }', 1, "'foo.h' is not available. You can use limits.h"),
                                 ('int main() {\nint a[100000]; return 0; }', 2, "'a' is too large"), ('#include "../live.py"\nint main() { return 0; }', 1, 'is not available'), ('', None, "no function 'main'"),
                                 ('#if 1\nint main() { return 0; }', 1, 'Unterminated'), ('int main() {\nint x = ;\n}', 2, "wrong before ';'"),
                                 ('int main() {\nif () return 1; }', 2, "wrong before ')'"), ('int main() { return 0; }\n}', 2, 'too much')):
            with self.subTest(code):
                error, = self.run_live(code)
                self.assertEqual(error['line'], line)
                self.assertIn(text, error['message'])
        self.assertEqual([error['line'] for error in self.run_live('int main() {\na = 1;\nb = 2; }')], [2, 3])

    def test_limits(self):
        head = '#include <stdio.h>\n#include <stdlib.h>\n#include <struix.h>\nint main() { '
        for body, key, text in (('while (1) ;', 'limit', '2000 steps'), ('for (;;) printf("%1000d", 1);', 'limit', '100000 characters'),
                                ('int a[9000]; for (int i = 0; ; i = (i + 1) % 9000) a[i] = i;', 'limit', 'the arrays are large'),
                                ('malloc(2000000);', 'message', 'malloc: There are only'),
                                ('while (1) calloc(1000, 100);', 'message', 'calloc: There are only'),
                                ('REQUESTUNSAFE();', 'message', 'not available'), ('PYEXEC("1");', 'message', 'not available')):
            with self.subTest(body):
                self.assertIn(text, self.run_live(head + body + ' return 0; }', 'Y\n')[key])

    def test_huge_number(self):
        step = self.run_live('int main() { int x = 10; for (int i = 0; i < 14; i++) x = x * x; return 0; }')
        self.assertEqual(step['event'], 'return')


class SxTraceTest(unittest.TestCase):

    def test_words_and_stack(self):
        result = trace('DEF double 2 * END\n5 double PRINT', 'sx')
        words = [result['code_steps'][step['step']]['text'] for step in result['steps'] if 'step' in step]
        self.assertEqual(words, ['DEF', '5', 'double', '2', '*', 'PRINT'])
        self.assertEqual(result['steps'][4]['stacks'], [[5], [2]])  # The word has its own part of the stack
        self.assertEqual(result['steps'][-1]['printed'], '10\n')

    def test_variables_and_blocks(self):
        result = trace('VAR a a 1 STORE TRUE [ a FETCH "x y" ] IFTRUE', 'sx')
        before_if = next(step for step in result['steps'] if 'step' in step
                         and result['code_steps'][step['step']]['text'] == 'IFTRUE')
        self.assertEqual(before_if['globals'], {'a': 1})
        block = result['contents'][before_if['blocks'][before_if['stacks'][0][-1]['ref']]]
        self.assertEqual([item['text'] for item in block], ['a', 'FETCH', '"x y"'])

    def test_library_words_are_single_steps(self):
        result = trace('VAR a a 1 STORE a 2 +=', 'sx')
        self.assertEqual(result['steps'][-1]['globals'], {'a': 3})
        self.assertTrue(all(not step['frames'] for step in result['steps']))

    def test_error(self):
        last = trace('1 2\nBOGUS', 'sx')['steps'][-1]
        self.assertEqual((last['event'], last['stacks']), ('error', [[1, 2]]))
        self.assertIn('BOGUS', last['message'])


class LessonTest(unittest.TestCase):

    def test_output(self):
        expected = {'linear-search': ('3', '-1'), 'binary-search': ('6', '-1'),
                    'bubble-sort': ('1 2 3 4 5', '1 2 3 4 5'), 'selection-sort': ('1 2 3 4 5', '5 4 3 2 1'),
                    'insertion-sort': ('1 2 3 4 5', '1 2 3 4 5'), 'factorial': ('24', ''), 'fibonacci': ('3', '5'),
                    'merge-sort': ('1 2 3 4 5 6', '1 2 3 4 5 6'), 'quicksort': ('1 2 3 4 5 6', '1 2 3 4 5 6'),
                    'stack': ('5 6 8 3', '5'), 'queue': ('3 8 5 6', '3 8'), 'circular-queue': ('3 8 5 6 7', 'full 3 8 5 6'),
                    'heap': ('1', '1 3 4 5 8'), 'breadth-first-search': ('0 1 2 3 4 5', '0 1 2 3'),
                    'depth-first-search': ('0 1 3 2 4 5', None), 'swap': ('8 3', '3 8'), 'array-walk': ('4', ''),
                    'dynamic-array': ('50', ''), 'linked-list': ('5 8 3', '5'), 'linked-queue': ('3 8 5', '3 8 5'),
                    'list-reversal': ('4 3 2 1', '1'), 'tree-insert': ('', ''),
                    'tree-traversal': ('10 20 30 40 50', '40 20 10 30 50'), 'hash-table': ('1 0', '1 0'),
                    'adjacency-lists': ('0 2 1 3 4', '0 1 3 4')}
        self.assertEqual(set(page.lesson_ids()), set(expected))
        for name, outputs in expected.items():
            for file, output in zip(('program.c', 'changed.c'), outputs):
                if output is None:
                    continue  # Prints until it stops with an error
                with self.subTest(name=name, file=file):
                    steps = lesson(name, file)['steps']
                    self.assertEqual(''.join(step.get('printed', '') for step in steps).split(), output.split())


    def test_counts_in_answers(self):
        """The numbers that the lesson texts mention."""
        def count(name, file, what):
            result = lesson(name, file)
            steps = result['steps']
            return sum(step['event'] == 'call' for step in steps) - 1 if what == 'calls' \
                else sum(not result['memory'][block]['isVariable'] for step in steps for block, _ in step.get(what, []))
        for name, what, original, changed in (
                ('selection-sort', 'reads', 33, 33), ('insertion-sort', 'reads', 23, 13), ('fibonacci', 'calls', 9, 15),
                ('merge-sort', 'reads', 58, 72), ('quicksort', 'reads', 30, 61),
                ('hash-table', 'reads', 14, 26)):
            with self.subTest(name):
                self.assertEqual((count(name, 'program.c', what), count(name, 'changed.c', what)), (original, changed))

    def test_errors_in_answers(self):
        for name, message in (('stack', "Index 4 is outside 'items'"), ('queue', "Index 4 is outside 'items'"),
                              ('depth-first-search', 'Too many nested calls'), ('array-walk', "Index 4 is outside 'word'"),
                              ('dynamic-array', 'has already been freed'), ('linked-list', 'has already been freed'),
                              ('linked-queue', 'has already been freed')):
            self.assertIn(message, lesson(name, 'changed.c')['steps'][-1]['message'])

    def test_programs_free_their_memory(self):
        """Only the lessons that say so leave memory behind."""
        for name in page.lesson_ids():
            leaks = lesson(name)['steps'][-1].get('leaks')
            says_so = any('does not free' in text for text in page.load_lesson(name)['intro'])
            self.assertEqual(bool(leaks), says_so, name)

    def test_lost_nodes(self):
        self.assertEqual(len(lesson('list-reversal', 'changed.c')['steps'][-1]['lost']), 3)

    def test_growth(self):
        self.assertEqual(page.measure_growth('linear-search', {'measure': 'reads', 'sizes': [4, 32]}), [[4, 4], [32, 32]])
        self.assertEqual(page.measure_growth('fibonacci', {'measure': 'calls', 'sizes': [4, 10]}), [[4, 9], [10, 177]])


class ViewTest(unittest.TestCase):

    def test_range(self):
        views = lesson('merge-sort')['views']
        self.assertEqual(views, [{'kind': 'range', 'arguments': [['sort', 'a'], ['sort', 'low'], ['sort', 'high']]}])

    def test_global_and_shadowed_names(self):
        result = trace('int a[2]; int low;\nint f(int low) {\n#pragma viz range a low low // comment\nreturn low; }\n'
                       'int main() { return f(1); }')
        self.assertEqual(result['views'][0]['arguments'], [['', 'a'], ['f', 'low$2'], ['f', 'low$2']])

    def test_mistakes(self):
        for pragma, message in (('range a', 'Expected'), ('circle a', 'Expected'), ('', 'Expected'),
                                ('range g low high', "variable 'low' that is declared before")):
            with self.subTest(pragma), self.assertRaisesRegex(TraceError, message + r'.*\(line 2\)'):
                trace(f'int main() {{\n#pragma viz {pragma}\nint a[2]; return 0; }}')

    def test_tree_and_graph(self):
        self.assertEqual(lesson('heap')['views'], [{'kind': 'tree', 'arguments': [['main', 'heap'], ['main', 'size']]}])
        self.assertEqual(lesson('breadth-first-search')['views'], [{'kind': 'graph', 'arguments': [['', 'edges'], ['', 'visited']]}])

    def test_global_markers(self):
        self.assertEqual(lesson('queue')['markers']['']['items']['dimensions'], [['rear', 'front']])
        self.assertEqual(lesson('breadth-first-search')['markers']['']['edges']['dimensions'], [[], []])

    def test_only_code_that_is_compiled(self):
        for code in ('#if 0\n#pragma viz circle x\n#endif\n', '/*\n#pragma viz circle x\n*/\n', '#pragma once\n'):
            self.assertEqual(trace(code + 'int main() { return 0; }')['views'], [])

    def test_names_mean_the_same_as_in_c(self):
        result = trace('int f(int a[], int n) { return n; }\nint a[3]; int n;\n#pragma viz tree a n\n'
                       'int main() {\nint n = 1;\n{\nint n = 2;\n#pragma viz tree a n\n}\n#pragma viz tree a n\nreturn f(a, 1); }')
        self.assertEqual([view['arguments'] for view in result['views']],
                         [[['', 'a'], ['', 'n']], [['', 'a'], ['main', 'n$3']], [['', 'a'], ['main', 'n$2']]])

    def test_functions_with_a_result(self):
        self.assertEqual(lesson('merge-sort')['returns'], {'merge': '', 'sort': '', 'main': 'int'})


class CommandLineTest(unittest.TestCase):

    def run_viz(self, folder, *args):
        environment = {**os.environ, 'STRUIXLANG': os.path.abspath(os.environ.get('STRUIXLANG') or os.path.join(ROOT, 'struixLang'))}
        return subprocess.run([sys.executable, os.path.join(ROOT, 'struixViz.py'), *args], cwd=folder,
                              capture_output=True, encoding='utf-8', timeout=60, env=environment)

    def test_commands(self):
        with tempfile.TemporaryDirectory() as folder:
            page.write(os.path.join(folder, 'a.c'), 'int main() { return 5; } // </script>')
            page.write(os.path.join(folder, 'bad.c'), 'int main() { return b; }')
            self.assertEqual(self.run_viz(folder, 'a.c').returncode, 0)
            self.assertEqual(page.read(folder, 'a.viz.html').count('</script>'), 2)
            self.assertEqual(self.run_viz(folder, 'a.c', '--json').returncode, 0)
            self.assertEqual(json.loads(page.read(folder, 'a.trace.json'))['steps'][-1]['value'], 5)
            result = self.run_viz(folder, 'bad.c')
            self.assertEqual(result.returncode, 1)
            self.assertIn("Undefined variable 'b' (bad.c, line 1)", result.stderr)
            for args in (['missing.c'], ['a.txt'], ['--lesson', 'none']):
                result = self.run_viz(folder, *args)
                self.assertEqual(result.returncode, 1, args)
                self.assertNotIn('Traceback', result.stderr)
            self.assertFalse(os.path.exists(os.path.join(folder, 'bad.viz.html')))


if __name__ == '__main__':
    unittest.main()
