"""Command line of struixViz."""

import argparse
import json
import os
import pathlib
import sys
import webbrowser

from struixviz.engine import EngineError


def parse_arguments():
    parser = argparse.ArgumentParser(description="Turn a struixC or struixLang program into a page that steps through it.")
    parser.add_argument('file', nargs='?', help="the program: a .c or .sx file")
    parser.add_argument('-o', '--output', help="the file to write, by default <name>.viz.html in this folder")
    parser.add_argument('--learn', action='store_true', help="start in education mode, with prediction questions")
    parser.add_argument('--input', metavar='FILE', help="text file with the input of the program")
    parser.add_argument('--max-steps', type=int, metavar='N', help="stop recording after N steps (default 2000)")
    parser.add_argument('--json', action='store_true', help="write the trace as JSON instead of a page")
    parser.add_argument('--open', action='store_true', help="open the result in the browser")
    parser.add_argument('--lesson', metavar='NAME', help="make the page of a lesson")
    parser.add_argument('--site', metavar='FOLDER', help="make all lessons and examples, with a start page")
    args = parser.parse_args()
    if sum(map(bool, (args.file, args.lesson, args.site))) != 1:
        parser.error("give a program, --lesson or --site")
    if args.max_steps is not None and args.max_steps < 1:
        parser.error("--max-steps must be at least 1")
    return args


def make(args):
    """Write the requested files. Returns the path of the one to open."""
    from struixviz import page
    from struixviz.tracer import MAX_STEPS, language_of, trace_program

    if args.site:
        page.build_site(args.site)
        return os.path.join(args.site, 'index.html')
    if args.lesson:
        if args.lesson not in page.lesson_ids():
            sys.exit(f"Error: No lesson '{args.lesson}'. Lessons: {', '.join(page.lesson_ids())}")
        output = args.output or f'{args.lesson}.viz.html'
        page.write(output, page.lesson_page(args.lesson))
        return output

    name = os.path.basename(args.file)
    stdin = page.read(args.input) if args.input else ''
    max_steps = args.max_steps or MAX_STEPS
    if args.json:
        trace = trace_program(page.read(args.file), language_of(name), name, stdin, max_steps, args.file)
        text = json.dumps(trace, ensure_ascii=False, indent=1) + '\n'
    else:
        text = page.program_page(args.file, args.learn, stdin, max_steps)
    output = args.output or f"{os.path.splitext(name)[0]}{'.trace.json' if args.json else '.viz.html'}"
    page.write(output, text)
    return output


def main():
    args = parse_arguments()
    try:
        from struixviz.tracer import TraceError
        try:
            output = make(args)
        except TraceError as e:
            sys.exit(str(e))
    except (EngineError, OSError, UnicodeDecodeError) as e:
        sys.exit(f"Error: {e}")
    print(f"Wrote {output}")
    if args.open:
        webbrowser.open(pathlib.Path(output).resolve().as_uri())


if __name__ == '__main__':
    main()
