"""
Turns a C program into something to show: a page, an image, an animation or data.

Example: python render.py program.c -o run.html -o step.png --step line:7
"""

import argparse
import os
import sys

from struixviz.engine import EngineError

# Exit codes
FAILED = 1         # Nothing was written: the program does not compile, or something is missing
STOPPED = 3        # The files were written, but the program stops with an error


def parse_arguments():
    parser = argparse.ArgumentParser(description="Run a C program with limits and show its steps.",
                                     epilog="Exit codes: 0 done; 1 nothing written, for example if the program does not compile; "
                                            "2 wrong arguments; 3 files written, but the program stops with an error.")
    parser.add_argument('file', help="the C program, or - to read it from the standard input")
    parser.add_argument('-o', '--output', action='append', default=[], metavar='FILE',
                        help="a file to write: .html, .json, .svg, .png or .gif. Can be repeated")
    parser.add_argument('--list', action='store_true', help="print all steps with their numbers and lines")
    parser.add_argument('--input', metavar='FILE', help="text file with the input of the program")
    parser.add_argument('--stdin', metavar='TEXT', help="the input of the program itself; \\n starts a new line")
    parser.add_argument('--step', default=None, metavar='STEP',
                        help="the step of an image, and the first one of a page: a number, first, last, line:N (the first time "
                             "line N is next), line:N:K (the K-th time) or after:N:K (when that line is done). Default: last for images, first for pages")
    parser.add_argument('--steps', metavar='FROM-TO', help="the steps of an animation, such as 10-60 or line:5-last")
    parser.add_argument('--every', type=int, metavar='N', help="use only every N-th step in an animation")
    parser.add_argument('--delay', type=int, default=700, metavar='MS', help="milliseconds for each step of an animation (default 700)")
    parser.add_argument('--view', metavar='LIST', help="what to show, separated by commas: code, story, arrays, pointers, structs, "
                                                       "calls, stack, output (default: all)")
    parser.add_argument('--theme', choices=('light', 'dark'), help="default: light for images, that of the viewer for pages")
    parser.add_argument('--scale', type=float, default=2, metavar='N', help="pixels for each unit of a PNG (default 2)")
    parser.add_argument('--embed', action='store_true', help="make the page without its title, for use inside another page")
    parser.add_argument('--learn', action='store_true', help="start the page with prediction questions")
    parser.add_argument('--max-steps', type=int, default=2000, metavar='N', help="stop recording after N steps (default 2000)")
    parser.add_argument('--timeout', type=float, default=10, metavar='S', help="stop the program after S seconds (default 10)")
    args = parser.parse_args()
    if not args.output and not args.list:
        parser.error("give at least one -o FILE, or --list")
    if args.input and args.stdin is not None:
        parser.error("use --input or --stdin, not both")
    if min(args.max_steps, args.timeout, args.delay, args.scale, args.every or 1) <= 0:
        parser.error("numbers have to be larger than 0")
    return args


def render(args):
    """Run the program and write the files. Returns the exit code."""
    from struixviz import render as renderer
    from struixviz.page import read

    views = None
    if args.view:
        views = [view.strip() for view in args.view.split(',')]
        unknown = [view for view in views if view not in renderer.VIEWS]
        if unknown:
            raise renderer.RenderError(f"There is no view '{unknown[0]}'. Views: {', '.join(renderer.VIEWS)}")
    formats = [renderer.format_of(path) for path in args.output]
    code = sys.stdin.buffer.read().decode('utf-8-sig') if args.file == '-' else read(args.file)
    name = 'program.c' if args.file == '-' else os.path.basename(args.file)
    stdin = read(args.input) if args.input else (args.stdin or '').replace('\\n', '\n')
    trace = renderer.run_program(code, stdin, name, args.max_steps, args.timeout)

    if args.list:
        for index in range(len(trace['steps'])):
            print(renderer.describe_step(trace, index))
    is_page_only = all(kind in ('html', 'json') for kind in formats)
    step = renderer.find_step(trace, args.step or ('first' if is_page_only else 'last'))
    frames, every = renderer.find_frames(trace, args.steps, args.every) if 'gif' in formats else ([], 1)
    renderer.write_outputs(trace, args.output, step, frames, views, args.theme, args.scale, args.delay, args.embed, args.learn)
    for path in args.output:
        print(f'Wrote {os.path.abspath(path)}')
    if every > 1 and not args.every:
        print(f'Note: The animation has only every {every}. step, as the run is long. Use --steps to choose a part.', file=sys.stderr)

    if frames:
        print(f'The animation has {len(frames)} pictures and takes {len(frames) * args.delay / 1000:.0f} seconds.', file=sys.stderr)
    last = trace['steps'][-1]
    print(f"{len(trace['steps'])} steps", file=sys.stderr)
    if 'limit' in last:
        print(f"Note: The program was stopped after {last['limit']}.", file=sys.stderr)
    if last['event'] == 'error':
        print(renderer.printable(f"{name}:{renderer.line_of(trace, last)}: {last['message']}"), file=sys.stderr)
        return STOPPED
    return 0


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8')
    args = parse_arguments()
    try:
        from struixviz.render import RenderError
        try:
            return render(args)
        except RenderError as e:
            print(f'Error: {e}' if not str(e).startswith(os.path.basename(args.file)) else e, file=sys.stderr)
    except (EngineError, OSError, UnicodeDecodeError) as e:
        print(f'Error: {e}', file=sys.stderr)
    return FAILED


if __name__ == '__main__':
    sys.exit(main())
