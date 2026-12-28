"""
Builds the website: a start page, all lessons and examples, and an editor that runs C programs in the browser.

The site only has static files. Python runs in the browser with Pyodide, in a web worker.
"""

import functools
import hashlib
import html
import http.server
import io
import json
import os
import re
import shutil
import sys
import tarfile
import urllib.request
import zipfile

from . import engine, page

CACHE = os.path.join(engine.REPOSITORY, '.cache')
STRUIXLANG = os.environ.get('STRUIXLANG') or os.path.join(engine.REPOSITORY, 'struixLang')

# Third-party files. The hashes make sure that they are the ones that were reviewed.
PYODIDE = ('https://registry.npmjs.org/pyodide/-/pyodide-314.0.8.tgz', '9a52704e0ae5b07aaacb8e4fed9f1658e8024694a078695ea45ac79dee4cefcb')
PYODIDE_FILES = ('pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json')
WHEELS = (
    ('https://files.pythonhosted.org/packages/01/ca/ada7f39c5a0977893e0ef809b1617b259b2d76f6382a7abad00dd6d77904/'
     'pcpp-1.30-py2.py3-none-any.whl', '05fe08292b6da57f385001c891a87f40d6aa7f46787b03e8ba326d20a3297c6e'),
    ('https://files.pythonhosted.org/packages/0c/c3/44f3fbbfa403ea2a7c779186dc20772604442dde72947e7d01069cbe98e3/'
     'pycparser-3.0-py3-none-any.whl', 'b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992'))
NOTICES = """The editor of struixViz uses these programs:

struixViz and struixLang   Apache License 2.0   https://github.com/sayak-brm/struixViz
Pyodide 314.0.8            MPL 2.0              https://github.com/pyodide/pyodide
CPython (part of Pyodide)  PSF License          https://github.com/python/cpython
pcpp 1.30                  BSD                  https://github.com/ned14/pcpp
pycparser 3.0              BSD 3-Clause         https://github.com/eliben/pycparser
Recursive (the typeface)   SIL OFL 1.1          https://github.com/arrowtype/recursive

The source code is at the addresses above. The licences of pcpp, pycparser, struixViz and struixLang are in app.zip.
"""


def download(url, sha256):
    """Return the content of a file, from the cache if it is there. Fails if the hash is wrong."""
    path = os.path.join(CACHE, sha256)
    if os.path.isfile(path):
        with open(path, 'rb') as file:
            data = file.read()
    else:
        with urllib.request.urlopen(url, timeout=120) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise OSError(f'{url} does not have the expected content')
    os.makedirs(CACHE, exist_ok=True)
    with open(path, 'wb') as file:
        file.write(data)
    return data


def bundle():
    """Return a zip file with the Python code that runs in the browser."""
    files = {}
    for wheel in WHEELS:
        with zipfile.ZipFile(io.BytesIO(download(*wheel))) as archive:
            files.update((f'packages/{name}', archive.read(name)) for name in archive.namelist())
    source = os.path.join(STRUIXLANG, 'src')
    folders = [(os.path.join(engine.REPOSITORY, 'struixviz'), 'struixviz'), (source, 'struixLang/src')]
    folders += [(os.path.join(source, name), f'struixLang/src/{name}') for name in ('struixLang', 'lib', 'include')]
    folders += [(engine.REPOSITORY, ''), (STRUIXLANG, 'struixLang')]
    for folder, target in folders:
        for name in sorted(os.listdir(folder)):
            is_wanted = name.startswith('LICENSE') if target in ('', 'struixLang') else name.endswith(('.py', '.sxlib', '.h'))
            if is_wanted:
                with open(os.path.join(folder, name), 'rb') as file:
                    files[f'{target}/{name}'.lstrip('/')] = file.read().replace(b'\r\n', b'\n')
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, content in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), content, zipfile.ZIP_DEFLATED)
    return data.getvalue()


