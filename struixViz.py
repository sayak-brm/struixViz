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
    parser.add_argument('--editor', action='store_true',
                        help="with --site: programs can be edited and run in the browser (downloads 14 MB once)")
    parser.add_argument('--serve', type=int, nargs='?', const=8000, metavar='PORT',
                        help="with --site: show the site at http://127.0.0.1:PORT, by default 8000")
    args = parser.parse_args()
    if sum(map(bool, (args.file, args.lesson, args.site))) != 1:
        parser.error("give a program, --lesson or --site")
    if (args.editor or args.serve is not None) and not args.site:
        parser.error("--editor and --serve need --site")
    if args.editor and args.open and args.serve is None:
        parser.error("the editor only works on a web server: add --serve")
    if args.max_steps is not None and args.max_steps < 1:
        parser.error("--max-steps must be at least 1")
    return args


def make(args):
    """Write the requested files. Returns the path of the one to open."""
    from struixviz import page, site
    from struixviz.tracer import MAX_STEPS, language_of, trace_program

    if args.site:
        site.build(args.site, args.editor)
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


def serve(args):
    """Show the site until Ctrl+C is pressed."""
    from struixviz.site import make_server
    try:
        server = make_server(args.site, args.serve)
    except OSError as e:
        sys.exit(f"Error: Port {args.serve} cannot be used: {e}")
    address = f'http://127.0.0.1:{server.server_port}/'
    print(f"The site is at {address} until you press Ctrl+C.", flush=True)
    if args.open:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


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
    if args.serve is not None:
        serve(args)
    elif args.open:
        webbrowser.open(pathlib.Path(output).resolve().as_uri())


if __name__ == '__main__':
    main()
