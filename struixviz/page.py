"""Builds self-contained HTML pages from traces."""

import base64
import hashlib
import html
import json
import os

from . import engine
from .tracer import MAX_STEPS, CounterC, language_of, trace_program

VIEWER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'viewer')
LESSONS = os.path.join(engine.REPOSITORY, 'lessons')
EXAMPLES = os.path.join(engine.REPOSITORY, 'examples')
FONT = os.path.join(VIEWER, 'font', 'recursive.woff2')

# The sign of struixViz: three steps of a run, and the place where it is now
SIGN = ('<svg class="sign" viewBox="0 0 26 22" width="26" height="22" aria-hidden="true"><path class="signNow" d="M11 0h5v22h-5z"/>'
        '<path d="M0 2h9v5H0zM9 9h9v5H9zM18 16h8v5h-8z"/></svg>')
ICON = ("%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cpath fill='%2314205a' d='M0 0h32v32H0z'/%3E"
        "%3Cpath fill='%23ffbe1a' d='M13 3h7v26h-7z'/%3E%3Cpath fill='%23fff' d='M3 6h9v5H3zM21 21h8v5h-8z'/%3E"
        "%3Cpath fill='%2314205a' d='M13 13.5h7v5h-7z'/%3E%3C/svg%3E")


def read(*path):
    """Return the text of a file."""
    with open(os.path.join(*path), encoding='utf-8-sig') as file:
        return file.read()


def write(path, text):
    """Write a text file."""
    with open(path, 'w', encoding='utf-8', newline='\n') as file:
        file.write(text)


def fill(template, values):
    """Replace the {{name}} parts of a template, without looking inside the values."""
    parts = template.split('{{')
    result = [parts[0]]
    for part in parts[1:]:
        name, _, rest = part.partition('}}')
        result += [values[name], rest]
    return ''.join(result)


def font_name():
    """Return the name of the font file on a website. It changes with the content."""
    with open(FONT, 'rb') as file:
        return f'recursive-{hashlib.sha256(file.read()).hexdigest()[:12]}.woff2'


def make_style(is_linked=False, extra=''):
    """
    Return the styles of a page, with its font.

    Parameters:
        is_linked (bool): Whether the font is a file next to the page. If not, it is part of the page,
            so that the page is a single file.
        extra (str): More styles.
    """
    if is_linked:
        address = font_name()
    else:
        with open(FONT, 'rb') as file:
            address = f'data:font/woff2;base64,{base64.b64encode(file.read()).decode()}'
    return ("@font-face { font-family: Recursive; font-weight: 400 800; font-display: swap; "
            f"src: url({address}) format('woff2'); }}\n{read(VIEWER, 'viewer.css')}{extra}")


def make_head(is_linked=False):
    """Return the icon of a page and, on a website, a hint to load the font early."""
    preload = f'<link rel="preload" href="{font_name()}" as="font" type="font/woff2" crossorigin>\n' if is_linked else ''
    return f'{preload}<link rel="icon" href="data:image/svg+xml,{ICON}">'


def make_brand(address=None):
    """Return the name of the project with its sign, as a link if there is an address."""
    content = f'{SIGN}<span>struixViz</span>'
    return f'<a class="brand" href="{address}">{content}</a>' if address else f'<span class="brand">{content}</span>'


def lines_of(trace):
    """Return the line of each step, or None, in the same way as the page does."""
    lines = []
    for step in trace['steps']:
        call = trace['calls'][step['frames'][-1]] if step['frames'] else None
        lines.append(trace['code_steps'][step['step']]['line'] if 'step' in step else call['line'] if call else None)
    return lines


def make_page(title, programs, lesson=None, learn=False, live=None, options=None, site=None):
    """
    Build a page.

    Parameters:
        title (str): The title of the page.
        programs (list): Traces with a 'label'. The page switches between them.
        lesson (dict or None): The content of a lesson.
        learn (bool): Whether the page starts in education mode.
        live (dict or None): For a page with an editor, the folder with the 'runtime', and whether
            the editor 'isOpen' at first. This only works on a web server.
        options (dict or None): How to show the page: 'views' (a list, None for all), 'theme' ('light' or
            'dark'), 'step' (from 0), 'isEmbedded' (without the title) and 'isImage' (without controls).
        site (dict or None): For a page of the website, the 'following' lesson with 'title' and 'address', or None.
    """
    data = json.dumps({'title': title, 'programs': programs, 'lesson': lesson, 'learn': learn, 'live': live, 'options': options,
                       'following': (site or {}).get('following')},
                      ensure_ascii=False, separators=(',', ':'))
    return fill(read(VIEWER, 'viewer.html'), {
        'title': html.escape(title),
        'head': make_head(bool(live)),
        'style': make_style(bool(live)),
        'script': read(VIEWER, 'viewer.js') + (read(VIEWER, 'editor.js') + read(VIEWER, 'offline.js') if live else ''),
        'brand': make_brand('index.html' if site is not None else None),
        'editor': read(VIEWER, 'editor.html') if live else '',
        'data': data.replace('<', '\\u003c')  # So that program text cannot end the script element
    })


def trace_file(path, stdin='', max_steps=MAX_STEPS):
    """Run a program file. Returns its trace."""
    name = os.path.basename(path)
    return trace_program(read(path), language_of(name), name, stdin, max_steps, path)


def program_page(path, learn=False, stdin='', max_steps=MAX_STEPS, live=None, title=None, site=None):
    """Build the page for a program file."""
    name = os.path.basename(path)
    trace = trace_file(path, stdin, max_steps)
    return make_page(title or name, [{'label': 'Sample' if title else name, **trace}], learn=learn, live=live, site=site)


def lesson_ids():
    """Return the names of all lessons, in teaching order."""
    names = [name for name in os.listdir(LESSONS) if os.path.isfile(os.path.join(LESSONS, name, 'lesson.json'))]
    return sorted(names, key=lambda name: load_lesson(name)['order'])


def load_lesson(name):
    """Return the content of a lesson."""
    return json.loads(read(LESSONS, name, 'lesson.json'))


def measure_growth(name, growth):
    """
    Count the work of a lesson's algorithm for several sizes.

    The program growth.c uses SIZE. It can include program.c to share its functions.
    """
    path = os.path.join(LESSONS, name, 'growth.c')
    code = read(path)
    return [[size, CounterC(f'#define SIZE {size}\n{code}', path=path).count(growth['measure'])]
            for size in growth['sizes']]


def lesson_page(name, live=None, site=None):
    """Build the page for a lesson: its program, the changed version and how its work grows."""
    lesson = load_lesson(name)
    if 'growth' in lesson:
        lesson['growth']['rows'] = measure_growth(name, lesson['growth'])
    programs = [{'label': label, **trace_program(read(LESSONS, name, file), 'c', file)}
                for label, file in (('Original', 'program.c'), ('Changed', 'changed.c'))]
    return make_page(lesson['title'], programs, lesson, True, live, site=site)
