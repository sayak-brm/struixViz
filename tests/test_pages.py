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
  const back = e => { for (; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (parse(c)[3] !== 0) return c; } return 'rgb(255,255,255)'; };
  const low = [];
  for (const e of document.querySelectorAll('body *')) {
    if (!e.checkVisibility() || e.closest('.outside, :disabled') || ![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const [a, b] = [light(getComputedStyle(e).color), light(back(e))];
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (ratio < 4.5) low.push(`${e.tagName}.${e.className} ${ratio.toFixed(1)}`);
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
            'factorial': (0, 9, None, ['24'])}
        for name, (_, middle, array, output) in expected.items():
            with self.subTest(name):
                tab = self.open(name)
                self.assertTrue(tab.locator('#lesson').is_visible())
                self.assertIn('main starts', tab.locator('#story').inner_text())
                tab.evaluate(f'go({middle})')
                self.assertEqual(tab.locator('#code .next').count(), 1)
                if array:
                    self.assertGreater(tab.locator('.cell').count(), 4)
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
