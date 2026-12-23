"""Builds self-contained HTML pages from traces."""

import html
import json
import os

from . import engine
from .tracer import MAX_STEPS, CounterC, language_of, trace_program

VIEWER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'viewer')
LESSONS = os.path.join(engine.REPOSITORY, 'lessons')
EXAMPLES = os.path.join(engine.REPOSITORY, 'examples')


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


def make_page(title, programs, lesson=None, learn=False):
    """
    Build a page.

    Parameters:
        title (str): The title of the page.
        programs (list): Traces with a 'label'. The page switches between them.
        lesson (dict or None): The content of a lesson.
        learn (bool): Whether the page starts in education mode.
    """
    data = json.dumps({'programs': programs, 'lesson': lesson, 'learn': learn},
                      ensure_ascii=False, separators=(',', ':'))
    return fill(read(VIEWER, 'viewer.html'), {
        'title': html.escape(title),
        'style': read(VIEWER, 'viewer.css'),
        'script': read(VIEWER, 'viewer.js'),
        'data': data.replace('<', '\\u003c')  # So that program text cannot end the script element
    })


def program_page(path, learn=False, stdin='', max_steps=MAX_STEPS):
    """Build the page for a program file."""
    name = os.path.basename(path)
    trace = trace_program(read(path), language_of(name), name, stdin, max_steps, path)
    return make_page(name, [{'label': name, **trace}], learn=learn)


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


def lesson_page(name):
    """Build the page for a lesson: its program, the changed version and how its work grows."""
    lesson = load_lesson(name)
    if 'growth' in lesson:
        lesson['growth']['rows'] = measure_growth(name, lesson['growth'])
    programs = [{'label': label, **trace_program(read(LESSONS, name, file), 'c', file)}
                for label, file in (('Original', 'program.c'), ('Changed', 'changed.c'))]
    return make_page(lesson['title'], programs, lesson, True)


def build_site(folder):
    """Write all lessons and examples and a page that links to them."""
    os.makedirs(folder, exist_ok=True)
    lessons, examples = [], []
    topic = None
    for name in lesson_ids():
        lesson = load_lesson(name)
        if lesson['topic'] != topic:
            topic = lesson['topic']
            lessons.append(f'{"</ul>" if lessons else ""}<h3>{html.escape(topic)}</h3><ul>')
        write(os.path.join(folder, f'{name}.html'), lesson_page(name))
        lessons.append(f'<li><a href="{name}.html">{html.escape(lesson["title"])}</a>'
                       f'<p>{html.escape(lesson["goal"])}</p></li>')
    lessons.append('</ul>')
    for file in sorted(os.listdir(EXAMPLES)):
        page = f'example-{file.replace(".", "-")}.html'
        write(os.path.join(folder, page), program_page(os.path.join(EXAMPLES, file)))
        examples.append(f'<li><a href="{page}">{html.escape(file)}</a></li>')
    write(os.path.join(folder, 'index.html'), fill(read(VIEWER, 'index.html'), {
        'style': read(VIEWER, 'viewer.css'), 'lessons': '\n'.join(lessons), 'examples': '\n'.join(examples)}))
