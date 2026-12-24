"""
Checks the website with its editor in a browser. Downloads Pyodide once.

Needs: pip install playwright, playwright install chromium
"""

import os
import re
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from playwright.sync_api import sync_playwright

from struixviz import page, site
from test_pages import CONTRAST

RUN_TIME = 60_000  # Milliseconds for a slow computer


class SiteTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = os.path.join(folder.name, 'struixViz')  # GitHub Pages also uses a folder below the address
        site.build(cls.folder, with_editor=True)
        server = site.make_server(folder.name)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.address = f'http://127.0.0.1:{server.server_port}/struixViz/'
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def open(self, name, **options):
        context = self.browser.new_context(**options)
        self.addCleanup(context.close)
        context.set_default_timeout(RUN_TIME)
        tab = context.new_page()
        self.errors, self.requests = [], []
        tab.on('pageerror', lambda error: self.errors.append(str(error)))
        context.on('request', lambda request: self.requests.append(request.url))
        tab.goto(self.address + name)
        return tab

    def run_code(self, tab, code, stdin='', wait=True):
        if not tab.locator('#editor').is_visible():
            tab.locator('#edit').click()
        tab.locator('#source').fill(code)
        tab.locator('#stdin').fill(stdin)
        tab.locator('#run').click()
        if wait:
            tab.wait_for_function('!isRunning')

    def test_run_and_step(self):
        tab = self.open('editor.html')
        self.assertTrue(tab.locator('#editor').is_visible())
        self.assertIn('largest', tab.locator('#source').input_value())
        self.run_code(tab, '#include <stdio.h>\nint main() {\nint a, b;\nscanf("%d %d", &a, &b);\nprintf("%d", a * b);\nreturn 0;\n}', '6\n7')
        self.assertFalse(tab.locator('#editor').is_visible())
        self.assertIn('main starts', tab.locator('#story').inner_text())
        for _ in range(9):
            tab.keyboard.press('ArrowRight')
        self.assertIn('42', tab.locator('#output').inner_text())
        self.assertFalse(tab.locator('#runNote').is_visible())
        tab.locator('#edit').click()
        self.assertIn('scanf', tab.locator('#source').input_value())
        self.assertEqual(self.errors, [])
        self.assertEqual([url for url in self.requests if not url.startswith(self.address)], [])
        self.assertTrue(tab.evaluate("[...document.fonts].some(font => font.family.replaceAll('\"', '') === 'Recursive' && font.status === 'loaded')"))
        self.assertTrue(any(url.endswith(page.font_name()) for url in self.requests))

    def test_mistakes(self):
        tab = self.open('editor.html')
        self.run_code(tab, 'int main() {\nint x = b;\nreturn c;\n}')
        self.assertIn('2 mistakes', tab.locator('#result').inner_text())
        self.assertEqual(tab.locator('#gutter .bad').all_inner_texts(), ['2', '3'])
        tab.get_by_role('button', name='Line 3').click()
        self.assertEqual(tab.evaluate('String(getSelection())') or tab.evaluate(
            "byId('source').value.slice(byId('source').selectionStart, byId('source').selectionEnd)"), 'return c;')
        self.run_code(tab, 'int main() {\nint a[2];\na[2] = 1;\nreturn 0;\n}')
        self.assertIn('error at step 4', tab.locator('#runNote').inner_text())
        tab.get_by_role('button', name='Show this step').click()
        self.assertIn("Stopped at line 3. Index 2 is outside 'a'", tab.locator('#story').inner_text())
        self.assertEqual(self.errors, [])

    def test_endless_programs(self):
        tab = self.open('editor.html')
        self.run_code(tab, 'int main() { while (1) ; }')
        self.assertIn('stopped after 2000 steps', tab.locator('#runNote').inner_text())
        self.run_code(tab, 'int f(int n) { return f(n + 1); }\nint main() { return f(0); }')
        tab.get_by_role('button', name='Show this step').click()
        self.assertIn('Too many nested calls', tab.locator('#story').inner_text())
        huge = 'int main() { int x = 3; while (1) x = x * x; }'
        self.run_code(tab, huge, wait=False)
        tab.get_by_text('Running…').wait_for()
        tab.locator('#stopRun').click()
        self.assertIn('Stopped.', tab.locator('#result').inner_text())
        tab.evaluate('RUN_LIMIT.seconds = 1')
        self.run_code(tab, huge)
        self.assertIn('Stopped after 1 seconds', tab.locator('#result').inner_text())
        tab.evaluate('RUN_LIMIT.seconds = 10')
        self.run_code(tab, 'int main() { return 5; }')  # Works again in a new worker
        self.assertFalse(tab.locator('#editor').is_visible())
        self.assertEqual(self.errors, [])

    def test_lesson(self):
        """The lesson and its questions stay, also for a changed program."""
        tab = self.open('linear-search.html')
        self.assertFalse(any('runtime' in url for url in self.requests))  # Nothing large is loaded before it is needed
        tab.locator('#edit').click()
        code = tab.locator('#source').input_value()
        self.assertEqual(code, page.read(page.LESSONS, 'linear-search', 'program.c'))
        self.run_code(tab, code.replace('6, 7)', '6, 2)'))
        self.assertTrue(tab.locator('#lesson').is_visible())
        self.assertEqual(tab.locator('#programs button').all_inner_texts(), ['Original', 'Changed', 'Yours'])
        self.assertGreater(tab.evaluate('questions.size'), 2)
        for _ in range(20):
            tab.keyboard.press('ArrowRight')
        self.assertTrue(tab.locator('#question').is_visible())
        tab.get_by_role('button', name='Original').click()
        self.assertEqual(tab.evaluate('trace.label'), 'Original')
        self.assertEqual(self.errors, [])

    def test_editor_keys_and_draft(self):
        tab = self.open('editor.html')
        tab.locator('#source').fill('')
        tab.keyboard.type('int main() {\nreturn 7;')
        self.assertEqual(tab.locator('#source').input_value(), 'int main() {\n    return 7;')
        tab.keyboard.press('Tab')
        self.assertTrue(tab.locator('#source').input_value().endswith(';    '))
        tab.keyboard.press('Escape')
        tab.keyboard.press('Tab')
        self.assertEqual(tab.evaluate('document.activeElement.id'), 'stdin')
        tab.reload()
        self.assertIn('return 7;', tab.locator('#source').input_value())
        tab.get_by_role('button', name='Undo all changes').click()
        self.assertIn('largest', tab.locator('#source').input_value())
        tab.keyboard.press('Control+Enter')
        tab.wait_for_function("!isRunning && trace.label === 'Yours'")
        self.assertEqual(self.errors, [])

    def test_first_visit_then_without_connection(self):
        """One visit is enough, without loading the page again."""
        tab = self.open('editor.html')
        tab.locator('#offlineNote').wait_for()
        tab.context.set_offline(True)
        self.run_code(tab, 'int main() { return 1; }')
        for name in ('', 'swap.html', 'editor.html'):
            tab.goto(self.address + name)
            self.assertIn('struixViz', tab.title())
        self.run_code(tab, 'int main() { return 2; }')
        self.assertEqual(tab.evaluate('trace.steps.at(-1).value'), 2)

    def test_update_drops_old_files(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            site.build(folder, with_editor=True)
            server = site.make_server(folder)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            tab = self.open('editor.html')
            tab.goto(f'http://127.0.0.1:{server.server_port}/editor.html')
            tab.locator('#offlineNote').wait_for()
            old = set(tab.evaluate('caches.keys()'))
            tab.evaluate("caches.open('of-another-project')")
            with mock.patch.object(site, 'NOTICES', 'changed'):
                site.build(folder, with_editor=True)
            tab.reload()
            tab.wait_for_function("""async old => { const names = (await caches.keys()).filter(name => name !== 'of-another-project');
                return names.length === 2 && !names.some(name => old.includes(name)); }""", arg=list(old))
            self.assertIn('of-another-project', tab.evaluate('caches.keys()'))

    def test_worker_has_no_network(self):
        """What is left of the browser in the worker, if a program could run code of its own."""
        tab = self.open('editor.html')
        source = page.read(page.VIEWER, 'worker.mjs')
        source += """
ready.then(() => {
  const python = globalThis.testPython;
  const tries = ['import js', 'import pyodide_js', 'from pyodide.http import open_url; open_url("/")'].map(code => {
    try { python.runPython(code); return code; } catch { return null; }
  });
  postMessage({type: 'probe', left: [...tries, ...['fetch', 'caches', 'indexedDB', 'XMLHttpRequest', 'WebSocket'].filter(name => globalThis[name])].filter(Boolean)});
});"""
        source = source.replace('  lock(python);', '  lock(python);\n  globalThis.testPython = python;')
        folder, = [name for name in os.listdir(self.folder) if name.startswith('runtime')]
        page.write(os.path.join(self.folder, folder, 'probe.mjs'), source)
        left = tab.evaluate("""() => new Promise(resolve => {
            const worker = new Worker(`${DATA.live.runtime}probe.mjs`, {type: 'module'});
            worker.onmessage = ({data}) => data.type === 'probe' && resolve(data.left);
        })""")
        self.assertEqual(left, [])

    def test_layout(self):
        for options in ({'viewport': {'width': 375, 'height': 740}}, {'color_scheme': 'dark'}, {'color_scheme': 'light'}):
            for name in ('editor.html', 'index.html'):
                with self.subTest(name=name, **options):
                    tab = self.open(name, **options)
                    if name == 'editor.html':
                        self.run_code(tab, 'int main() { return b; }')
                    self.assertLessEqual(tab.evaluate('document.documentElement.scrollWidth - innerWidth'), 0)
                    self.assertEqual(tab.evaluate(CONTRAST), [])

    def test_same_files_each_time(self):
        """The runtime folder keeps its name, so browsers do not load it again after each change of the pages."""
        self.assertEqual(site.bundle(), site.bundle())
        folder, = [name for name in os.listdir(self.folder) if name.startswith('runtime')]
        self.assertRegex(folder, re.compile('^runtime-[0-9a-f]{12}$'))
        with open(os.path.join(self.folder, 'sw.js'), encoding='utf-8') as file:
            text = file.read()
        self.assertIn(folder, text)
        self.assertIn(page.font_name(), text)
        self.assertTrue(os.path.isfile(os.path.join(self.folder, page.font_name())))


if __name__ == '__main__':
    unittest.main()
