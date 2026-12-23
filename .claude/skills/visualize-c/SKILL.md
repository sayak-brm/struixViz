---
name: visualize-c
description: Runs a small C program with limits and turns its execution into something to show - an interactive HTML page, an SVG or PNG of one step, an animated GIF, or the steps as JSON. Draws arrays, pointers, structs, linked lists, trees, the call stack and the output. Use it when someone wants to see, explain, teach or debug what a piece of C code does, step by step - for example "visualize this sort", "show how this linked list changes", "make a diagram of these pointers", "animate this algorithm", "why does this C code crash".
---

# Visualize a C program

One command runs the program and writes the files. It is `render.py` in the root folder of this repository, three folders
above this file. The paths below are relative to that folder; the C file and the outputs can be anywhere.

## Set up once

```sh
git submodule update --init
python -m pip install -r requirements.txt
```

HTML and JSON need nothing else. For SVG, PNG and GIF, also run:

```sh
python -m pip install playwright pillow
python -m playwright install chromium
```

If Chrome or Edge is installed, the last command is not needed.

## Use

1. **Write the C code to a file.** It needs a `main` without parameters. If you only have a function, write a small `main`
   that calls it with 4 to 8 values: pictures of more are hard to read.
2. **List the steps** to see that it runs, and to choose what to show:

   ```sh
   python render.py sort.c --list
   ```

   Each line has the step number, the C line and what comes next: `   18  line 9      next: a[j + 1] = old`.

   **The line of a `for` loop has several steps:** the start once, then the check before each turn and the update after it.
   Each counts for `line:N:K`. So for a loop in line 5, `line:5:1` is `int i = 0`, `line:5:2` the first check, and
   `line:5:3` the first update. Use the list to find the right one.
3. **Write the files.** The extension gives the format, and `-o` can be repeated:

   ```sh
   python render.py sort.c -o sort.html
   python render.py sort.c -o swap.svg -o swap.png --step after:9:2
   python render.py sort.c -o sort.gif --view arrays,story,stack --steps 10-40 --delay 500
   ```
4. **Look at each image** before you hand it over. Check that it shows the moment you mean.

## Choose the format

| where it will be shown | format |
|---|---|
| Browser, web page, notebook, or a file to send | `.html`: one file, works offline from disk. The viewer can step through the whole run |
| Inside another page | `.html` with `--embed`, in `<iframe src="run.html" sandbox="allow-scripts" width="1100" height="700">` |
| Document, slide, README, design tool | `.svg`: sharp at any size, with real text |
| Chat, issue, terminal with images | `.png` |
| Chat or README where the change matters | `.gif` |
| Your own drawing, or an answer in words | `.json`: see [trace.md](trace.md) |

## Options

| option | meaning |
|---|---|
| `--step STEP` | The step of an image, or the first one of a page: a number, `first`, `last`, `line:N` (before line N runs for the first time), `line:N:K` (the K-th time), or `after:N` and `after:N:K` (when the line is done, with the functions it calls) |
| `--steps FROM-TO` | Part of the run for a GIF, such as `10-60` or `line:5-last` |
| `--every N`, `--delay MS` | Only every N-th step of a GIF, and the time for each (700 ms by default). For chat, stay under about 20 seconds; the command prints the length |
| `--view LIST` | What to show: `code`, `story` (one sentence about the step), `arrays`, `pointers` (to variables), `structs` (also lists and trees), `calls` (tree of recursive calls), `stack` (functions and variables), `output`. All by default |
| `--theme light` or `dark` | Images are light by default. A page follows the settings of the person who looks at it, unless you set this |
| `--stdin "4 5"` or `--input FILE` | What the program reads with `scanf` |
| `--learn` | A page that asks which line runs next |
| `--max-steps N`, `--timeout S` | Limits, by default 2000 steps and 10 seconds |

A step shows the state **before** its line runs. "At the moment when the value is put in" mostly means `after:N`.

Images without `--step` show the last step, often after the data is gone. For a list or a sort, choose a step in the middle.
If the program stops with an error, `last` is the error, for images and pages.

**Keep pictures small.** Leave out `code` if the program is long, for example with `--view story,structs`. Keep `stack` when a
variable matters, such as the value that a sort holds while it moves others.

## Results

| exit code | meaning | what to do |
|---|---|---|
| 0 | Files written | |
| 1 | Nothing written. The reason is in the error output, for C as `sort.c:7: message`. A few have no line, such as a missing `main` or `}` | Correct the code, or change what is not supported |
| 2 | Wrong arguments | |
| 3 | Files written, but the program stops with an error, given as `sort.c:7: message` | This is often what the user asks about. The last step shows the mistake |

A note tells you if the program was stopped at the step limit. Then the run is not complete, so say so.

## Limits

- **The code is not trusted.** It runs in its own process, without files, networks or Python. It can only include the
  built-in headers: `stdio.h`, `stdlib.h`, `string.h`, `math.h`, `limits.h`, `stdbool.h`, `stddef.h` and `struix.h`.
- **It is not a full C compiler.** Unions, `enum`, `goto`, `realloc`, pointers to functions and `main(argc, argv)` do not
  work. Numbers do not overflow. Do not use it to prove how a real compiler behaves.
- A variable can have 40,000 bytes, and `malloc` gives 1,000,000 bytes in all. The output ends after 100,000 characters.
- Images show the first 100 cells of an array, up to 40 structs of a type, the last 20 lines of the output and 8 calls. A GIF has at most 150 pictures; for longer
  runs it takes every second or third step and says so.

## Help the picture

These lines in the C code change what is drawn. Put them after the declarations of the variables:

```c
#pragma viz range a low high      // only this part of the array matters in this function
#pragma viz tree heap size        // draw the array as a binary tree, too
#pragma viz graph edges visited   // draw the matrix as a graph, too
```
