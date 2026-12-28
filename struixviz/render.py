"""
Renders the run of a C program: as a page, an image of one step, an animation, or data.

The program is not trusted. It runs in a process of its own with the limits of struixviz/live.py.
"""

import contextlib
import json
import os
import re
import subprocess
import sys

from . import engine, page

VIEWS = ('code', 'story', 'arrays', 'pointers', 'structs', 'calls', 'stack', 'output')
FORMATS = ('html', 'json', 'svg', 'png', 'gif')
MAX_FRAMES = 150


class RenderError(Exception):
    """Something that the user can correct."""


def printable(text):
    """Return a text in one line without control characters. A program could use them to change the terminal."""
    return ''.join(char if char.isprintable() else ' ' if char == '\n' else f'\\x{ord(char):02x}' for char in str(text))


def run_program(code, stdin, name, max_steps, timeout):
    """Run a program with limits. Returns its trace. The errors of a program have the form file:line: message."""
    request = json.dumps({'code': code, 'stdin': stdin, 'name': name, 'max_steps': max_steps})
    environment = {**os.environ, 'PYTHONUTF8': '1'}
    if 'STRUIXLANG' in environment:
        environment['STRUIXLANG'] = os.path.abspath(environment['STRUIXLANG'])
    try:
        # Python imports modules from the working directory first, so it must not be the folder of the program
        process = subprocess.run([sys.executable, '-m', 'struixviz.live'], input=request, capture_output=True,
                                 cwd=engine.REPOSITORY, encoding='utf-8', timeout=timeout, env=environment, check=False)
    except subprocess.TimeoutExpired:
        raise RenderError(f'{name}: Stopped after {timeout:g} seconds. The program may have an endless loop, '
                          'or calculate with huge numbers.') from None
    if process.returncode:
        raise RenderError(f'{name}: The program could not be run. {printable(process.stderr.strip()[-600:])}')
    result = json.loads(process.stdout)
    if 'errors' in result:
        raise RenderError('\n'.join(printable(f"{name}:{error['line']}: {error['message']}" if error['line'] else f"{name}: {error['message']}")
                                    for error in result['errors']))
    return result['trace']


def line_of(trace, step):
    """Return the C line of a step, or None."""
    if 'step' in step:
        return trace['code_steps'][step['step']]['line']
    return trace['calls'][step['frames'][-1]]['line'] if step['frames'] else None


def describe_step(trace, index):
    """Return a step in one line of text."""
    step = trace['steps'][index]
    function = re.sub(r'\$\d+$', '', trace['calls'][step['frames'][-1]]['function']) if step['frames'] else ''
    if step['event'] == 'error':
        text = f"error: {step['message']}"
    elif step['event'] == 'return':
        text = f'{function} returns'
    elif step['event'] == 'call':
        text = f'{function} starts'
    elif step['event'] == 'line':
        text = f"next: {trace['code_steps'][step['step']]['text']}"
    else:
        text = 'end'
    return printable(f"{index + 1:5}  line {line_of(trace, step) or '-':<4} {'  ' * (len(step['frames']) - 1)}{text}")


def find_step(trace, text):
    """
    Return the index of a step.

    Parameters:
        text (str): A number from 1, 'first', 'last', 'line:N' for the first time that line N is
            next, 'line:N:K' for the K-th time, or 'after:N:K' for the state when that line is done.
    """
    count = len(trace['steps'])
    if text in ('first', 'last'):
        return 0 if text == 'first' else count - 1
    match = re.fullmatch(r'(line|after):(\d+)(?::(\d+))?', text)
    if match:
        line, turn = int(match.group(2)), int(match.group(3) or 1)
        found = [index for index, step in enumerate(trace['steps']) if 'step' in step and line_of(trace, step) == line]
        if not 1 <= turn <= len(found):
            raise RenderError(f'Line {line} is next in {len(found)} steps, so there is no step {text}. Use --list to see all steps.')
        start = found[turn - 1]
        if match.group(1) == 'line':
            return start
        # Functions that the line calls are part of it
        depth = len(trace['steps'][start]['frames'])
        return next((index for index in range(start + 1, count) if len(trace['steps'][index]['frames']) <= depth), count - 1)
    if text.isdigit() and 1 <= int(text) <= count:
        return int(text) - 1
    raise RenderError(f"There is no step '{text}'. Use a number from 1 to {count}, first, last, line:N, line:N:K, after:N or after:N:K.")