def write_runtime(folder):
    """Write the files that run programs. Returns their folder, whose name changes with the content."""
    with tarfile.open(fileobj=io.BytesIO(download(*PYODIDE))) as archive:
        files = {name: archive.extractfile(f'package/{name}').read() for name in PYODIDE_FILES}
    files['app.zip'] = bundle()
    files['worker.mjs'] = page.read(page.VIEWER, 'worker.mjs').encode()
    files['NOTICES.txt'] = NOTICES.encode()
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode() + hashlib.sha256(files[name]).digest())
    runtime = f'runtime-{digest.hexdigest()[:12]}'
    os.makedirs(os.path.join(folder, runtime), exist_ok=True)
    for name, data in files.items():
        with open(os.path.join(folder, runtime, name), 'wb') as file:
            file.write(data)
    return runtime


DEMO = 'bubble-sort'  # The lesson whose run is on the start page
DEMO_STEP = 42        # The step that it shows at first
DEMO_LINES = (3, 21)  # The part of its program with all lines that run


def draw_run(lines, rows, step=None):
    """
    Draw a run: a mark for each step, from left to right, at the height of its line.

    Parameters:
        lines (list): The line of each step, or None.
        rows (list): The lines that have a height, from top to bottom.
        step (int or None): A step to show. The marks after it are pale. None shows a finished run.
    """
    marks = ''.join(f'M{index + .06:g} {rows.index(line) + .1:g}h.88v.8h-.88z' for index, line in enumerate(lines) if line in rows)
    size = f'viewBox="0 0 {len(lines)} {len(rows)}" preserveAspectRatio="none" aria-hidden="true"'
    if step is None:
        return f'<svg {size}><path d="{marks}"/></svg>'
    return (f'<svg {size}><path fill="var(--later)" d="{marks}"/><svg width="{step}" height="{len(rows)}"><path d="{marks}"/></svg>'
            f'<svg x="{step}" width="1" height="{len(rows)}" viewBox="{step} 0 1 {len(rows)}"><path fill="var(--on-now)" d="{marks}"/></svg></svg>')


def draw_link(address, title, text, trace):
    """Return a list item with a link to a page and a drawing of its run."""
    lines = page.lines_of(trace)
    run = draw_run(lines, sorted({line for line in lines if line}))
    return (f'<li><a class="lessonLink" href="{address}"><div><strong>{html.escape(title)}</strong><span>{html.escape(text)}</span></div>'
            f'<div><div class="runLine">{run}</div>'
            f'<span class="steps">{len(lines)} steps</span></div></a></li>')


def make_demo(trace):
    """Return the parts of the start page that show a run, for page.fill."""
    first, last = DEMO_LINES
    code = trace['code'].split('\n')[first - 1:last]
    lines = [line and line - first for line in page.lines_of(trace)]
    steps, cells = [], [['?', '']] * 5  # Before the array has values
    for index, step in enumerate(trace['steps']):
        for number, content in step['blocks'].items():
            values = trace['contents'][content]
            if len(values) == len(cells):
                states = {cell: state for state, kind in (('read', 'reads'), ('set', 'writes')) for block, cell in step.get(kind, ()) if block == number}
                cells = [['?' if value is None else value, states.get(cell, '')] for cell, value in enumerate(values)]
        line = trace['code_steps'][step['step']]['line'] if step['event'] == 'line' else None
        function = trace['calls'][step['frames'][-1]]['function']
        text = f'line {line} runs next.' if line else f"{function} {'starts' if step['event'] == 'call' else 'is done'}."
        steps.append([lines[index], f'Step {index + 1}: {text}', cells])
    line, text, cells = steps[DEMO_STEP]
    return {
        'demoCode': ''.join(f'<li{" class=next" if number == line else ""}><span>{number + first}</span>'
                            + re.sub(r'\b(for|if|int|return|void)\b', r'<b>\1</b>', html.escape(row, quote=False)) + '</li>'
                            for number, row in enumerate(code)),
        'demoRun': draw_run(lines, list(range(len(code))), DEMO_STEP),
        'demoCells': ''.join(f'<div class="cell {dict(set="write", read="read").get(state, "")}"><div class="access">{state}</div>'
                             f'<div class="value">{value}</div><div class="index">{number}</div></div>' for number, (value, state) in enumerate(cells)),
        'demoStory': text, 'demoAt': str(DEMO_STEP),
        'demoSteps': str(len(steps)), 'demoLast': str(len(steps) - 1),
        'demoData': json.dumps({'lines': len(code), 'steps': steps}, separators=(',', ':')).replace('<', '\\u003c')}


