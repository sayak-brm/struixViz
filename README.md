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

When you change your program, run the command again to update the page.

## Two ways to use a page

- **Explore:** step through at your own pace, or press Play and watch.
- **Learn:** the page stops at decisions and asks you which line runs next. Click the line you expect.

You can switch between them at the top of the page. There are four lessons: linear search, binary search, bubble sort
and factorial. Each one ends with a small change to think about.

You can also use the keyboard: left and right arrows to step, space to play or pause.

## What to know before you start

- **Not all of C works yet.** Numbers, arrays, loops, `if`, `switch`, functions and common ones like `printf` do.
  Structs, `malloc`, `scanf`, and `*` and `&` for pointers do not. Here is
  [the full list](https://sayak-brm.github.io/struixLang/docs/struixCC).
- **The page shows one file.** You can `#include` your own header, but code inside it runs without being shown.
- **Long programs are cut off** after 2,000 steps. Add `--max-steps 5000` to see more.
- **Your program really runs on your computer** when you make a page, so only use code you trust. Opening a finished
  page does not run it again.

## More options

| add this | to do this |
|---|---|
| `--learn` | Start the page in Learn mode |
| `--input numbers.txt` | Give your program input from a file. Read each line with `INPUT()`, which needs `#include <struix.h>` |
| `-o page.html` | Choose the name of the page |

To make just one lesson, run `python struixViz.py --lesson binary-search --open`.

## Want to help?

Run the tests before you send a change:

```sh
python tests/test_tracer.py
python -m pip install playwright
python -m playwright install chromium
python tests/test_pages.py
```

A lesson is a folder in `lessons` with a program, a changed version of it and a `lesson.json` with the text.

## Licence

Copyright 2026 Sayak Brahmachari. Free to use under the [Apache License 2.0](LICENSE).