def find_frames(trace, text, every):
    """Return the indexes of the steps in an animation, and whether steps were left out to limit their number."""
    first, last = 0, len(trace['steps']) - 1
    if text:
        start, dash, end = text.partition('-')
        if not dash:
            raise RenderError("Give the steps of an animation as FROM-TO, such as 10-60 or line:5-last.")
        first, last = find_step(trace, start), find_step(trace, end)
        if first > last:
            raise RenderError(f'The first step of {text} comes after the last one.')
    needed = -(-(last - first + 1) // MAX_FRAMES)
    step = every or max(1, needed)
    if every and needed > every:
        raise RenderError(f'An animation can have {MAX_FRAMES} pictures. Use --every {needed} or fewer --steps.')
    frames = list(range(first, last + 1, step))
    return frames if frames[-1] == last else [*frames, last], step


@contextlib.contextmanager
def open_browser():
    """Start a browser without a window: the one from Playwright, or an installed Chrome or Edge."""
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise RenderError('Images need Playwright. Run:\n  python -m pip install playwright pillow\n  python -m playwright install chromium\n'
                          'HTML and JSON work without it.') from None
    with sync_playwright() as playwright:
        browser = None
        for channel in (None, 'chrome', 'msedge'):
            try:
                browser = playwright.chromium.launch(channel=channel)
                break
            except Error:
                continue
        if browser is None:
            raise RenderError('Images need a browser. Run:\n  python -m playwright install chromium\nHTML and JSON work without it.')
        try:
            yield browser
        except Error as e:
            raise RenderError('The browser could not make the picture. It may be too large: use --view to show less, or '
                              f'--scale 1. ({printable(e)[:200]})') from None
        finally:
            browser.close()


class Camera:
    """Takes pictures of the steps of a trace."""

    def __init__(self, browser, html, scale):
        self.tab = browser.new_page(viewport={'width': 1600, 'height': 1000}, device_scale_factor=scale)
        self.tab.route('**/*', lambda route: route.abort())  # The page needs nothing else
        self.tab.set_content(html)
        self.tab.evaluate('Promise.all([...document.fonts].map(font => font.load()))')

    def show(self, index):
        """Show a step. Returns the width and height of its content."""
        return self.tab.evaluate("""index => {
            go(index);
            const {width, height} = document.querySelector('main').getBoundingClientRect();
            return [Math.ceil(width), Math.ceil(height)];
        }""", index)

    def resize(self, width, height):
        self.tab.set_viewport_size({'width': width, 'height': height})

    def take_png(self, index):
        self.resize(*self.show(index))
        return self.tab.screenshot()

    def take_svg(self, index):
        self.resize(*self.show(index))
        return self.tab.evaluate(page.read(page.VIEWER, 'export.js')) + '\n'

    def take_gif(self, frames, delay):
        """Return an animation. All pictures have the size of the largest one."""
        import io

        try:
            from PIL import Image
        except ImportError:
            raise RenderError('Animations need Pillow. Run: python -m pip install pillow') from None
        sizes = [self.show(index) for index in frames]
        self.resize(max(width for width, _ in sizes), max(height for _, height in sizes))
        pictures = []
        for index in frames:
            self.show(index)
            pictures.append(Image.open(io.BytesIO(self.tab.screenshot())).convert('RGB'))
        # One set of colours for all pictures, so that nothing flickers
        sample = Image.new('RGB', (pictures[0].width, pictures[0].height * 3))
        for place, picture in enumerate((pictures[0], pictures[len(pictures) // 2], pictures[-1])):
            sample.paste(picture, (0, place * picture.height))
        palette = sample.quantize(128, dither=Image.Dither.NONE)
        pictures = [picture.quantize(palette=palette, dither=Image.Dither.NONE) for picture in pictures]
        data = io.BytesIO()
        pictures[0].save(data, 'GIF', save_all=True, append_images=pictures[1:], loop=0,
                         duration=[delay] * (len(pictures) - 1) + [max(delay, 2500)])
        return data.getvalue()


def write_outputs(trace, outputs, step, frames, views, theme, scale, delay, is_embedded, learn):
    """
    Write a trace to files. The extension of each file gives its format.

    Parameters:
        step (int): The step of an image, and the first one of a page.
        frames (list): The steps of an animation.
    """
    def make_html(**options):
        return page.make_page(trace['name'], [{'label': trace['name'], **trace}], learn=learn and not options.get('isImage'),
                              options={'views': views, 'theme': theme or ('light' if options.get('isImage') else None), **options})

    images = [path for path in outputs if format_of(path) in ('svg', 'png', 'gif')]
    for path in outputs:
        if format_of(path) == 'json':
            page.write(path, json.dumps(trace, ensure_ascii=False, indent=1) + '\n')
        elif format_of(path) == 'html':
            page.write(path, make_html(step=step, isEmbedded=is_embedded))
    if not images:
        return
    with open_browser() as browser:
        html = make_html(isImage=True)
        for path in images:
            kind = format_of(path)
            camera = Camera(browser, html, scale if kind == 'png' else 1)
            if kind == 'svg':
                page.write(path, camera.take_svg(step))
                continue
            data = camera.take_png(step) if kind == 'png' else camera.take_gif(frames, delay)
            with open(path, 'wb') as file:
                file.write(data)


def format_of(path):
    """Return the format of an output file."""
    extension = os.path.splitext(path)[1].lower().lstrip('.')
    if extension not in FORMATS:
        raise RenderError(f"{path}: The name has to end with one of .{', .'.join(FORMATS)}.")
    return extension