def build(folder, with_editor=False):
    """
    Write the site.

    Parameters:
        folder (str): Where to write it. Other files in the folder are kept.
        with_editor (bool): Whether programs can be edited and run. This downloads Pyodide once.
    """
    os.makedirs(folder, exist_ok=True)
    runtime = write_runtime(folder) if with_editor else None
    live = {'runtime': f'{runtime}/'} if runtime else None
    pages = {}
    names = page.lesson_ids()
    lessons = {name: page.load_lesson(name) for name in names}
    traces = {}
    for name, following in zip(names, [*names[1:], None]):
        link = {'title': lessons[following]['title'], 'address': f'{following}.html'} if following else None
        pages[f'{name}.html'] = page.lesson_page(name, live, {'following': link})
        traces[name] = page.trace_file(os.path.join(page.LESSONS, name, 'program.c'))
    files = {f'example-{file.replace(".", "-")}.html': file for file in sorted(os.listdir(page.EXAMPLES))}
    for name, file in files.items():
        path = os.path.join(page.EXAMPLES, file)
        pages[name] = page.program_page(path, live=live, site={})
        traces[file] = page.trace_file(path)
    topics = {}
    for name, lesson in lessons.items():
        topics.setdefault(lesson['topic'], []).append(draw_link(f'{name}.html', lesson['title'], lesson['goal'], traces[name]))
    examples = [draw_link(name, file, '', traces[file]) for name, file in files.items()]
    start = f'<a href="{names[0]}.html">Start with {html.escape(lessons[names[0]]["title"][0].lower() + lessons[names[0]]["title"][1:])}</a>'
    if live:
        pages['editor.html'] = page.program_page(os.path.join(page.VIEWER, 'sample.c'), live={**live, 'isOpen': True}, title='Your program', site={})
        start += '<a href="editor.html">Run your own C program</a><span class="note">It runs in your browser and is not sent anywhere.</span>'
    pages['index.html'] = page.fill(page.read(page.VIEWER, 'index.html'), {
        'head': page.make_head(bool(live)), 'style': page.make_style(bool(live), page.read(page.VIEWER, 'index.css')),
        'brand': page.make_brand(), 'start': start, 'editorLink': '<a href="editor.html">Editor</a>' if live else '',
        **make_demo(traces[DEMO]),
        'lessons': '\n'.join(f'<div class="topic"><h3>{html.escape(topic)}</h3><ul>{"".join(links)}</ul></div>' for topic, links in topics.items()),
        'examples': f'<div class="topic"><h3>C programs</h3><ul>{"".join(examples)}</ul></div>',
        'notices': f'<p><a href="{runtime}/NOTICES.txt">Licences of the programs used</a></p>' if live else '',
        'script': page.read(page.VIEWER, 'index.js') + (page.read(page.VIEWER, 'offline.js') if live else '')})
    if live:  # The pages share one font file
        shutil.copyfile(page.FONT, os.path.join(folder, page.font_name()))
        shutil.copyfile(os.path.join(os.path.dirname(page.FONT), 'LICENSE.txt'), os.path.join(folder, 'recursive-license.txt'))
    for name, text in pages.items():
        page.write(os.path.join(folder, name), text)
    if live:
        version = hashlib.sha256(''.join(pages[name] for name in sorted(pages)).encode()).hexdigest()[:12]
        page.write(os.path.join(folder, 'sw.js'), page.fill(page.read(page.VIEWER, 'sw.js'), {
            'version': version, 'runtime': runtime, 'pages': json.dumps(sorted([*pages, page.font_name()])),
            'files': json.dumps(sorted(os.listdir(os.path.join(folder, runtime))))}))


class Handler(http.server.SimpleHTTPRequestHandler):
    """Serves the site with types that do not depend on the settings of the computer."""

    extensions_map = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript',
                      '.wasm': 'application/wasm', '.json': 'application/json', '.txt': 'text/plain; charset=utf-8',
                      '': 'application/octet-stream'}

    def log_message(self, *args):
        pass


class Server(http.server.ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # The browser no longer needs the file
            super().handle_error(request, client_address)


def make_server(folder, port=0):
    """Return a server for the site that only this computer can reach."""
    return Server(('127.0.0.1', port), functools.partial(Handler, directory=folder))
