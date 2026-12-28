# struixViz

**See what your C program is doing, one line at a time.**

struixViz runs a small C program and turns it into a web page you can step through, forwards and backwards. You see
which line runs, how the variables and arrays change, and which function called which.

It is made for people who know a little C and are starting with algorithms: searching, sorting, recursion.

## Try it

You need [Python](https://www.python.org/downloads/) 3.10 or newer and [git](https://git-scm.com/downloads).

```sh
git clone --recurse-submodules https://github.com/sayak-brm/struixViz.git
cd struixViz
python -m pip install -r requirements.txt
python struixViz.py --site site --open
```

A page with lessons and examples opens in your browser. Pick **Binary search** and press **Next**.

If you see "struixLang was not found", run `git submodule update --init` and try the last command again.

## See your own program

Save this as `hello.c`, or use your own file:

```c
#include <stdio.h>

int main() {
    int numbers[4] = {3, 8, 2, 5};
    int largest = numbers[0];
    for (int i = 1; i < 4; i++) {
        if (numbers[i] > largest) {
            largest = numbers[i];
        }
    }
    printf("%d\n", largest);
    return 0;
}
```

Then run:

```sh
python struixViz.py hello.c --open
```

This makes `hello.viz.html`. It is a single file that works offline, so you can also send it to someone.

When you change your program, run the command again to update the page. Or use the editor:

## Edit and run in the browser

```sh
python struixViz.py --site site --editor --serve --open
```

This opens the lessons with an **Edit** button on each page, and a page for your own programs. Change the code, type the
input if the program reads any, and press **Run**. Mistakes are listed with their lines.

- Programs run in your browser, in a part of it that has no access to your files. Nothing is sent anywhere.
- The first run takes a few seconds, because it loads Python (about 6 MB compressed). Later runs are fast. The editor
  tells you when everything is stored, so that the site also works without a connection.
- **Stop** ends a program at any time. The page also stops a program after 10 seconds, 2,000 steps or 100,000 characters
  of output. A variable can have 40,000 bytes, and `malloc` gives 1,000,000 bytes
  in all. Of a large array, the page shows the first 300 cells.
- Your text is kept in the browser, so it is still there after a reload.

The first command downloads 14 MB once. The site is only visible on your own computer, until you press Ctrl+C.

## Two ways to use a page

- **Explore:** step through at your own pace, or press Play and watch.
- **Learn:** the page stops now and then and asks you to predict: which line runs next, or what a cell will hold.

You can switch between them at the top of the page.

These lessons are ready to use:

- **Searching:** linear search, binary search
- **Simple sorting:** bubble sort, selection sort, insertion sort
- **Recursion:** factorial, Fibonacci
- **Divide and conquer:** merge sort, quicksort
- **Stacks and queues:** stack, queue, circular queue
- **Heaps:** binary heap
- **Graphs:** breadth-first search, depth-first search
- **Pointers and memory:** swap, walk through text, growing array
- **Linked lists:** linked list, queue, reversal
- **Trees:** binary search tree, visiting in order
- **Tables of lists:** hash table, graph as lists

Each lesson ends with a small change to think about. The lessons on searching, sorting, recursion, heaps,
search trees and hash tables also show how the work grows when there is more data.

The marks above the buttons are a map of the whole run: one mark for each step, at the height of its line in the code. A loop
is a pattern that repeats, and a call jumps to another height. Drag along the map to move through the run. In Learn mode it
fills up as you go, and the small squares are the questions.

You can also use the keyboard: left and right arrows to step, space to play or pause. Hold **Next** or **Back** to keep going.

In the picture, a filled cell was just set, a cell with a ring was just read, and a small crossed-out value is the one from before.

## What to know before you start

- **Most of C works,** including pointers, structs, `malloc`, `printf` and `scanf`. Unions, `enum`, `goto`, `realloc` and
  pointers to functions do not. Here is [the full list](https://sayak-brm.github.io/struixLang/docs/struixCC).
- **Mistakes stop the program.** An index outside an array, a use of freed memory or of a variable without a value gives
  an error at its line, where a real program might go on with wrong values.
- **The page shows one file.** You can `#include` your own header, but code inside it runs without being shown.
- **Long programs are cut off** after 2,000 steps. Add `--max-steps 5000` to see more.
- **Your program really runs on your computer** when you make a page, so only use code you trust. Opening a finished
  page does not run it again.

## Pointers and structs

- **Pointers** to variables are arrows. A pointer that moves through an array is a marker under its cell.
- **Memory from `malloc`** is drawn until it is freed. Freed memory that a pointer still refers to is crossed out, and
  memory that nothing points to any more is marked as lost.
- **Lists and trees** are drawn when a struct has pointers to its own type. One pointer makes a list, two make a tree. If
  one of them is called `prev` or `previous`, it is a list with links in both directions.
- **Tables of lists,** as in a hash table, have one row for each list. Other structs are tables with a column for each
  member.
- A question mark means that there is no value yet.

## Help the page draw your program

The page works out most things on its own, such as which variable points at which cell. For the rest, add one of these
lines to your program, inside the function that has the variables. Other C compilers ignore them.

| line | what you see |
|---|---|
| `#pragma viz range a low high` | Cells of `a` outside `low` to `high` are dashed |
| `#pragma viz tree heap size` | The first `size` cells of `heap` are also drawn as a tree |
| `#pragma viz graph edges visited` | The table `edges` is also drawn as a graph, with a tick for each node in `visited` |

## More options

| add this | to do this |
|---|---|
| `--learn` | Start the page in Learn mode |
| `--input numbers.txt` | Give your program input from a file. Read it with `scanf` |
| `-o page.html` | Choose the name of the page |

To make just one lesson, run `python struixViz.py --lesson binary-search --open`.

## Pictures, animations and agents

`render.py` turns a program into a page, an image of one step, an animation or data:

```sh
python -m pip install playwright pillow
python -m playwright install chromium
python render.py hello.c -o hello.html -o hello.svg -o hello.gif
```

The repository also has a skill for coding agents, such as Claude Code. Open the repository with your agent and ask, for
example, "show me how this sort works". The instructions are in [SKILL.md](.claude/skills/visualize-c/SKILL.md), and any agent
that can run commands can follow them.

## Want to help?

Run the tests before you send a change:

```sh
python tests/test_tracer.py
python -m pip install playwright pillow
python -m playwright install chromium
python tests/test_pages.py
python tests/test_render.py
python tests/test_site.py
```

A lesson is a folder in `lessons` with a program, a changed version of it and a `lesson.json` with the text. The
optional `growth.c` runs the algorithm for several sizes.

## Licence

Copyright 2026 Sayak Brahmachari. Free to use under the [Apache License 2.0](LICENSE).

The pages contain the typeface [Recursive](https://github.com/arrowtype/recursive), under the
[SIL Open Font License 1.1](struixviz/viewer/font/LICENSE.txt).
