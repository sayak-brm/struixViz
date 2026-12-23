# The trace as JSON

`python render.py program.c -o trace.json` writes everything that the pages are drawn from.

| key | content |
|---|---|
| `code` | The C program |
| `steps` | The steps in order |
| `code_steps` | What a step can point to: `line`, `text`, `kind` (`statement`, `condition`, `update` or `call`), `function` |
| `calls` | Function calls with their values. Steps refer to them by index |
| `contents` | Contents of arrays and structs, as lists. Steps refer to them by index |
| `memory` | What stays the same about each block: `name`, `origin` (`local`, `global`, `heap`, `literal`), `isVariable`, `struct`, `place` (where it was allocated) |
| `structs` | For each kind of struct: `name` and `members`. `isSelf` marks pointers to the same kind, as in a list |
| `variables` | For each function, the C `name` and `type` of each variable |

**A step** shows the state before its line runs:

| key | content |
|---|---|
| `event` | `call` (a function starts), `line`, `return` or `error` (always the last step) |
| `step` | Index in `code_steps`. Not there for `return` and `error` |
| `frames` | Indexes in `calls`, `main` first and the running function last |
| `globals` | Values of the global variables |
| `blocks` | For each block number, the index of its current content in `contents` |
| `reads`, `writes` | Cells that the line before used, as `[block, index]` |
| `printed` | Text that the line before printed |
| `gone`, `lost` | Blocks that were freed or have ended, and `malloc` memory that no variable leads to |
| `value`, `message`, `leaks`, `limit` | The result of a `return`, the text of an `error`, lines whose memory was never freed, and why the recording stopped early |

**A value** is a number, `null` (not set yet), `{"text": "1.5", "number": 1.5}`, `{"ref": 3}` (an array or struct in block 3), or
`{"to": [3, 0]}` (a pointer to cell 0 of block 3). The null pointer is `0`. The members of a struct are the cells of its block.

Read the arrays of each step like this:

```python
import json

trace = json.load(open('trace.json', encoding='utf-8'))
for number, step in enumerate(trace['steps'], 1):
    call = trace['calls'][step['frames'][-1]]
    for name, value in call['variables'].items():
        if isinstance(value, dict) and 'ref' in value:
            print(number, name, trace['contents'][step['blocks'][str(value['ref'])]])
```

Names such as `x$2` belong to a second variable `x`. `variables` has the C name.
