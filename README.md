# struixViz

Step through a small C program, forwards and backwards, and see its data change next to the line that changed it.

struixViz runs [struixC and struixLang](https://github.com/sayak-brm/struixLang) programs. It records every step and
writes one HTML file that works offline in any current browser.

- **Explore** any program: current line, arrays with index markers, calls with their variables, output and, for
  struixLang, the stack.
- **Learn** (C only): the page stops at decisions and asks which line runs next. Lessons add a goal, an explanation and
  one thing to change.

## Start

Needs Python 3.10 or later and git.

```sh
git clone --recurse-submodules https://github.com/sayak-brm/struixViz.git
cd struixViz
python -m pip install -r requirements.txt
python struixViz.py --site site --open
```

The last command makes all lessons and examples and opens the start page. If the folder `struixLang` is empty, run
`git submodule update --init`.

## Commands

| command | result |
|---|---|
| `python struixViz.py program.c --open` | A page for your own C program |
| `python struixViz.py program.sx --open` | A page for a struixLang program |
| `python struixViz.py program.c --learn` | The same, starting with prediction questions |
| `python struixViz.py program.c --input numbers.txt` | Gives the program the lines of a file as input |
| `python struixViz.py --lesson binary-search` | One lesson: `linear-search`, `binary-search`, `bubble-sort` or `factorial` |
| `python struixViz.py program.c --json` | The recorded steps as JSON |

Pages are written to the current folder as `<name>.viz.html`, or to the file after `-o`.
Keys: arrows step, space plays, Home and End jump.

**Making a page runs the program on your computer**, so only use programs that you trust. Opening a page does not.

## Limits

- C programs can use what [struixCC supports](https://sayak-brm.github.io/struixLang/docs/struixCC): no `#include`,
  pointers or structs yet. Print with `PRINT(value)`.
- Recording stops after 2,000 steps. Change this with `--max-steps`.
- Input is given before the run, not typed into the page.
- To run a changed program, edit the file and make the page again.
- A `char` variable is shown as its number. `char` arrays are shown as text.

## How it works

1. struixCC compiles the program with step markers (`compile(code, trace=True)`).
2. `struixviz/tracer.py` runs it and records the state before every line or word.
3. `struixviz/page.py` puts the steps into the page in `struixviz/viewer`, which draws each step on its own. So going
   back needs no support from the interpreter.

A lesson is a folder in `lessons` with `lesson.json`, `program.c` and `changed.c`.

To use another checkout of struixLang than the submodule, set the environment variable `STRUIXLANG` to its folder.

## Tests

```sh
python tests/test_tracer.py
python -m pip install playwright && python -m playwright install chromium
python tests/test_pages.py
```

## Licence

Copyright 2026 Sayak Brahmachari. Licensed under the [Apache License 2.0](LICENSE).
