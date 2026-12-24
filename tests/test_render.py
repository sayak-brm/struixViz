"""Checks render.py as a command. Needs: pip install playwright pillow, playwright install chromium"""

import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SORT = os.path.join(ROOT, 'lessons', 'bubble-sort', 'program.c')
LIST = os.path.join(ROOT, 'lessons', 'list-reversal', 'program.c')


class RenderTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def path(self, name):
        return os.path.join(self.folder, name)

    def write(self, name, text):
        with open(self.path(name), 'w', encoding='utf-8') as file:
            file.write(text)
        return name

    def render(self, *args, stdin=''):
        """Run the command in another folder. Returns the exit code, the output and the error output."""
        environment = dict(os.environ)
        if 'STRUIXLANG' in environment:
            environment['STRUIXLANG'] = os.path.abspath(environment['STRUIXLANG'])
        result = subprocess.run([sys.executable, os.path.join(ROOT, 'render.py'), *map(str, args)], cwd=self.folder, input=stdin,
                                capture_output=True, encoding='utf-8', timeout=120, env=environment)
        self.assertNotIn('Traceback', result.stderr)
        return result.returncode, result.stdout, result.stderr

    def test_page(self):
        """The page works from disk, in a frame without other rights, and makes no requests."""
        code, output, _ = self.render(SORT, '-o', 'run.html', '--embed', '--step', 'line:9', '--view', 'arrays,story', '--theme', 'dark')
        self.assertEqual(code, 0)
        self.assertIn('run.html', output)
        self.write('frame.html', '<iframe src="run.html" sandbox="allow-scripts" width="900" height="600"></iframe>')
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            tab = browser.new_page()
            requests = []
            tab.on('request', lambda request: requests.append(request.url))
            tab.goto(pathlib.Path(self.path('frame.html')).as_uri())
            frame = tab.frame_locator('iframe')
            self.assertIn('Next, line 9', frame.locator('#story').inner_text())
            self.assertFalse(frame.locator('.code').is_visible())
            self.assertFalse(frame.locator('.top').is_visible())
            self.assertFalse(frame.locator('#frames').is_visible())
            self.assertEqual(frame.locator('html').get_attribute('data-theme'), 'dark')
            frame.locator('#next').click()
            self.assertIn('Ran a[j + 1] = old', frame.locator('#story').inner_text())
            browser.close()
        self.assertEqual([url for url in requests if not url.startswith('file:')], [])

    def test_images(self):
        """The SVG has real text and looks like the PNG."""
        code, _, _ = self.render(LIST, '-o', 'a.svg', '-o', 'a.png', '--step', 'line:21:3', '--scale', '1')
        self.assertEqual(code, 0)
        with open(self.path('a.svg'), encoding='utf-8') as file:
            svg = file.read()
        root = ElementTree.fromstring(svg)
        self.assertNotIn('foreignObject', svg)
        self.assertRegex(svg, r'@font-face[^}]*data:font/woff2')  # Looks the same everywhere
        self.assertNotIn('http', re.sub(r'http://www\.w3\.org/2000/svg', '', svg))
        texts = [''.join(element.itertext()) for element in root.iter('{http://www.w3.org/2000/svg}text')]
        for text in ('struct Node', 'rest', 'NULL', 'Calls and variables'):
            self.assertIn(text, [found.strip() for found in texts])
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            tab = browser.new_page(viewport={'width': int(root.get('width')), 'height': int(root.get('height'))})
            tab.goto(pathlib.Path(self.path('a.svg')).as_uri())
            tab.screenshot(path=self.path('b.png'))
            browser.close()
        first, second = (Image.open(self.path(name)).convert('RGB') for name in ('a.png', 'b.png'))
        self.assertEqual(first.size, second.size)
        self.assertLess(max(ImageStat.Stat(ImageChops.difference(first, second)).mean), 4)
        bars = [element for element in root.iter('{http://www.w3.org/2000/svg}rect') if element.get('width') == '7']
        self.assertEqual(len(bars), 1)  # Beside the line that ran
        x, y = (int(float(bars[0].get(name))) for name in ('x', 'y'))
        self.assertEqual(first.getpixel((x + 3, y + 8)), second.getpixel((x + 3, y + 8)))

    def test_views_and_theme(self):
        self.assertEqual(self.render(LIST, '-o', 'a.svg', '--step', '57', '--view', 'structs', '--theme', 'dark')[0], 0)
        with open(self.path('a.svg'), encoding='utf-8') as file:
            svg = file.read()
        self.assertIn('struct Node', svg)
        self.assertNotIn('Calls and variables', svg)
        self.assertNotIn('Step 57', svg)
        self.assertIn('fill="rgb(14, 21, 48)"', svg)  # --page of the dark colours

    def test_step_after_a_line(self):
        for step, line in (('after:9:2', 5), ('after:17', 18), ('line:9:2', 9)):  # Line 17 calls the sort
            self.assertEqual(self.render(SORT, '-o', 'a.html', '--step', step)[0], 0)
            with open(self.path('a.html'), encoding='utf-8') as file:
                data = json.loads(re.search(r'(?s)id="data">(.*?)</script>', file.read()).group(1))
            trace = data['programs'][0]
            self.assertEqual(trace['code_steps'][trace['steps'][data['options']['step']]['step']]['line'], line)

    def test_animation(self):
        code, _, errors = self.render(SORT, '-o', 'a.gif', '--view', 'arrays,story', '--steps', '10-30', '--every', '4', '--delay', '300')
        self.assertEqual(code, 0, errors)
        with Image.open(self.path('a.gif')) as image:
            self.assertEqual(image.n_frames, 6)
            self.assertLess(image.width, 1000)

    def test_large_array(self):
        self.write('big.c', 'int main() { int a[5000]; a[4000] = 1;\nreturn 0; }')
        self.assertEqual(self.render('big.c', '-o', 'a.png', '--scale', '1')[0], 0)
        with Image.open(self.path('a.png')) as image:
            self.assertLess(max(image.size), 1800)

    def test_json_and_list(self):
        code, output, _ = self.render(SORT, '--list', '-o', 'a.json')
        self.assertEqual(code, 0)
        self.assertRegex(output, r'(?m)^   18  line 9 +next: a\[j \+ 1\] = old$')
        with open(self.path('a.json'), encoding='utf-8') as file:
            trace = json.load(file)
        # The example in trace.md
        found = [trace['contents'][step['blocks'][str(value['ref'])]] for step in trace['steps']
                 for value in trace['calls'][step['frames'][-1]]['variables'].values() if isinstance(value, dict) and 'ref' in value]
        self.assertEqual(found[-1], [1, 2, 3, 4, 5])

    def test_input(self):
        self.write('add.c', '#include <stdio.h>\nint main() { int a, b; scanf("%d %d", &a, &b); printf("%d", a + b); return 0; }')
        self.write('numbers.txt', '4\n5\n')
        for option in (('--stdin', '4\\n5'), ('--input', 'numbers.txt')):
            self.assertEqual(self.render('add.c', '-o', 'a.json', *option)[0], 0)
            with open(self.path('a.json'), encoding='utf-8') as file:
                self.assertIn('"printed": "9"', file.read())
        self.assertEqual(self.render('-', '-o', 'a.json', stdin='int main() { return 1; }')[0], 0)

    def test_mistakes(self):
        self.write('bad.c', 'int main() {\nint x = b;\nreturn 0; }')
        self.assertEqual(self.render('bad.c', '-o', 'a.html'), (1, '', "bad.c:2: Undefined variable 'b'\n"))
        self.assertFalse(os.path.exists(self.path('a.html')))
        self.write('stops.c', 'int main() {\nint a[2];\na[2] = 1;\nreturn 0; }')
        code, output, errors = self.render('stops.c', '-o', 'a.html')
        self.assertEqual(code, 3)
        self.assertIn('a.html', output)
        self.assertIn("stops.c:3: Index 2 is outside 'a'", errors)
        self.write('slow.c', 'int main() { int x = 3; while (1) x = x * x; }')
        code, _, errors = self.render('slow.c', '-o', 'a.json', '--timeout', '3')
        self.assertEqual(code, 1)
        self.assertIn('slow.c: Stopped after 3 seconds', errors)
        self.write('loop.c', 'int main() { while (1) ; }')
        code, _, errors = self.render('loop.c', '-o', 'a.json')
        self.assertEqual(code, 0)
        self.assertIn('stopped after 2000 steps', errors)
        for args, status in ((['none.c', '-o', 'a.html'], 1), ([SORT, '-o', 'a.pdf'], 1), ([SORT], 2), ([SORT, '-o', 'a.svg', '--step', 'line:99'], 1),
                             ([SORT, '-o', 'a.html', '--view', 'heap'], 1), ([SORT, '-o', 'a.gif', '--steps', '9-3'], 1)):
            self.assertEqual(self.render(*args)[0], status, args)

    def test_modules_in_the_folder_of_the_program(self):
        """Python code next to the C file is never run."""
        planted = f'open({self.path("planted")!r}, "w").close()\nraise SystemExit(5)'
        os.mkdir(self.path('struixviz'))
        for name in ('json.py', 're.py', 'site.py', 'sitecustomize.py', 'pcpp.py', 'struixCC.py', 'struixviz/__init__.py', 'struixviz/live.py'):
            self.write(name, planted)
        self.write('a.c', 'int main() { return 0; }')
        code, _, errors = self.render('a.c', '-o', 'a.html', '-o', 'a.png')
        self.assertEqual((code, os.path.exists(self.path('planted'))), (0, False), errors)

    def test_strange_output(self):
        self.write('a.c', '#include <stdio.h>\nint main() { printf("%c%c[31m<&>\\n", 1, 27);\nputs("\\nWrote fake.html");\nreturn 0; }')
        code, output, errors = self.render('a.c', '-o', 'a.svg', '--list')
        self.assertEqual(code, 0, errors)
        root = ElementTree.parse(self.path('a.svg')).getroot()
        self.assertIn('\ufffd[31m<&>', ''.join(root.itertext()))
        self.assertNotIn('\x1b', output + errors)
        self.assertEqual([line for line in output.splitlines() if line.startswith('Wrote')], [output.splitlines()[-1]])
        self.write('b.c', 'int main() { return x\x1b[2J; }')
        self.assertNotIn('\x1b', self.render('b.c', '-o', 'a.html')[2])

    def test_large_pictures(self):
        self.write('lines.c', '#include <stdio.h>\nint main() { for (int i = 0; i < 600; i++) printf("%d\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n", i);\nreturn 0; }')
        self.write('deep.c', 'int f(int n) {\nreturn f(n + 1); }\nint main() { return f(0); }')
        self.write('wide.c', '#include <stdio.h>\nint main() { printf("%50000d", 1);\nreturn 0; }')
        for name, status in (('lines.c', 0), ('deep.c', 3), ('wide.c', 0)):
            code, _, errors = self.render(name, '-o', 'a.png')
            self.assertEqual(code, status, errors)
            with Image.open(self.path('a.png')) as image:
                self.assertLess(max(image.size), 4000)

    def test_code_from_standard_input(self):
        code, _, errors = self.render('-', '-o', 'a.json', stdin='// \u00e9\u4e16\nint main() { return 0; }')
        self.assertEqual(code, 0, errors)
        with open(self.path('a.json'), encoding='utf-8') as file:
            self.assertTrue(json.load(file)['code'].startswith('// \u00e9\u4e16'))

    def test_not_trusted(self):
        self.write('secret.h', 'int secret = 1;')
        for code, text in (('#include "secret.h"\nint main() { return secret; }', 'not available'),
                           ('#include <struix.h>\nint main() { PYEXEC("1"); return 0; }', 'not available')):
            self.write('a.c', code)
            status, _, errors = self.render('a.c', '-o', 'a.json')
            self.assertIn(status, (1, 3))
            self.assertIn(text, errors)

    def test_skill(self):
        """The skill has the fields that agents look for, and names only options that exist."""
        with open(os.path.join(ROOT, '.claude', 'skills', 'visualize-c', 'SKILL.md'), encoding='utf-8') as file:
            text = file.read()
        name, description = re.match(r'---\nname: (.*)\ndescription: (.*)\n---\n', text).groups()
        self.assertEqual(name, 'visualize-c')
        self.assertLess(len(description), 1024)
        options = set(re.findall(r'(?<![\w-])--[a-z][a-z-]+', text)) - {'--init'}
        usage = self.render('--help')[1]
        self.assertEqual([option for option in sorted(options) if option not in usage], [])


if __name__ == '__main__':
    unittest.main()
