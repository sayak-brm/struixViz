"""Checks the pages in a browser. Needs: pip install playwright, playwright install chromium"""

import os
import pathlib
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from struixviz import page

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
        page.build_site(cls.folder)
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
            'depth-first-search': (0, 60, 'visited', ['0', '1', '3', '2', '4', '5'])}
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
                self.assertEqual(tab.locator('#output pre').inner_text().split(), output)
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
        page.write(source, 'int SWAP(int a[]) { return a[0]; }\nint main() { int a[2]; return SWAP(a); }')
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

    def test_phone_and_dark(self):
        for options in ({'viewport': {'width': 375, 'height': 740}}, {'color_scheme': 'dark'}, {'color_scheme': 'light'}):
            for name in self.pages():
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
