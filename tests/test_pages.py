"""Checks the pages in a browser. Needs: pip install playwright, playwright install chromium"""

import os
import pathlib
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from struixviz import page, site

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

PICTURE = "document.querySelector('.picture').innerHTML + document.querySelector('.code').innerHTML"
CONTRAST = """() => {
  const parse = text => text.match(/[\\d.]+/g).map(Number);
  const light = color => { const [r, g, b] = parse(color).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * r + .7152 * g + .0722 * b; };
  const back = e => { if (e.tagName === 'text' && e.parentElement.tagName === 'g') return getComputedStyle(e.parentElement.querySelector('rect')).fill;
    for (; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (parse(c)[3] !== 0) return c; } return 'rgb(255,255,255)'; };
  const low = [];
  for (const e of document.querySelectorAll('body *')) {
    if (!e.checkVisibility() || e.closest('.outside, :disabled') || ![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const [a, b] = [light(getComputedStyle(e).color), light(back(e))];
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (ratio < 4.5) low.push(`${e.tagName}.${e.getAttribute('class')} ${ratio.toFixed(1)}`);
  }
  return low;
}"""


@unittest.skipIf(sync_playwright is None, 'playwright is not installed')
class PageTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = pathlib.Path(folder.name)
        site.build(cls.folder)
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        browser = playwright.chromium.launch(channel=os.environ.get('BROWSER_CHANNEL') or None)
        cls.addClassCleanup(browser.close)
        cls.browser = browser

    def open(self, name, **options):
        context = self.browser.new_context(**{'viewport': {'width': 1280, 'height': 800}, **options})
        self.addCleanup(context.close)
        context.set_default_timeout(4000)
        tab = context.new_page()
        self.errors = []
        tab.on('pageerror', lambda error: self.errors.append(str(error)))
        tab.on('request', lambda request: request.url.startswith('file:') or self.errors.append(request.url))
        tab.goto((self.folder / f'{name}.html').as_uri())
        return tab

    def pages(self):
        return [file.stem for file in self.folder.glob('*.html') if file.stem != 'index']

    def test_every_step_back_and_forward(self):
        """Going back gives the same picture, and no step of any page fails."""
        for name in self.pages():
            with self.subTest(name):
                tab = self.open(name)
                same = tab.evaluate(f"""() => {{
                    setMode(false);
                    const last = Math.min(trace.steps.length, 150) - 1;
                    const seen = [];
                    for (let i = 0; i <= last; i++) {{ go(i); seen.push({PICTURE}); }}
                    for (let i = last; i >= 0; i--) {{ go(i); if (seen[i] !== {PICTURE}) return i; }}
                    return true;
                }}""")
                self.assertIs(same, True)
                self.assertEqual(self.errors, [])

    def test_lessons_first_middle_last(self):
        expected = {
            'linear-search': (3, 9, 'numbers', ['3']),
            'binary-search': (3, 9, 'a', ['6']),
            'bubble-sort': (3, 40, 'a', ['1', '2', '3', '4', '5']),
            'factorial': (0, 9, None, ['24']),
            'selection-sort': (3, 40, 'a', ['1', '2', '3', '4', '5']),
            'insertion-sort': (3, 30, 'a', ['1', '2', '3', '4', '5']),
            'fibonacci': (0, 20, None, ['3']),
            'merge-sort': (3, 120, 'a', ['1', '2', '3', '4', '5', '6']),
            'quicksort': (3, 60, 'a', ['1', '2', '3', '4', '5', '6']),
            'stack': (0, 9, 'items', ['5', '6', '8', '3']),
            'queue': (0, 9, 'items', ['3', '8', '5', '6']),
            'circular-queue': (0, 9, 'items', ['3', '8', '5', '6', '7']),
            'heap': (0, 40, 'heap', ['1']),
            'breadth-first-search': (0, 60, 'queue', ['0', '1', '2', '3', '4', '5']),
            'depth-first-search': (0, 60, 'visited', ['0', '1', '3', '2', '4', '5']),
            'swap': (0, 5, None, ['8', '3']),
            'array-walk': (0, 8, 'word', ['4']),
            'dynamic-array': (0, 30, None, ['50']),
            'linked-list': (0, 20, None, ['5', '8', '3']),
            'linked-queue': (0, 20, None, ['3', '8', '5']),
            'list-reversal': (0, 50, None, ['4', '3', '2', '1']),
            'tree-insert': (0, 60, None, []),
            'tree-traversal': (0, 60, None, ['10', '20', '30', '40', '50']),
            'hash-table': (0, 60, None, ['1', '0']),
            'adjacency-lists': (0, 80, None, ['0', '2', '1', '3', '4'])}
        for name, (_, middle, array, output) in expected.items():
            with self.subTest(name):
                tab = self.open(name)
                self.assertTrue(tab.locator('#lesson').is_visible())
                self.assertIn('main starts', tab.locator('#story').inner_text())
                tab.evaluate(f'go({middle})')
                self.assertEqual(tab.locator('#code .next').count(), 1)
                if array:
                    self.assertGreaterEqual(tab.locator('.cell').count(), 4)
                tab.evaluate('go(trace.steps.length - 1)')
                self.assertEqual(tab.locator('#output').text_content().replace('Output', '').split(), output)
                self.assertIn('The program ends', tab.locator('#story').inner_text())
                self.assertEqual(self.errors, [])

    def test_binary_search_picture(self):
        tab = self.open('binary-search')
        tab.evaluate("go(trace.steps.findIndex((s, i) => i > 12 && s.event === 'line' && position(s).line === 8))")
        self.assertEqual(tab.locator('.cell.outside').count(), 5)
        labels = {marker: tab.locator('.cell', has=tab.get_by_text(marker, exact=True)).locator('.index').inner_text()
                  for marker in ('low', 'mid', 'high')}
        self.assertEqual(labels, {'low': '5', 'mid': '6', 'high': '8'})

    def test_questions(self):
        tab = self.open('linear-search')
        def to_question():
            for _ in range(30):
                if tab.locator('#question').is_visible():
                    return
                tab.keyboard.press('ArrowRight')
            self.fail('No question')
        to_question()
        self.assertIn('Which line runs next', tab.locator('#question').inner_text())
        before = tab.locator('#count').inner_text()
        tab.keyboard.press('ArrowRight')  # Does not give the answer away
        self.assertEqual(tab.locator('#count').inner_text(), before)
        tab.locator('#code li').nth(4).click()
        self.assertIn('Yes, line 5', tab.locator('#question').inner_text())
        self.assertIn('i = 0', tab.locator('#question').inner_text())
        tab.keyboard.press('Enter')
        self.assertFalse(tab.locator('#question').is_visible())
        to_question()
        tab.locator('#code li').nth(5).press('Enter')
        self.assertIn('Not line 6', tab.locator('#question').inner_text())
        tab.locator('#code li').nth(8).click()
        text = tab.locator('#question').inner_text()
        self.assertIn('It is line 4', text)
        self.assertIn('a[0] = 4', text)
        self.assertIn('Right first time: 1 of 2', text)
        self.assertEqual(self.errors, [])

    def test_every_lesson_has_its_picture(self):
        for name, text in {'swap': 'Pointers', 'linked-list': 'list', 'linked-queue': 'list', 'list-reversal': 'list',
                           'tree-insert': 'tree', 'tree-traversal': 'tree', 'hash-table': 'table list',
                           'adjacency-lists': 'neighbours list'}.items():
            with self.subTest(name):
                tab = self.open(name)
                tab.evaluate('setMode(false)')
                seen = tab.evaluate("trace.steps.map((_, i) => { go(i); return byId('structs').innerText; }).join(' ')")
                self.assertIn(text, ' '.join(seen.split()))

    def test_every_question(self):
        """Each question of a lesson accepts its answer. A lesson asks enough, but not too much."""
        for name in page.lesson_ids():
            with self.subTest(name):
                tab = self.open(name)
                count = tab.evaluate('questions.size')
                self.assertTrue(2 <= count <= 24, count)
                failed = tab.evaluate("""() => [...questions].filter(([step, question]) => {
                    go(step);
                    next();
                    const text = byId('question').innerText;
                    if (question.kind === 'line') byId('code').children[question.answer - 1].click();
                    else {
                        byId('question').querySelector('input').value = question.answer;
                        byId('question').querySelector('form').requestSubmit();
                    }
                    return !byId('question').innerText.startsWith('Yes') || /undefined|NaN|\\$/.test(text + byId('question').innerText);
                }).map(([step]) => step)""")
                self.assertEqual(failed, [])
                self.assertEqual(self.errors, [])

    def test_cell_question(self):
        tab = self.open('bubble-sort')
        tab.evaluate("go([...questions].find(([, question]) => question.kind === 'cell')[0])")
        tab.keyboard.press('ArrowRight')
        self.assertIn('What will a[0] hold?', tab.locator('#question').inner_text())
        tab.keyboard.type('x')
        tab.keyboard.press('Enter')  # Not a number, so not counted as a try
        tab.locator('#question input').fill('5')
        tab.keyboard.press('Enter')
        self.assertIn('Not 5', tab.locator('#question').inner_text())
        tab.keyboard.type('2')
        tab.keyboard.press('Enter')
        self.assertIn('Yes, 2.', tab.locator('#question').inner_text())
        self.assertIn('a[1] = 2', tab.locator('#question').inner_text())

    def test_call_tree(self):
        tab = self.open('fibonacci')
        tab.evaluate('setMode(false)')
        self.assertFalse(tab.locator('#calls').is_visible())
        tab.evaluate("go(trace.steps.findIndex(step => step.event === 'return'))")
        self.assertEqual(tab.locator('#calls .running text').all_text_contents(), ['fib(1)', '= 1'])
        self.assertEqual(tab.locator('#calls .waiting').count(), 3)
        tab.evaluate('go(trace.steps.length - 1)')
        self.assertEqual(tab.locator('#calls .done').count(), 9)
        overlaps = tab.evaluate("""() => { const boxes = [...document.querySelectorAll('#calls rect')].map(e => e.getBoundingClientRect());
            return boxes.some((a, i) => boxes.some((b, j) => i < j && a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom)); }""")
        self.assertFalse(overlaps)
        self.assertFalse(self.open('factorial').locator('#calls').is_visible())

    def test_segments(self):
        tab = self.open('merge-sort')
        tab.evaluate("setMode(false); go(trace.steps.findIndex(step => step.event === 'call' && step.frames.length === 4))")
        self.assertEqual(tab.locator('.array').first.locator('.cell.outside').count(), 4)
        self.assertIn('outside low to high', tab.locator('.array').first.inner_text())
        tab.evaluate("go(trace.steps.findIndex(step => step.event === 'return'))")
        self.assertIn('sort is done', tab.locator('#story').inner_text())

    def test_global_markers_in_every_function(self):
        tab = self.open('queue')
        tab.evaluate("setMode(false); go(trace.steps.findIndex(step => step.event === 'return' && step.frames[1].function === 'take'))")
        self.assertEqual(tab.locator('.marker').all_inner_texts(), ['front', 'rear'])

    def test_heap_tree(self):
        tab = self.open('heap')
        tab.evaluate("setMode(false); go(trace.steps.findIndex(step => step.printed) - 1)")
        self.assertEqual(tab.locator('.diagram text:not([class])').all_text_contents(), ['1', '3', '8', '5', '4'])
        self.assertEqual(tab.locator('.diagram line').count(), 4)
        tab.evaluate("go(trace.steps.findIndex((step, i) => i > 60 && step.writes && step.frames.length > 1))")
        self.assertEqual(tab.locator('.diagram .set').count(), 1)

    def test_graph(self):
        tab = self.open('breadth-first-search')
        tab.evaluate("setMode(false); go(trace.steps.length - 1)")
        self.assertEqual(tab.locator('.diagram line').count(), 6)
        self.assertEqual(tab.locator('.diagram text:not([class])').count(), 6)
        self.assertEqual(tab.locator('.diagram .detail').all_text_contents(), ['✓'] * 6)
        tab.evaluate("go(trace.steps.findIndex(step => (step.reads || []).some(([block, index]) => index === 1) && step.frames.length > 1))")
        self.assertEqual(tab.locator('.diagram line.used').count(), 1)
        self.assertIn('0 to 1', tab.locator('.diagram svg').get_attribute('aria-label'))

    def make(self, code):
        """Open the page of a program."""
        source = self.folder / 'made.c'
        page.write(source, code)
        page.write(self.folder / 'made.html', page.program_page(str(source)))
        return self.open('made')

    def test_loop_in_graph(self):
        tab = self.make('int main() {\nint e[2][2] = {{1, 1}, {1, 0}};\n#pragma viz graph e\nint x = e[0][0];\nreturn x;\n}')
        tab.evaluate('go(3)')
        self.assertEqual((tab.locator('.diagram path.used').count(), tab.locator('.diagram line').count()), (1, 1))
        self.assertIn('0 to 0', tab.locator('.diagram svg').get_attribute('aria-label'))

    def test_names_that_javascript_knows(self):
        tab = self.make('int toString;\nint constructor(int __proto__[], int valueOf) { return __proto__[valueOf]; }\n'
                        'int main() { int constructor2[2] = {1, 2}; int hasOwnProperty = 1; int x[1];\n'
                        'return constructor(constructor2, hasOwnProperty); }')
        for step in range(tab.evaluate('trace.steps.length')):
            tab.evaluate(f'go({step})')
            self.assertNotRegex(tab.locator('main').inner_text(), 'function|native|undefined|object')
        self.assertEqual(self.errors, [])
        tab = self.make('int main() { int constructor[2]; constructor[0] = 1; return constructor[0]; }')
        tab.evaluate('go(3)')
        self.assertEqual(tab.locator('.array h3').inner_text(), 'constructor in main')

    def test_one_way_edges(self):
        source = self.folder / 'arrows.c'
        page.write(source, 'int main() {\nint e[3][3] = {{0, 1, 0}, {0, 0, 1}, {0, 1, 0}};\n#pragma viz graph e\nreturn e[0][1];\n}')
        page.write(self.folder / 'arrows.html', page.program_page(str(source)))
        tab = self.open('arrows')
        tab.evaluate('go(2)')
        self.assertEqual((tab.locator('.diagram line').count(), tab.locator('.diagram polygon').count()), (2, 1))

    LIST = '''#include <stdlib.h>
struct Node { int value; struct Node *next; };
struct Node *push(struct Node *list, int value) {
    struct Node *node = malloc(sizeof *node);
    node->value = value;
    node->next = list;
    return node;
}
'''

    def check_steps(self, tab):
        """Draw each step forwards and backwards."""
        same = tab.evaluate(f"""() => {{
            const seen = [];
            for (let i = 0; i < trace.steps.length; i++) {{ go(i); seen.push({PICTURE}); }}
            for (let i = trace.steps.length - 1; i >= 0; i--) {{ go(i); if (seen[i] !== {PICTURE}) return i; }}
            return !seen.some(text => /undefined|NaN|\\[object/.test(text));
        }}""")
        self.assertIs(same, True)
        self.assertEqual(self.errors, [])

    def labels(self, tab, kind=''):
        return tab.locator(f'.diagram {kind} text:not([class])').all_text_contents()

    def test_pointers_to_variables(self):
        tab = self.make('void swap(int *a, int *b) { int old = *a;\n*a = *b;\n*b = old;\n}\n'
                        'int main() { int x = 1; int y = 2;\nswap(&x, &y);\nreturn 0; }')
        self.check_steps(tab)
        tab.evaluate("go(trace.steps.findIndex(step => step.event === 'return'))")
        self.assertEqual(self.labels(tab), ['a', 'x = 2', 'b', 'y = 1'])
        self.assertEqual(tab.locator('.diagram polygon').count(), 2)
        self.assertIn('→ x', tab.locator('.frame.current').inner_text())
        questions = tab.evaluate("[...questions.values()].filter(question => question.kind === 'cell')")
        self.assertEqual([(question['name'], question['answer']) for question in questions], [('x', 2), ('y', 1)])

    def test_pointer_that_moves(self):
        tab = self.make('int main() { int v[3] = {4, 5, 6}; int sum = 0;\nfor (int *p = v; p < v + 3; p++) sum += *p;\nreturn sum; }')
        self.check_steps(tab)
        tab.evaluate('go(5)')
        self.assertEqual(tab.locator('.cell', has=tab.locator('.marker')).locator('.index').inner_text(), '0')
        tab.evaluate("go(trace.steps.findIndex(step => topFrame(step).variables.p && topFrame(step).variables.p.to[1] === 3))")
        self.assertIn('p points just after the last cell', tab.locator('#arrays').inner_text())

    def test_freed_and_lost_arrays(self):
        tab = self.make('#include <stdlib.h>\nint main() { int *p = malloc(8); p[0] = 1;\nint *q = malloc(4); q = 0;\nfree(p);\nreturn p[0]; }')
        self.check_steps(tab)
        tab.evaluate('go(trace.steps.length - 1)')
        self.assertIn('already been freed', tab.locator('#story').inner_text())
        text = tab.locator('#arrays').inner_text()
        self.assertIn('This memory has been freed', text)
        self.assertIn('Nothing points to this memory', text)
        self.assertEqual(tab.locator('.array.gone').count(), 1)
        self.assertIn('NULL', tab.locator('.frame.current').inner_text())

    def test_list(self):
        tab = self.make(self.LIST + 'int main() { struct Node *list = NULL;\nfor (int i = 1; i < 4; i++) list = push(list, i);\n'
                        'struct Node *last = list->next->next;\nlist->next->next = list;\nlist = list->next;\nfree(list);\nlast = NULL;\nreturn 0; }')
        self.check_steps(tab)
        tab.evaluate("go(trace.steps.findIndex(step => position(step) && position(step).line === 11))")
        self.assertEqual(self.labels(tab), ['3', '2', '1'])
        self.assertEqual(tab.locator('.diagram polygon').count(), 2)
        places = tab.locator('.diagram rect').evaluate_all('all => all.map(rect => rect.getAttribute("x"))')
        tab.evaluate("go(trace.steps.length - 1)")
        self.assertEqual(tab.locator('.diagram rect').evaluate_all('all => all.map(rect => rect.getAttribute("x"))'), places)
        self.assertEqual(self.labels(tab, '.gone'), ['2'])
        self.assertEqual(self.labels(tab, '.lost'), ['3', '1'])
        self.assertIn('did not free the memory allocated in line 4', tab.locator('#story').inner_text())

    def test_tree_of_structs(self):
        tab = self.make('''#include <stdlib.h>
struct Tree { int key; struct Tree *left; struct Tree *right; };
struct Tree *insert(struct Tree *tree, int key) {
    if (tree == NULL) { tree = calloc(1, sizeof *tree); tree->key = key; return tree; }
    if (key < tree->key) tree->left = insert(tree->left, key); else tree->right = insert(tree->right, key);
    return tree;
}
int main() { struct Tree *root = NULL; int keys[4] = {5, 2, 8, 3};
for (int i = 0; i < 4; i++) root = insert(root, keys[i]);
return 0; }''')
        self.check_steps(tab)
        tab.evaluate("go(trace.steps.findIndex(step => step.frames.length === 4) + 1)")
        self.assertEqual(self.labels(tab, '.waiting'), ['2', '5'])
        tab.evaluate("go(trace.steps.length - 1)")
        boxes = tab.locator('.diagram g:has(rect)').evaluate_all('all => all.map(g => [g.textContent, +g.firstChild.getAttribute("x"), +g.firstChild.getAttribute("y")])')
        self.assertEqual([label for label, x, y in sorted(boxes, key=lambda box: box[1])], ['2', '3', '5', '8'])
        self.assertEqual([label for label, x, y in sorted(boxes, key=lambda box: box[2])][0], '5')

    def test_texts_fit_into_their_boxes(self):
        for name in page.lesson_ids():
            with self.subTest(name):
                tab = self.open(name)
                wide = tab.evaluate("""() => { setMode(false); const wide = new Set();
                    trace.steps.forEach((_, i) => { go(i); for (const box of document.querySelectorAll('.diagram g'))
                        for (const text of box.querySelectorAll('text'))
                            if (text.getBBox().width > box.querySelector('rect').getBBox().width) wide.add(text.textContent); });
                    return [...wide]; }""")
                self.assertEqual(wide, [])

    def test_table_of_lists(self):
        tab = self.make(self.LIST + 'struct Node *table[3];\nint main() { for (int i = 1; i < 6; i++)\ntable[i % 3] = push(table[i % 3], i);\nreturn 0; }')
        self.check_steps(tab)
        tab.evaluate("go(trace.steps.length - 1)")
        boxes = tab.locator('.diagram g:has(rect)').evaluate_all('all => all.map(g => [+g.firstChild.getAttribute("y"), +g.firstChild.getAttribute("x"), g.textContent])')
        rows = {}
        for y, _, label in sorted(boxes):
            rows.setdefault(y, []).append(label.replace('NULL', ''))
        self.assertEqual(list(rows.values()), [['[0]', '3'], ['[1]', '4', '1'], ['[2]', '5', '2']])

    def test_names_of_cells(self):
        tab = self.make('#include <stdlib.h>\nstruct In { int v[2]; };\nstruct S { int n; int a[3]; struct In in; };\nint main() {\n'
                        'struct S s = {0};\ns.a[1] = 7;\ns.n = 2;\ns.in.v[1] = 3;\nstruct S *p = malloc(sizeof *p);\np->a[2] = 4;\np->n = 5;\n'
                        'struct S all[2] = {{0}, {0}};\nall[1].a[0] = 6;\nint m[2][2] = {{0}, {0}};\nm[1][0] = 8;\nfree(p);\nreturn 0; }')
        names = tab.evaluate("[...questions.values()].map(question => `${question.name} = ${question.answer}`)")
        self.assertEqual(names, ['s.a[1] = 7', 's.n = 2', 's.in.v[1] = 3', 'p->a[2] = 4', 'p->n = 5', 'all[1].a[0] = 6', 'm[1][0] = 8'])

    def test_large_memory(self):
        for body, note in (('char *p = calloc(200000, 1);\np[5] = 65; p[1000] = 1;\nfree(p);', '199700 more cells are not shown. Cell 1000 was set.'),
                           ('int a[9000]; int i = 8000;\na[i] = 1;\nint b = a[i];', 'i is at cell 8000. 8700 more cells'),
                           ('int g[90][60] = {{1}};\ng[80][3] = 2;', 'first 40 of 90 rows and 40 of 60 columns'),
                           ('struct { int x; } s[90]; s[0].x = 1;', '50 more rows are not shown'),
                           ('char t[9000]; for (int i = 0; i < 3; i++) t[i] = 65; t[3] = 0; char *u = t; u++;', '8700 more cells')):
            with self.subTest(body):
                tab = self.make(f'#include <stdlib.h>\nint main() {{ {body}\nreturn 0; }}')
                text, time = tab.evaluate("""() => { const start = performance.now(); const seen = [];
                    trace.steps.forEach((_, i) => { go(i); seen.push(document.querySelector('.picture').textContent); });
                    return [seen.join(' '), (performance.now() - start) / trace.steps.length]; }""")
                self.assertIn(note, text)
                self.assertLess(tab.locator('*').count(), 6000)
                self.assertLess(time, 300)
                self.assertEqual(self.errors, [])

    def test_struct_table(self):
        tab = self.make('struct Person { char name[6]; int age; };\nint main() { struct Person all[2] = {{"Ada", 36}, {"Alan", 41}};\n'
                        'struct Person *p = all; p++; p->age = 42;\nreturn 0; }')
        self.check_steps(tab)
        tab.evaluate("go(trace.steps.length - 1)")
        self.assertEqual(tab.locator('#structs tr').last.inner_text().split(), ['p', '1', '"Alan"', '42'])

    def test_growth(self):
        tab = self.open('linear-search')
        tab.get_by_text('How does the work grow?').click()
        self.assertEqual(tab.locator('.growth tr').last.inner_text().split(), ['32', '32'])

    def test_modes_and_programs(self):
        tab = self.open('binary-search')
        tab.get_by_role('button', name='Explore').click()
        self.assertFalse(tab.locator('#lesson').is_visible())
        for _ in range(40):
            tab.keyboard.press('ArrowRight')
        self.assertFalse(tab.locator('#question').is_visible())
        self.assertIn('Step 18 of 18', tab.locator('#count').inner_text())
        tab.get_by_role('button', name='Changed').click()
        self.assertIn('Step 1 of 26', tab.locator('#count').inner_text())
        source = self.folder / 'stack.sx'
        page.write(source, 'DEF double 2 * END\n[ 5 double PRINT ] RUN')
        page.write(self.folder / 'stack.html', page.program_page(str(source)))
        tab = self.open('stack')
        self.assertFalse(tab.locator('#modes').is_visible())
        self.assertTrue(tab.locator('#stack').is_visible())

    def test_function_named_like_a_word(self):
        source = self.folder / 'words.c'
        page.write(source, 'int SWAP(int a[]) { return a[0]; }\nint main() { int a[2] = {4, 5}; return SWAP(a); }')
        page.write(self.folder / 'words.html', page.program_page(str(source)))
        tab = self.open('words')
        self.assertIn('$', tab.evaluate("trace.calls.map(call => call.function).join()"))
        for step in range(tab.evaluate('trace.steps.length')):
            tab.evaluate(f'go({step})')
            self.assertNotIn('$', tab.locator('.picture').inner_text())
        self.assertIn('main returns', tab.locator('#story').inner_text())

    def test_play_and_bars(self):
        tab = self.open('bubble-sort')
        tab.get_by_role('button', name='Explore').click()
        tab.get_by_label('Bars').check()
        tab.evaluate('go(trace.steps.length - 6)')
        self.assertGreater(tab.locator('.bar').count(), 0)
        tab.get_by_label('Speed').select_option('250')
        tab.get_by_role('button', name='Play').click()
        tab.wait_for_function('current === trace.steps.length - 1 && !timer', timeout=5000)

    def test_map(self):
        """The map has a mark for each step, can be dragged, and does not give answers away in Learn mode."""
        tab = self.open('bubble-sort')
        self.assertEqual(tab.evaluate("[document.querySelector('#mapDone path').getAttribute('d').split('M').length - 1, trace.steps.filter(lineOf).length]"), [93, 93])
        self.assertFalse(tab.locator('.map .later').is_visible())
        self.assertEqual(tab.locator('.mapMark').count(), tab.evaluate('questions.size'))
        tab.get_by_role('button', name='Explore').click()
        self.assertTrue(tab.locator('.map .later').is_visible())
        self.assertEqual(tab.locator('.mapMark').count(), 0)
        box = tab.locator('#map').bounding_box()
        at = lambda step: box['x'] + (step + .5) / 93 * box['width']
        tab.mouse.move(at(20), box['y'] + 20)
        tab.mouse.down()
        self.assertIn('Step 21 of 93', tab.locator('#count').inner_text())
        tab.mouse.move(at(60), box['y'] - 90)  # Also when the pointer leaves the map
        self.assertIn('Step 61 of 93', tab.locator('#count').inner_text())
        tab.mouse.up()
        tab.mouse.move(at(30), box['y'] + 20)
        self.assertEqual(tab.evaluate('current'), 60)
        now = tab.locator('#mapNow').bounding_box()
        self.assertAlmostEqual(now['x'] + now['width'] / 2, at(60), delta=1)
        tab.locator('#slider').press('ArrowRight')
        self.assertEqual(tab.evaluate('current'), 61)
        self.assertRegex(tab.locator('#slider').get_attribute('aria-valuetext'), r'^Step 62 of 93, line \d+$')
        self.assertEqual(self.errors, [])

    def test_answers_on_the_map(self):
        tab = self.open('linear-search')
        for index, (first, kind) in enumerate(((True, 'right'), (False, 'wrong'))):
            tab.evaluate(f"go([...questions.keys()][{index}])")
            tab.keyboard.press('ArrowRight')
            right = tab.evaluate('questions.get(current).answer')
            for line in [right] if first else [1, right]:
                tab.locator('#code li').nth(line - 1).click()
            self.assertEqual(tab.locator(f'.mapMark.{kind}').count(), 1)
        self.assertIn('cells read', tab.locator('#count').inner_text())  # The lesson says to watch this
        self.assertIn('questions left' if tab.evaluate('questions.size') > 3 else 'question left', tab.locator('#count').inner_text())

    def test_contrast_of_questions(self):
        """Every state of a question can be read: open, after a wrong try, answered, and with the score of earlier ones."""
        for scheme in ('light', 'dark'):
            with self.subTest(scheme):
                tab = self.open('bubble-sort', color_scheme=scheme)
                kinds = set()
                for step, question in tab.evaluate('[...questions].slice(0, 6)'):
                    tab.evaluate(f'go({step}); next()')
                    self.assertEqual(tab.evaluate(CONTRAST), [])
                    tab.evaluate(f"answer({question['answer']} + 1)")
                    self.assertEqual(tab.evaluate(CONTRAST), [])
                    tab.evaluate(f"answer({question['answer']})")
                    self.assertIn('Right first time', tab.locator('#question .note').inner_text())
                    self.assertEqual(tab.evaluate(CONTRAST), [])
                    kinds.add(question['kind'])
                self.assertEqual(kinds, {'line', 'cell'})

    def test_old_value(self):
        """A variable that changed shows its value from before, but one that is new or had no value does not."""
        tab = self.make('int main() { int a = 4; int b;\na = 5;\nb = 6;\nreturn a; }')
        old = []
        for step in range(tab.evaluate('trace.steps.length')):
            tab.evaluate(f'go({step})')
            old += tab.locator('.variables .changed').all_text_contents()
        self.assertEqual(old, ['a4', 'b?', 'a45', 'b6'])
        tab.evaluate("go(trace.steps.findIndex(step => topFrame(step).variables.a === 5))")
        self.assertEqual(tab.locator('.variables s').all_text_contents(), ['4'])

    def test_parts_of_the_code(self):
        code = '/* int x;\n   "text" */\nint main() { // for\n    char *s = "/* no */ int";\n    #pragma other // x\n    char c = \'"\'; return 0; }'
        tab = self.make(code)
        self.assertEqual(tab.locator('#code code').all_text_contents(), code.split('\n'))
        self.assertEqual(tab.locator('#code i').all_text_contents(), ['/* int x;', '   "text" */', '// for', '    #pragma other // x'])
        self.assertEqual(tab.locator('#code b').all_text_contents(), ['int', 'char', 'char', 'return'])

    def test_hold_button(self):
        tab = self.open('bubble-sort')
        tab.locator('#next').hover()
        tab.mouse.down()
        tab.locator('#question').wait_for()  # Holding does not skip a question
        at = tab.evaluate('current')
        self.assertEqual(at, tab.evaluate('[...questions.keys()][0]'))
        tab.wait_for_timeout(400)
        tab.mouse.up()
        self.assertEqual(tab.evaluate('current'), at)
        tab.get_by_role('button', name='Explore').click()
        tab.locator('#next').click()
        self.assertEqual(tab.evaluate('current'), at + 1)

    def test_key_after_hold(self):
        """The keyboard works on a button that was held, also if the pointer left it or the run ended."""
        tab = self.open('binary-search')
        tab.evaluate('setMode(false)')
        button = tab.locator('#next')
        button.hover()
        tab.mouse.down()
        tab.wait_for_function('current >= 3')
        tab.mouse.move(5, 5)
        tab.mouse.up()
        at = tab.evaluate('current')
        button.press('Enter')
        self.assertEqual(tab.evaluate('current'), at + 1)
        button.hover()
        tab.mouse.down()
        tab.wait_for_function('current === trace.steps.length - 1', timeout=8000)
        tab.mouse.up()
        tab.evaluate('go(0)')
        button.press('Enter')
        self.assertEqual(tab.evaluate('current'), 1)

    def test_steps_keep_the_place(self):
        """Stepping brings the sentence into view from above, but does not take away what the reader scrolled down to."""
        for size in ((1280, 720), (375, 740)):
            with self.subTest(size):
                tab = self.open('merge-sort', viewport=dict(zip(('width', 'height'), size)), reduced_motion='reduce')
                tab.evaluate('setMode(false); go(20); scrollTo(0, 0)')
                tab.keyboard.press('ArrowRight')
                story, controls = tab.locator('#story').bounding_box(), tab.locator('.controls').bounding_box()
                self.assertTrue(0 <= story['y'] and story['y'] + story['height'] <= controls['y'])
                tab.evaluate('scrollTo(0, 1e6)')
                for key in ('ArrowRight', 'ArrowLeft'):
                    place = tab.evaluate('scrollY')
                    self.assertGreater(place, 200)
                    tab.keyboard.press(key)
                    self.assertGreater(tab.evaluate('scrollY'), place - 120)

    def test_frame_keeps_the_page_around_it(self):
        trace = page.trace_file(os.path.join(page.LESSONS, 'merge-sort', 'program.c'))
        for views in (['arrays'], ['code', 'arrays'], None):
            with self.subTest(views):
                inner = page.make_page('Sort', [{'label': 'Sort', **trace}], options={'views': views, 'isEmbedded': True})
                outer = '<div style="height: 500px"></div><iframe src="inner.html" width="700" height="420"></iframe><div style="height: 2000px"></div>'
                context = self.browser.new_context(viewport={'width': 1000, 'height': 800})
                self.addCleanup(context.close)
                tab = context.new_page()
                tab.route('**/*', lambda route: route.fulfill(content_type='text/html', body=inner if 'inner' in route.request.url else outer))
                tab.goto('http://localhost/outer.html')
                frame = tab.frame(url='**/inner.html')
                for _ in range(3):
                    frame.locator('#next').dispatch_event('click')
                frame.wait_for_function('current === 3')
                tab.wait_for_timeout(300)
                self.assertEqual(tab.evaluate('scrollY'), 0)

    def test_motion(self):
        for motion, isMoving in (('no-preference', True), ('reduce', False)):
            tab = self.open('binary-search', reduced_motion=motion)
            tab.evaluate('setMode(false); go(12)')
            self.assertEqual(tab.evaluate('document.getAnimations().length'), 0)
            tab.keyboard.press('ArrowLeft')
            tab.keyboard.press('ArrowRight')
            self.assertEqual(tab.evaluate('document.getAnimations().length > 0'), isMoving)
            tab.wait_for_function('!document.getAnimations().length')
        self.assertEqual(self.errors, [])

    def test_question_with_its_data(self):
        """A question is on the screen together with the code and the array that has the answer."""
        for size in ((1280, 720), (1440, 900), (375, 740), (1024, 768)):
            with self.subTest(size):
                tab = self.open('bubble-sort', viewport=dict(zip(('width', 'height'), size)))
                while not tab.locator('#question').is_visible():
                    tab.keyboard.press('ArrowRight')
                box = lambda selector: tab.locator(selector).first.bounding_box()
                bottom = box('.controls')['y']
                self.assertGreaterEqual(box('#question')['y'], 0)
                self.assertLessEqual(box('.cell .value')['y'] + box('.cell .value')['height'], bottom)
                line = box('#code .next')
                self.assertTrue(0 <= line['y'] <= bottom - line['height'])

    def test_touch(self):
        tab = self.open('binary-search', viewport={'width': 375, 'height': 740}, has_touch=True, is_mobile=True)
        tab.get_by_role('button', name='Explore').tap()
        for _ in range(6):
            tab.locator('#next').tap()
        self.assertEqual(tab.evaluate('current'), 6)
        tab.locator('#back').tap()
        self.assertEqual(tab.evaluate('current'), 5)
        box = tab.locator('#map').bounding_box()
        tab.touchscreen.tap(box['x'] + box['width'] - 2, box['y'] + 10)
        self.assertEqual(tab.evaluate('current'), 17)
        for name in ('#back', '#next', '#play', '#map', '#explore', '#learn'):
            self.assertGreaterEqual(tab.locator(name).bounding_box()['height'], 44, name)
        for width, height in ((375, 740), (320, 640), (740, 360)):
            tab.set_viewport_size({'width': width, 'height': height})
            cut = tab.locator('.controls button').evaluate_all('all => all.filter(e => e.checkVisibility() && e.scrollWidth > e.offsetWidth).map(e => e.id)')
            self.assertEqual(cut, [])
        code, data = (tab.locator(selector).bounding_box() for selector in ('.code', '.picture'))
        self.assertLessEqual(code['x'] + code['width'], data['x'])  # A phone on its side shows them next to each other
        self.assertEqual(self.errors, [])

    def test_start_page(self):
        tab = self.open('index')
        self.assertEqual(tab.locator('.lessonLink svg').count(), len(page.lesson_ids()) + len(os.listdir(page.EXAMPLES)))
        self.assertIn('line 9 runs next', tab.locator('#demoStep').inner_text())
        self.assertRegex(tab.locator('footer').inner_text(), r'Made with\s+by Sayak B\.')
        self.assertTrue(tab.locator('footer').get_by_role('img', name='love').is_visible())
        numbers = lambda: [int(value) for value in tab.locator('#demoCells .value').all_inner_texts()]
        self.assertEqual(sorted(numbers()), [1, 1, 2, 3, 5])  # In the middle of a swap
        tab.locator('#demoSlider').press('End')
        self.assertIn('Step 93', tab.locator('#demoStep').inner_text())
        self.assertEqual(numbers(), [1, 2, 3, 4, 5])
        box = tab.locator('#demoMap').bounding_box()
        tab.mouse.click(box['x'] + 1, box['y'] + 30)
        self.assertIn('main starts', tab.locator('#demoStep').inner_text())
        self.assertEqual(tab.locator('#demoCells .value').all_inner_texts(), ['?'] * 5)
        self.assertEqual(self.errors, [])
        tab = self.open('index', java_script_enabled=False)
        self.assertIn('Binary search', tab.locator('#lessons').inner_text())
        self.assertIn('line 9 runs next', tab.locator('#demoStep').inner_text())

    def test_way_through_the_lessons(self):
        names = page.lesson_ids()
        tab = self.open(names[0])
        tab.get_by_role('link', name='Next lesson').click()
        self.assertEqual(tab.locator('h1').inner_text(), page.load_lesson(names[1])['title'])
        tab.get_by_role('link', name='struixViz').click()
        self.assertTrue(tab.locator('#lessons').is_visible())
        self.assertEqual(self.open(names[-1]).locator('.following').count(), 0)
        page.write(self.folder / 'single.html', page.lesson_page(names[0]))
        tab = self.open('single')  # A file that is sent to someone has no links to other files
        self.assertEqual(tab.locator('a').count(), 0)
        self.assertTrue(tab.evaluate("document.fonts.load('16px Recursive').then(fonts => fonts.length > 0)"))
        self.assertEqual(self.errors, [])

    def test_phone_and_dark(self):
        for options in ({'viewport': {'width': 375, 'height': 740}}, {'color_scheme': 'dark'}, {'color_scheme': 'light'}):
            for name in [*self.pages(), 'index']:
                with self.subTest(name=name, **options):
                    tab = self.open(name, **options)
                    for _ in range(8):
                        tab.keyboard.press('ArrowRight')
                    wide = tab.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
                    self.assertLessEqual(wide, 0)
                    self.assertEqual(tab.evaluate(CONTRAST), [])
                    if tab.locator('#question').is_visible():
                        question, controls = (tab.locator(selector).bounding_box() for selector in ('#question', '.controls'))
                        self.assertLessEqual(question['y'] + question['height'], controls['y'])


if __name__ == '__main__':
    unittest.main()
