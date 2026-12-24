'use strict';
// The page is drawn from the current step alone, so going back and forward gives the same picture.

// The keys of many objects are C names. Without a prototype, a name such as constructor is only found if it is there.
const merge = (...parts) => Object.assign(Object.create(null), ...parts);
const NOTHING = Object.freeze(merge());
const parseData = text => JSON.parse(text, (key, value) => value && typeof value === 'object' && !Array.isArray(value) ? merge(value) : value);
const DATA = parseData(document.getElementById('data').textContent);
const QUESTIONS_PER_CONDITION = 4;
const QUESTIONS_PER_CELL_LINE = 2;
const CALLS_IN_TREE = 64;
const CELLS_IN_TREE = 31;
const NODES_IN_GRAPH = 12;
const NODES_IN_LINKED = 40;
const CHARACTERS_IN_TEXT = 200;
const LINES_IN_IMAGE = 36;
const OUTPUT_IN_IMAGE = {lines: 20, characters: 1200};
const CALLS_IN_IMAGE = 8;
const OLD_VALUE = 12;  // Characters of a value that is shown crossed out after it changed
const HOLD = {wait: 450, step: 140};  // Milliseconds until a button that is held down repeats, and between its steps
const byId = id => document.getElementById(id);

/** Puts the calls into the steps, which only have their numbers. */
function prepare(program) {
  for (const step of program.steps) step.frames = step.frames.map(index => program.calls[index]);
  return program;
}
DATA.programs.forEach(prepare);

let trace;            // The trace on the page
let current = 0;      // Number of the current step
let learning = DATA.learn;
let timer = null;
let questions;        // Step number -> {kind: 'line' or 'cell', answer, name of the cell}
let answers;          // Step number -> {tries: [numbers], done}
let tree;             // The calls of recursive functions
let walkers;          // Names of the pointers that move through an array, as function|variable
let linked;           // Type of a struct -> how to place the structs of a list or tree
let asking = false;   // Whether the question of the current step is open

/** Makes an element. Text always goes in as text, never as HTML. */
function make(tag, className, ...children) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children.filter(child => child !== null && child !== undefined));
  return element;
}

const OPTIONS = DATA.options || NOTHING;
const CELLS_IN_ARRAY = OPTIONS.isImage ? 100 : 300;
const LINES_IN_GRID = OPTIONS.isImage ? 24 : 40;  // Rows and columns
const isShown = view => !OPTIONS.views || OPTIONS.views.includes(view);

// Reading the trace

/** Returns the C name of a function. The compiler adds $2 if a struixLang word has the same name. */
const functionLabel = name => trace.language === 'c' ? name.replace(/\$\d+$/, '') : name;
const position = step => step && step.step !== undefined ? trace.code_steps[step.step] : null;
const topFrame = step => step.frames[step.frames.length - 1];
const content = (step, number) => trace.contents[step.blocks[number]];
const isReference = value => value !== null && typeof value === 'object' && 'ref' in value;
const isPointer = value => value !== null && typeof value === 'object' && 'to' in value;
const about = number => (trace.memory || [])[number] || NOTHING;  // What does not change about a block
const isGone = (step, number) => (step.gone || []).includes(number);
const isLost = (step, number) => (step.lost || []).includes(number);
/** Returns the number of the block that a value refers to, or null. */
const blockOf = value => isReference(value) ? value.ref : isPointer(value) ? value.to[0] : null;

function lineOf(step) {
  const place = position(step);
  if (place) return place.line;
  const frame = topFrame(step);
  return frame ? frame.line : null;
}

function describeVariable(name, functionName) {
  const known = (trace.variables[functionName] || NOTHING)[name] || (trace.variables[''] || NOTHING)[name];
  return known || {name, type: ''};
}

function numberOf(value) {
  if (typeof value === 'number') return value;
  return value && typeof value === 'object' && 'number' in value ? value.number : null;
}

function isCode(items) {
  return items.some(item => item && item.isCode);
}

/** Returns a value as text. Lists are shortened. */
function show(value, step, isText = false, depth = 0) {
  if (value === null) return trace.language === 'c' ? '?' : 'None';
  if (typeof value === 'number') return isText ? showCharacter(value) : String(value);
  if (isPointer(value)) return showPointer(step, value);
  if (!isReference(value)) return value.text;
  const items = content(step, value.ref);
  if (about(value.ref).type === 'c') return showText(items) || '?';
  if (depth > 2) return '[ … ]';
  if (trace.language === 'c' && items.length && items.every(item => isReference(item) && !about(item.ref).struct)) {
    return `${items.length} × ${content(step, items[0].ref).length} cells`;
  }
  const open = trace.language === 'c' ? ['{', ', ', '}'] : ['[ ', ' ', ' ]'];
  const shown = items.slice(0, 12).map((_, index) => showCell(step, value.ref, index, depth + 1));
  if (items.length > 12) shown.push('…');
  return open[0] + shown.join(open[1]) + open[2];
}

/** Returns the string that starts with the given characters, or null if it has no end or a character without a value. */
function showText(characters) {
  const end = characters.indexOf(0);
  const codes = characters.slice(0, Math.min(end < 0 ? characters.length : end, CHARACTERS_IN_TEXT));
  if (end < 0 || codes.includes(null)) return null;
  return JSON.stringify(String.fromCharCode(...codes)) + (end > codes.length ? '…' : '');
}

/** Returns the content of a cell as text. */
function showCell(step, number, index, depth = 0) {
  const value = content(step, number)[index];
  const {type, struct} = about(number);
  if (value === 0 && (struct ? memberOf(number, index).type.endsWith('*') : type === 'p')) return 'NULL';
  return show(value, step, type === 'c', depth);
}

/** Returns the value of a variable as text. */
function showVariable(step, value, known) {
  return value === 0 && known.type.endsWith('*') ? 'NULL' : show(value, step);
}

const memberOf = (number, index) => trace.structs[about(number).struct].members[index];

/** Returns the number of the struct that a value is or points to, or null. */
function structOf(step, value) {
  if (isReference(value)) return about(value.ref).struct ? value.ref : null;
  if (!isPointer(value) || about(value.to[0]).struct) return null;
  const cell = (content(step, value.to[0]) || [])[value.to[1]];
  return isReference(cell || null) && about(cell.ref).struct ? cell.ref : null;
}

const shortName = code => trace.structs[code].name.replace(/^struct /, '');

/** Names what a pointer refers to. */
function showPointer(step, {to: [number, index]}) {
  const {name, type, struct, isVariable, origin} = about(number);
  if (isGone(step, number)) return origin === 'heap' ? '→ freed memory' : `→ ${name || 'a variable'}, which is gone`;
  if (struct) return `→ ${name || shortName(struct)}.${memberOf(number, index).name}`;
  const target = structOf(step, {to: [number, index]});
  if (target !== null) return `→ ${name && isVariable ? name : shortName(about(target).struct)} ${nodeLabel(step, target)}`.trim();
  const text = type === 'c' && !isVariable ? showText(content(step, number).slice(index)) : null;
  if (text) return text;
  const place = name || 'memory';
  if (isVariable || (index === 0 && content(step, number).length !== 1)) return `→ ${place}`;
  return index === content(step, number).length ? `→ end of ${place}` : `→ ${place}[${index}]`;
}

/** Returns the values of a struct, without the pointers that connect it to others of its type. */
function nodeLabel(step, number) {
  const values = trace.structs[about(number).struct].members
    .map((member, index) => member.isSelf ? null : showCell(step, number, index)).filter(value => value !== null);
  const text = values.join(', ');
  return text.length > 18 ? `${text.slice(0, 17)}…` : text;
}

function showCharacter(code) {
  const names = {0: '\\0', 9: '\\t', 10: '\\n', 13: '\\r', 32: '␠'};
  return names[code] || (code > 32 && code < 127 ? String.fromCharCode(code) : `\\${code}`);
}

/** Lists the named arrays of a step, those of the running function first. */
function namedBlocks(step) {
  const blocks = new Map();
  const add = (name, functionName, value) => {
    // A pointer to the first cell is another name for the array, unless it moves through the array
    if (isPointer(value) && (value.to[1] !== 0 || walkers.has(`${functionName}|${name}`))) return;
    const number = blockOf(value);
    if (number === null || about(number).isVariable) return;
    if (!blocks.has(number)) blocks.set(number, []);
    blocks.get(number).push({name, functionName, ...labelOf(name, functionName)});
  };
  for (const frame of [...step.frames].reverse()) {
    for (const [name, value] of Object.entries(frame.variables)) add(name, frame.function, value);
  }
  for (const [name, value] of Object.entries(step.globals || {})) add(name, '', value);
  for (const stack of step.stacks || []) {
    for (const value of stack) if (isReference(value) && !blocks.has(value.ref)) blocks.set(value.ref, []);
  }
  return blocks;
}

function labelOf(name, functionName) {
  const known = describeVariable(name, functionName);
  return {label: known.name, type: known.type};
}

/** Returns the value of a variable that a view names, in the given call or among the global variables. */
function valueIn(step, frame, [functionName, name]) {
  if (!functionName) return step.globals[name];
  return frame.function === functionName ? frame.variables[name] : undefined;
}

/** Finds the range that the innermost call with a range view works on. */
function viewedRange(step, block) {
  for (const frame of [...step.frames].reverse()) {
    for (const view of trace.views) {
      if (view.kind !== 'range') continue;
      const [array, ...limits] = view.arguments.map(argument => valueIn(step, frame, argument));
      if (blockOf(array || null) === block && limits.every(limit => typeof limit === 'number')) {
        return limits.map((index, position) => ({label: labelOf(view.arguments[position + 1][1], view.arguments[position + 1][0]).label, index}));
      }
    }
  }
  return null;
}

/** Finds the markers of an array in the running function: a list per dimension, and the searched range. */
function markersOf(step, block, names) {
  const frame = topFrame(step);
  const none = {dimensions: [], range: trace.language === 'c' ? viewedRange(step, block) : null};
  if (!frame) return none;
  const known = trace.markers[frame.function] || NOTHING;
  const shared = trace.markers[''] || NOTHING;
  const array = names.find(entry => known[entry.name] && (entry.functionName === frame.function || !entry.functionName));
  const global = names.find(entry => !entry.functionName && shared[entry.name]);
  if (!array && !global) return none;
  const values = merge(step.globals, frame.variables);
  const place = name => ({label: describeVariable(name, frame.function).name, index: values[name]});
  const isSet = marker => typeof marker.index === 'number';
  const info = array ? known[array.name] : {dimensions: [], range: null};
  const everywhere = global ? shared[global.name].dimensions : [];
  const dimensions = Array.from({length: Math.max(info.dimensions.length, everywhere.length)},
    (_, index) => [...new Set([...info.dimensions[index] || [], ...everywhere[index] || []])]);
  const range = info.range && info.range.map(place);
  return {
    dimensions: dimensions.map(names => names.map(place).filter(isSet)),
    range: range && range.every(isSet) ? range : none.range
  };
}

// Drawing

const WORDS = /^(?:auto|break|case|char|const|continue|default|do|double|else|extern|float|for|if|int|long|register|return|short|signed|sizeof|static|struct|switch|typedef|unsigned|void|volatile|while)$/;

/**
 * Splits C code into lines with elements for keywords, and for comments and directives. They only
 * differ in weight and tone, because colours show the state of the program.
 */
function markWords(code) {
  const lines = [[]];
  const add = (text, tag) => text.split('\n').forEach((part, index) => {
    if (index) lines.push([]);
    if (part) lines[lines.length - 1].push(tag ? make(tag, '', part) : part);
  });
  for (const [text] of code.matchAll(/\/\*[^]*?(?:\*\/|(?![^]))|\/\/.*|^[ \t]*#.*|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?|\w+|[^\w"'\/#\n]+|[^]/gm)) {
    add(text, /^(?:\/[/*]|[ \t]*#)/.test(text) ? 'i' : WORDS.test(text) ? 'b' : null);
  }
  return lines;
}

function drawCode() {
  const marked = trace.language === 'c' ? markWords(trace.code.replace(/\n$/, '')) : null;
  byId('code').replaceChildren(...trace.code.replace(/\n$/, '').split('\n').map((text, index) => {
    const line = make('li', '', make('span', 'tag'), make('span', 'number', String(index + 1)), make('code', '', ...marked ? marked[index] : [text]));
    line.dataset.line = index + 1;
    line.addEventListener('click', () => chooseLine(index + 1));
    line.addEventListener('keydown', event => {
      if (asking && (event.key === 'Enter' || event.key === ' ')) {
        event.preventDefault();
        event.stopPropagation();
        chooseLine(index + 1);
      }
    });
    return line;
  }));
}

function markLine(number, className, tag) {
  const line = byId('code').children[number - 1];
  if (!line) return;
  line.classList.remove('waits');
  line.classList.add(className);
  line.firstChild.textContent = tag;
  return line;
}

function drawLines(step, previous) {
  const texts = trace.code.split('\n');
  const isChoosing = asking && questions.get(current).kind === 'line';
  const reply = isChoosing ? answers.get(current) : null;
  byId('code').parentElement.classList.toggle('asking', isChoosing && !(reply && reply.done));
  for (const line of byId('code').children) {
    line.className = '';
    line.firstChild.textContent = '';
    if (trace.language === 'sx') line.lastChild.textContent = texts[line.dataset.line - 1];
    line.toggleAttribute('tabindex', isChoosing);
    if (isChoosing) {
      line.tabIndex = 0;
      line.setAttribute('role', 'button');
    } else {
      line.removeAttribute('role');
    }
  }
  const ran = position(previous);
  const place = position(step);
  let shown = null;
  if (trace.language === 'c') for (const {line} of step.frames.slice(0, -1)) if (line) markLine(line, 'waits', 'waits');
  if (trace.language === 'sx') {
    if (place) {
      shown = markLine(place.line, 'word-line', 'next');
      const text = texts[place.line - 1];
      const end = place.end_line === place.line ? place.end_column - 1 : text.length;
      shown.lastChild.replaceChildren(text.slice(0, place.column - 1),
        make('mark', '', text.slice(place.column - 1, end)), text.slice(end));
    } else if (step.event === 'error' && ran) {
      shown = markLine(ran.line, 'failed', 'error');
    }
  } else if (step.event === 'error' || step.event === 'return') {
    shown = markLine(lineOf(step), step.event === 'error' ? 'failed' : 'ran', step.event === 'error' ? 'error' : 'ran');
  } else {
    if (ran) markLine(ran.line, 'ran', 'ran');
    if (place) {
      if (ran && ran.line === place.line) byId('code').children[place.line - 1].classList.remove('ran');
      shown = markLine(place.line, 'next', 'next');
    }
  }
  if (reply) {
    const right = questions.get(current).answer;
    for (const line of reply.tries) if (line !== right) markLine(line, 'wrong', 'no');
    if (reply.done) markLine(right, 'right', 'yes');
  }
  if (shown) {  // Scroll only the code panel, never the page
    const panel = byId('code').parentElement;
    const top = shown.offsetTop - byId('code').offsetTop;
    const height = shown.offsetHeight;
    const seen = Math.floor(panel.clientHeight / height);
    const space = byId('code').firstChild.offsetTop;
    const line = Math.round((top - space) / height);
    const first = (panel.scrollTop - space) / height;
    if (line < first + 2) panel.scrollTop = space + (line - 2) * height;
    else if (line + 3 > first + seen) panel.scrollTop = space + (line + 4 - seen) * height;
  }
}

function drawStory(step, previous) {
  const story = byId('story');
  const parts = [];
  const code = text => make('code', '', text);
  const before = (...children) => make('span', 'before', ...children);
  const place = position(step);
  const ran = position(previous);
  const frame = topFrame(step);
  story.className = 'story';
  if (step.event === 'error') {
    story.classList.add('failed');
    const line = trace.language === 'c' ? lineOf(step) : ran && ran.line;
    parts.push(line ? `Stopped at line ${line}. ` : 'Stopped. ', step.message);
  } else if (step.event === 'return') {
    if (trace.returns && !trace.returns[frame.function]) parts.push(code(functionLabel(frame.function)), ' is done.');
    else parts.push(code(functionLabel(frame.function)), ' returns ', code(showVariable(step, step.value, {type: trace.returns ? trace.returns[frame.function] || '' : ''})), '.');
    if (current === trace.steps.length - 1) parts.push(' The program ends.');
    if (step.leaks) parts.push(` It did not free the memory allocated in ${step.leaks.join(', ')}.`);
  } else if (step.event === 'end') {
    parts.push('The program ends.');
  } else if (step.event === 'word') {
    if (ran) parts.push(before(code(ran.text), ' ran. '));
    parts.push('Next: ', code(place.text));
  } else if (step.event === 'call') {
    parts.push(code(functionLabel(frame.function)), ' starts');
    const given = Object.entries(frame.variables);
    given.forEach(([name, value], index) => {
      const known = describeVariable(name, frame.function);
      parts.push(index ? ', ' : ' with ', code(`${known.name} = ${showVariable(step, value, known)}`));
    });
    parts.push('.');
  } else {
    if (ran && previous.event === 'line') parts.push(before('Ran ', code(ran.text), '. '));
    parts.push(place.kind === 'condition' ? `Next, line ${place.line} checks ` : `Next, line ${place.line}: `, code(place.text));
  }
  if (step.limit) parts.push(` Recording stopped here, after ${step.limit}.`);
  story.replaceChildren(...parts);
}

function accessOf(list, block, index) {
  return (list || []).some(([number, cell]) => number === block && cell === index);
}

function drawArray(step, block, names) {
  const items = content(step, block);
  const first = names[0];
  const {origin, place, name} = about(block);
  const title = make('h3', '', first ? first.label : trace.language === 'sx' ? 'list on the stack'
    : name || (origin === 'literal' ? 'string constant' : 'memory'));
  const others = [...new Set(names.slice(1).filter(entry => entry.functionName !== first.functionName || entry.label !== first.label)
    .map(entry => entry.functionName ? `${entry.label} in ${functionLabel(entry.functionName)}` : entry.label))];
  const details = [first && first.functionName ? `in ${functionLabel(first.functionName)}` : '', others.length ? `same array as ${others.join(', ')}` : '',
    place ? `allocated in ${place}` : ''];
  title.append(' ', make('small', '', details.filter(Boolean).join(', ')));
  const markers = markersOf(step, block, names);
  const isGrid = items.length > 0 && items.every(isReference);
  const notes = [isGone(step, block) ? origin === 'heap' ? 'This memory has been freed.' : 'This array is gone, as its function has returned.' : '',
    isLost(step, block) ? 'Nothing points to this memory any more.' : ''].filter(Boolean);
  const views = trace.language === 'c' ? diagramsOf(step, block, items, names, markers) : [];
  return make('div', isGone(step, block) ? 'array gone' : 'array', title, ...views, ...(isGrid ? drawGrid : drawCells)(step, block, items, markers).filter(Boolean),
    notes.length ? make('p', 'note bad', notes.join(' ')) : '');
}

/** Draws the tree and graph views of an array. */
function diagramsOf(step, block, items, names, markers) {
  const diagrams = [];
  for (const {kind, arguments: [array, other]} of trace.views) {
    if (kind === 'range' || !names.some(entry => entry.functionName === array[0] && entry.name === array[1])) continue;
    const frame = array[0] ? step.frames.filter(call => call.function === array[0]).pop() : topFrame(step);
    const value = other && frame ? valueIn(step, frame, other) : null;
    if (kind === 'tree' && typeof value === 'number') diagrams.push(drawTree(step, block, items.slice(0, Math.max(0, value)), markers.dimensions[0] || []));
    if (kind === 'graph' && items.every(isReference) && items.length <= NODES_IN_GRAPH) {
      diagrams.push(drawGraph(step, items, blockOf(value || null) !== null ? content(step, blockOf(value)) : [], markers));
    }
  }
  return diagrams.filter(Boolean);
}

/** Lists the names of the markers at a place, separated by commas. */
const markersAt = (places, index) => [...new Set(places.filter(place => place.index === index).map(place => place.label))].join(', ');

/** Draws an array as a binary tree: the children of cell i are the cells 2i + 1 and 2i + 2. */
function drawTree(step, block, items, places) {
  if (!items.length || items.length > CELLS_IN_TREE) return null;
  const depth = Math.floor(Math.log2(items.length)) + 1;
  const width = 2 ** (depth - 1) * 76;
  const boxes = items.map((_, index) => {
    const level = Math.floor(Math.log2(index + 1));
    const spacing = width / 2 ** level;
    const written = accessOf(step.writes, block, index);
    const read = accessOf(step.reads, block, index);
    return {x: (index + 1 - 2 ** level + .5) * spacing, y: 40 + level * 76, width: 56, label: showCell(step, block, index),
      detail: `cell ${index}`, above: markersAt(places, index), className: written ? 'set' : read ? 'used' : ''};
  });
  const text = boxes.map(box => `${box.detail}: ${box.label}${box.above ? ` (${box.above})` : ''}`).join(', ');
  return drawDiagram(`Tree. ${text}`, boxes, boxes.slice(1).map((box, index) => [boxes[Math.floor(index / 2)], box]),
    {width, height: depth * 76});
}

/** Draws a square matrix as a graph: an edge where a cell is not 0. The nodes are on a circle. */
function drawGraph(step, rows, visited, markers) {
  const count = rows.length;
  const links = rows.map(row => content(step, row.ref));
  if (links.some(row => row.length !== count)) return null;
  const radius = Math.max(90, count * 24);
  const middle = {x: radius + 60, y: radius + 48};
  const [fromPlaces = [], toPlaces = []] = markers.dimensions;
  const boxes = links.map((_, index) => {
    const angle = 2 * Math.PI * index / count - Math.PI / 2;
    const isVisited = numberOf(visited[index] === undefined ? null : visited[index]) > 0;
    const isHere = fromPlaces.some(place => place.index === index);
    return {x: middle.x + radius * Math.cos(angle), y: middle.y + radius * Math.sin(angle), width: 44, label: String(index),
      detail: isVisited ? '✓' : '', above: markersAt([...fromPlaces, ...toPlaces], index),
      className: isHere ? 'running' : isVisited ? 'done' : ''};
  });
  const lines = [];
  for (let from = 0; from < count; from++) {
    for (let to = 0; to < count; to++) {
      const isRead = accessOf(step.reads, rows[from].ref, to);
      const isEdge = numberOf(links[from][to]) !== 0;
      const isTwoWay = isEdge && numberOf(links[to][from]) !== 0;
      if (!(isEdge || isRead)) continue;
      if (isTwoWay && from > to && !isRead) continue;
      lines.push([boxes[from], boxes[to], isRead ? isEdge ? 'used' : 'missing' : '', isEdge && !isTwoWay && from !== to]);
    }
  }
  lines.sort((a, b) => a[2].length - b[2].length);  // The edge that was just read goes on top
  const edges = lines.filter(line => line[2] !== 'missing').map(([from, to]) => `${from.label} to ${to.label}`);
  const nodes = boxes.map(box => box.label + (box.detail ? ' visited' : '') + (box.above ? ` (${box.above})` : ''));
  return drawDiagram(`Graph. Nodes: ${nodes.join(', ')}. Edges: ${edges.join(', ')}`, boxes, lines,
    {width: 2 * middle.x, height: 2 * middle.y});
}

/** Lists the pointers that move through an array, with their positions. */
function pointersInto(step, block) {
  const found = [];
  const add = (variables, functionName) => {
    for (const [name, value] of Object.entries(variables || NOTHING)) {
      if (!isPointer(value) || value.to[0] !== block) continue;
      if (value.to[1] === 0 && !walkers.has(`${functionName}|${name}`)) continue;
      const {label} = labelOf(name, functionName);
      if (!found.some(marker => marker.label === label)) found.push({label, index: value.to[1], isPointer: true});
    }
  };
  for (const frame of [...step.frames].reverse()) add(frame.variables, frame.function);
  add(step.globals, '');
  return found;
}

/** Says which cells are left out of a picture, and which of them the last line used. */
function describeRest(step, block, count, shown) {
  if (count <= shown) return [];
  const used = [['read', step.reads], ['set', step.writes]].map(([word, accesses]) =>
    [word, (accesses || []).filter(([number, index]) => number === block && index >= shown).map(([, index]) => index)])
    .filter(([, indexes]) => indexes.length).map(([word, indexes]) => `Cell ${indexes[0]} was ${word}.`);
  return [`${count - shown} more cells are not shown.`, ...used];
}

function drawCells(step, block, allItems, markers) {
  const items = allItems.slice(0, CELLS_IN_ARRAY);
  const isText = about(block).type === 'c';
  const numbers = items.map(numberOf);
  const highest = Math.max(1, ...numbers);
  const last = allItems.length - 1;
  const withBars = byId('bars').checked && !isText && canHaveBars(items);
  const [low, high] = markers.range ? markers.range.map(marker => marker.index) : [0, last];
  const places = [...markers.dimensions[0] || [], ...pointersInto(step, block)];
  const cells = items.map((_, index) => {
    const written = accessOf(step.writes, block, index);
    const read = accessOf(step.reads, block, index);
    const cell = make('div', ['cell', written ? 'write' : read ? 'read' : '', index < low || index > high ? 'outside' : ''].join(' '));
    cell.append(make('div', 'access', written ? 'set' : read ? 'read' : ''));
    if (withBars) {
      const bar = make('div', 'bar');
      bar.style.height = `${Math.round(numbers[index] / highest * 120)}px`;
      cell.append(bar);
    }
    cell.append(make('div', 'value', showCell(step, block, index)), make('div', 'index', String(index)),
      make('div', 'markers', ...places.filter(marker => marker.index === index).map(marker => make('span', 'marker', marker.label))));
    return cell;
  });
  const notes = places.filter(marker => marker.index < 0 || marker.index > last)
    .map(marker => marker.isPointer ? `${marker.label} points just after the last cell.` : `${marker.label} = ${marker.index} is ${marker.index < 0 ? 'before the first' : 'after the last'} cell.`);
  if (markers.range) {
    const [from, to] = markers.range.map(marker => marker.label);
    if (low > high) notes.push(`${from} is above ${to}: no cells are left.`);
    else if (low > 0 || high < last) notes.push(`Dashed cells are outside ${from} to ${to}.`);
  }
  notes.push(...places.filter(marker => marker.index >= items.length && marker.index <= last).map(marker => `${marker.label} is at cell ${marker.index}.`),
    ...describeRest(step, block, allItems.length, items.length));
  return [make('div', 'cells', ...cells), notes.length ? make('p', 'note', notes.join(' ')) : null];
}

function canHaveBars(items) {
  return items.length > 1 && items.every(item => numberOf(item) !== null && numberOf(item) >= 0);
}

function drawGrid(step, block, rows, markers) {
  const [rowMarkers = [], columnMarkers = []] = markers.dimensions;
  const at = (list, index) => list.filter(marker => marker.index === index).map(marker => make('span', 'marker', marker.label));
  const full = Math.max(...rows.slice(0, LINES_IN_GRID).map(row => content(step, row.ref).length));
  const width = Math.min(full, LINES_IN_GRID);
  const head = make('tr', '', make('th', ''));
  for (let column = 0; column < width; column++) head.append(make('th', '', ...at(columnMarkers, column), ` ${column}`));
  const body = rows.slice(0, LINES_IN_GRID).map((row, index) => make('tr', '', make('th', '', ...at(rowMarkers, index), ` ${index}`),
    ...content(step, row.ref).slice(0, width).map((_, column) => {
      const written = accessOf(step.writes, row.ref, column);
      const read = accessOf(step.reads, row.ref, column);
      return make('td', written ? 'write' : read ? 'read' : '', showCell(step, row.ref, column),
        written || read ? make('small', '', written ? 'set' : 'read') : null);
    })));
  const isCut = rows.length > LINES_IN_GRID || full > width;
  return [make('table', 'grid', head, ...body),
    isCut ? make('p', 'note', `Only the first ${body.length} of ${rows.length} rows and ${width} of ${full} columns are shown.`) : null];
}

/** Lists the arrays to draw with their names: the named ones first, then other memory. */
function shownArrays(step) {
  const named = namedBlocks(step);
  if (trace.language === 'sx') return [...named].filter(([block]) => !isCode(content(step, block)));
  const inner = new Set();
  const pointed = new Set();
  for (const number of Object.keys(step.blocks)) {
    for (const cell of content(step, number)) {
      if (isReference(cell) && !about(number).isVariable) inner.add(cell.ref);
      if (isPointer(cell)) pointed.add(cell.to[0]);
    }
  }
  const variables = [...step.frames.flatMap(frame => Object.values(frame.variables)), ...Object.values(step.globals)];
  for (const value of variables) if (isPointer(value)) pointed.add(value.to[0]);
  const others = Object.keys(step.blocks).map(Number).filter(number => !named.has(number));
  return [...named, ...others.map(number => [number, []])].filter(([number, names]) => {
    const {struct, isVariable, origin} = about(number);
    return !struct && !isVariable && !inner.has(number) && (names.length || pointed.has(number) || origin === 'heap')
      && !Object.values(linked).some(({buckets}) => buckets === number);
  });
}

function drawArrays(step) {
  const shown = shownArrays(step).filter(([block]) => {
    const items = content(step, block);
    return items.length && !items.some(item => structOf(step, isReference(item) ? item : null) !== null);
  });
  byId('arrays').replaceChildren(...shown.map(([block, names]) => drawArray(step, block, names)));
  byId('arrays').hidden = !shown.length;
}

// Structs, lists and trees

/** Lists the variables that point to a struct or are it: those of the running call, and those of other functions. */
function namesOfStruct(step, number) {
  const running = topFrame(step);
  const names = [];
  const own = running ? Object.keys(running.variables).map(name => labelOf(name, running.function).label) : [];
  const add = (variables, functionName) => {
    for (const [name, value] of Object.entries(variables || NOTHING)) {
      if (structOf(step, value) !== number) continue;
      const {label} = labelOf(name, functionName);
      const isOther = running && functionName && functionName !== running.function;
      names.push(isOther && own.includes(label) ? `${label} in ${functionLabel(functionName)}` : label);
    }
  };
  if (running) add(running.variables, running.function);
  for (const frame of step.frames.slice(0, -1)) if (frame.function !== running.function) add(frame.variables, frame.function);
  add(step.globals, '');
  for (const other of Object.keys(step.blocks).map(Number)) {  // Pointers in other structs, such as queue.first
    if (!about(other).struct || about(other).struct === about(number).struct) continue;
    content(step, other).forEach((value, index) => {
      if (isPointer(value) && structOf(step, value) === number) names.push(memberOf(other, index).name);
    });
  }
  return [...new Set(names)].join(', ');
}

/** Tells whether a waiting call of the running function points to a struct, as on the way down a tree. */
function isOnPath(step, number) {
  const running = topFrame(step);
  return step.frames.slice(0, -1).some(frame => frame.function === running.function
    && Object.values(frame.variables).some(value => isPointer(value) && structOf(step, value) === number));
}

/**
 * Finds the structs that form lists or trees, and gives each struct a place that it keeps in
 * all steps. A new struct goes next to the one that it is connected to first: in a list before
 * the struct that follows it, in a tree to the left or right of its parent.
 */
function findLinked() {
  const found = Object.create(null);
  for (const [code, {members}] of Object.entries(trace.structs || NOTHING)) {
    const links = members.map((member, index) => member.isSelf ? index : -1).filter(index => index >= 0);
    if (!links.length) continue;
    const back = links.find(index => /^(prev|back|before)/i.test(members[index].name));
    const isTree = links.length > 1 && back === undefined;
    const forward = links.filter(index => index !== back);
    const order = [];
    const waiting = [];
    const rows = new Map();
    let buckets = null;
    for (const step of trace.steps) {
      const numbers = Object.keys(step.blocks).map(Number);
      const nodes = numbers.filter(number => about(number).struct === code);
      const next = (number, link) => structOf(step, content(step, number)[link]);
      for (const number of nodes) if (!order.includes(number) && !waiting.includes(number)) waiting.push(number);
      if (!order.length && waiting.length) order.push(waiting.shift());
      for (let hasMoved = true; hasMoved;) {
        hasMoved = false;
        for (const number of [...waiting]) {
          let place = -1;
          for (const link of forward) {
            const goesFirst = isTree && link === forward[0];
            const parent = nodes.find(other => order.includes(other) && next(other, link) === number);
            const child = next(number, link);
            if (parent !== undefined) place = order.indexOf(parent) + (goesFirst ? 0 : 1);
            else if (order.includes(child)) place = order.indexOf(child) + (goesFirst ? 1 : 0);
            if (place >= 0) break;
          }
          if (place < 0) continue;
          order.splice(place, 0, number);
          waiting.splice(waiting.indexOf(number), 1);
          hasMoved = true;
        }
        if (hasMoved) continue;
        // Two new structs can be connected to each other first, as in the second list of a hash table
        const first = waiting.find(number => waiting.some(other => other !== number
          && forward.some(link => next(number, link) === other || next(other, link) === number)));
        if (first === undefined) continue;
        order.push(first);
        waiting.splice(waiting.indexOf(first), 1);
        hasMoved = true;
      }
      if (isTree) continue;
      const table = numbers.find(number => about(number).type === 'p' && !about(number).isVariable && !about(number).struct
        && content(step, number).some(cell => isPointer(cell) && nodes.includes(structOf(step, cell))));
      if (buckets === null && table !== undefined) buckets = table;
      if (buckets === null || !(buckets in step.blocks)) continue;
      content(step, buckets).forEach((cell, row) => {
        const seen = new Set();
        for (let node = structOf(step, cell); node !== null && !seen.has(node); node = next(node, forward[0])) {
          seen.add(node);
          if (!rows.has(node)) rows.set(node, row);
        }
      });
    }
    order.push(...waiting);
    if (order.length <= NODES_IN_LINKED) found[code] = {links: forward, back, isTree, order, rows, buckets};
  }
  return found;
}

function drawLinked(step) {
  const panels = [];
  for (const [code, {links, back, isTree, order, rows, buckets}] of Object.entries(linked)) {
    const nodes = order.filter(number => number in step.blocks);
    const table = buckets !== null && buckets in step.blocks ? buckets : null;
    if (!nodes.length && table === null) continue;
    const {name, members} = trace.structs[code];
    const next = (number, link) => structOf(step, content(step, number)[link]);
    const widest = Math.max(...trace.steps.filter(other => nodes.some(number => number in other.blocks)).slice(0, 1)
      .concat(step).flatMap(other => nodes.filter(number => number in other.blocks).map(number => nodeLabel(other, number).length)), 5);
    const width = Math.max(56, widest * 8.6 + 16);
    const gap = isTree ? 8 : 40;
    // The place in the order never changes, so a struct stays where it is while its pointers move
    const rowOf = number => table === null ? 0 : rows.has(number) ? rows.get(number) : content(step, table).length;
    const depths = new Map();
    if (isTree) {
      const children = new Set(nodes.flatMap(number => links.map(link => next(number, link))));
      const visit = (number, depth) => {
        if (number === null || depths.has(number) || !nodes.includes(number)) return;
        depths.set(number, depth);
        links.forEach(link => visit(next(number, link), depth + 1));
      };
      nodes.filter(number => !children.has(number)).forEach(number => visit(number, 0));
      nodes.forEach(number => visit(number, 0));  // Structs in a circle
    }
    const left = table === null ? 0 : 100;
    const here = Object.values(topFrame(step).variables).map(value => structOf(step, value));
    const isHere = number => here.includes(number);
    // The memory from malloc is lost, and the struct is the only cell in it
    const isUnreachable = number => (step.lost || []).some(block => content(step, block).some(cell => isReference(cell) && cell.ref === number));
    const boxes = new Map(nodes.map(number => {
      const row = isTree ? depths.get(number) : rowOf(number);
      const column = isTree || table === null ? order.indexOf(number) : order.filter(other => rowOf(other) === row).indexOf(number);
      const cells = content(step, number);
      const state = links.map(link => cells[link] === null ? isTree ? '?' : `${members[link].name}?` : isTree || cells[link] !== 0 ? '' : 'NULL').filter(Boolean).join(' ');
      const has = accesses => (accesses || []).some(([block]) => block === number);
      const names = namesOfStruct(step, number);
      return [number, {x: left + 8 + width / 2 + column * (width + gap), y: 44 + row * 84, width, label: nodeLabel(step, number) || '·',
        detail: isGone(step, number) ? 'freed' : isUnreachable(number) ? 'lost' : state, above: names,
        className: isGone(step, number) ? 'gone' : has(step.writes) ? 'set' : isUnreachable(number) ? 'lost' : has(step.reads) ? 'used'
          : isHere(number) ? 'here' : isTree && isOnPath(step, number) ? 'waiting' : ''}];
    }));
    const lines = [];
    const connect = (from, to, className, shift) => {
      const [a, b] = [boxes.get(from), boxes.get(to)];
      if (!a || !b) return;
      const between = nodes.some(number => boxes.get(number).y === a.y && (boxes.get(number).x - a.x) * (boxes.get(number).x - b.x) < 0);
      lines.push([a, b, className, true, {bend: !isTree && a.y === b.y && between ? 30 : 0, shift}]);
    };
    for (const number of nodes) {
      const isOld = isGone(step, number) ? 'back' : '';
      links.forEach(link => connect(number, next(number, link), isOld, back === undefined ? 0 : -7));
      if (back !== undefined) connect(number, next(number, back), 'back', 7);
    }
    const all = [...boxes.values()];
    if (table !== null) {
      content(step, table).forEach((cell, index) => {
        const box = {x: 36, y: 44 + index * 84, width: 56, label: `[${index}]`, detail: cell === 0 ? 'NULL' : cell === null ? '?' : '',
          className: accessOf(step.writes, table, index) ? 'set' : accessOf(step.reads, table, index) ? 'used' : ''};
        all.push(box);
        const target = boxes.get(structOf(step, cell));
        if (target) lines.push([box, target, '', true, {}]);
      });
    }
    const text = nodes.map(number => {
      const box = boxes.get(number);
      const targets = links.map(link => next(number, link)).filter(target => boxes.has(target)).map(target => boxes.get(target).label);
      return `${box.label}${box.above ? ` (${box.above})` : ''}${box.detail ? ` ${box.detail}` : ''}${targets.length ? ` to ${targets.join(' and ')}` : ''}`;
    }).join(', ');
    const size = {width: Math.max(...all.map(box => box.x + box.width / 2)) + 12, height: Math.max(...all.map(box => box.y)) + (isTree ? 28 : 48)};
    const tableNames = table === null ? [] : namedBlocks(step).get(table) || [];
    panels.push(make('div', 'array', make('h3', '', tableNames.length ? tableNames[0].label : name, ' ', make('small', '', isTree ? 'tree' : 'list')),
      drawDiagram(`${isTree ? 'Tree' : 'List'}. ${text}`, all, lines, size),
      nodes.some(isUnreachable) ? make('p', 'note bad', 'Lost: no variable leads to this memory any more, so the program cannot free it.') : ''));
  }
  return panels;
}

/** Draws other structs as tables, with a row for each struct and a column for each member. */
function drawTables(step) {
  const names = namedBlocks(step);
  const tables = [];
  const inArrays = new Set();
  for (const number of Object.keys(step.blocks).map(Number)) {
    const items = content(step, number);
    if (about(number).struct || about(number).isVariable || !items.length || !items.every(item => structOf(step, isReference(item) ? item : null) !== null)) continue;
    items.forEach(item => inArrays.add(item.ref));
    tables.push([number, items.map(item => item.ref)]);
  }
  for (const number of Object.keys(step.blocks).map(Number)) {
    const isMember = Object.keys(step.blocks).some(other => about(other).struct && content(step, other).some(cell => isReference(cell) && cell.ref === number));
    if (about(number).struct && !inArrays.has(number) && !isMember) tables.push([number, [number]]);
  }
  return tables.filter(([, rows]) => !(about(rows[0]).struct in linked)).map(([number, rows]) => {
    const {name, members} = trace.structs[about(rows[0]).struct];
    const own = names.get(number) || [];
    const isArray = number !== rows[0] && rows.length > 1;
    const title = own.length ? own[0].label : about(number).name || 'memory';
    const place = about(number).place;
    const notes = [isGone(step, number) ? 'This memory is gone.' : '', isLost(step, number) ? 'Nothing points to this memory any more.' : ''].filter(Boolean);
    if (rows.length > LINES_IN_GRID) notes.push(`${rows.length - LINES_IN_GRID} more rows are not shown.`);
    const body = rows.slice(0, LINES_IN_GRID).map((row, index) => {
      const pointers = isArray ? pointersInto(step, number).filter(pointer => pointer.index === index) : [];
      return make('tr', '', make('th', '', ...pointers.map(pointer => make('span', 'marker', pointer.label)), isArray ? ` ${index}` : ''),
        ...members.map((_, member) => {
          const written = accessOf(step.writes, row, member);
          const read = accessOf(step.reads, row, member);
          return make('td', written ? 'write' : read ? 'read' : '', showCell(step, row, member),
            written || read ? make('small', '', written ? 'set' : 'read') : null);
        }));
    });
    return make('div', isGone(step, number) ? 'array gone' : 'array', make('h3', '', title, ' ', make('small', '', name + (place ? `, allocated in ${place}` : ''))),
      make('table', 'grid', make('tr', '', make('th', ''), ...members.map(member => make('th', '', member.name))), ...body),
      notes.length ? make('p', isGone(step, number) || isLost(step, number) ? 'note bad' : 'note', notes.join(' ')) : '');
  });
}

/** Draws the pointers to single variables as arrows, from left to right. */
function drawPointers(step) {
  const boxes = new Map();
  const lines = [];
  const variables = [];
  const collect = (values, own, functionName, key) => {
    for (const [name, value] of Object.entries(values || NOTHING)) {
      const box = (own || NOTHING)[name];
      variables.push({key: box === undefined ? `${key}|${name}` : box, value, functionName, known: describeVariable(name, functionName)});
    }
  };
  step.frames.forEach((frame, depth) => collect(frame.variables, frame.boxes, frame.function, depth));
  collect(step.globals, step.global_boxes, '', 'global');
  const isTarget = value => isPointer(value) && about(value.to[0]).isVariable && structOf(step, value) === null;
  const find = key => variables.find(variable => variable.key === key);
  const add = (key, column) => {
    const box = boxes.get(key);
    if (box) {
      box.column = Math.max(box.column, column);
      return box;
    }
    const variable = find(key);
    const value = variable ? variable.value : content(step, key)[0];
    const label = variable ? variable.known.name : about(key).name;
    const isWritten = typeof key === 'number' && accessOf(step.writes, key, 0);
    const isRead = typeof key === 'number' && accessOf(step.reads, key, 0);
    const created = {column, label: isTarget(value) ? label : `${label} = ${variable ? showVariable(step, value, variable.known) : show(value, step)}`,
      detail: typeof key === 'number' && isGone(step, key) ? 'gone' : variable && variable.functionName ? `in ${functionLabel(variable.functionName)}` : '',
      className: typeof key === 'number' && isGone(step, key) ? 'gone' : isWritten ? 'set' : isRead ? 'used' : ''};
    boxes.set(key, created);
    if (isTarget(value)) lines.push([created, add(value.to[0], column + 1), '', true, {}]);
    return created;
  };
  for (const {key, value} of variables) if (isTarget(value)) add(key, 0);
  if (!lines.length) return [];
  for (let round = 0; round < 3; round++) for (const [from, to] of lines) to.column = Math.max(to.column, from.column + 1);
  const all = [...boxes.values()];
  const width = Math.max(70, ...all.map(box => Math.max(box.label.length * 8.6, box.detail.length * 7.4) + 16));
  const counts = [];
  for (const box of all) {
    counts[box.column] = (counts[box.column] || 0) + 1;
    Object.assign(box, {width, x: 4 + width / 2 + box.column * (width + 70), y: 24 + (counts[box.column] - 1) * 56});
  }
  const text = lines.map(([from, to]) => `${from.label} to ${to.label}`).join(', ');
  return [make('div', 'array', make('h3', '', 'Pointers'), drawDiagram(`Pointers. ${text}`, all, lines,
    {width: counts.length * (width + 70) - 60, height: Math.max(...counts.filter(Boolean)) * 56 - 6}))];
}

function drawStructs(step) {
  const panel = byId('structs');
  const parts = trace.language !== 'c' ? [] : [...isShown('pointers') ? drawPointers(step) : [],
    ...isShown('structs') ? [...drawLinked(step), ...drawTables(step)] : []];
  panel.replaceChildren(...parts);
  panel.hidden = !parts.length;
}

function drawVariables(variables, functionName, step, before, previous) {
  const names = Object.keys(variables);
  return make('dl', 'variables', ...names.map((name, index) => {
    const known = describeVariable(name, functionName);
    const isHidden = names.slice(index + 1).some(other => describeVariable(other, functionName).name === known.name);
    const text = showVariable(step, variables[name], known);
    const old = before && name in before ? showVariable(previous, before[name], known) : null;
    const isChanged = previous && text !== old;
    const entry = make('div', isChanged ? 'changed' : '', make('dt', '', known.name + (isHidden ? ' (outer)' : '')),
      make('dd', /freed|gone/.test(text) && isPointer(variables[name]) ? 'bad' : '',
        isChanged && old !== null && old !== '?' && old.length <= OLD_VALUE ? make('s', '', old) : null, text));
    if (known.type) entry.title = known.type;
    return entry;
  }));
}

function drawFrames(step, previous) {
  const panels = [];
  if (step.globals && Object.keys(step.globals).length) {
    panels.push(make('div', 'frame', step.frames.length ? make('h3', '', make('small', '', 'Global variables')) : null,
      drawVariables(step.globals, '', step, previous && previous.globals, previous)));
  }
  const calls = step.frames.map((frame, depth) => {
    const isCurrent = depth === step.frames.length - 1;
    const before = previous && previous.frames[depth] && previous.frames[depth].function === frame.function
      ? previous.frames[depth].variables : NOTHING;
    const note = isCurrent ? 'running' : frame.line ? `waiting at line ${frame.line}` : 'waiting';
    return make('div', isCurrent ? 'frame current' : 'frame', make('h3', '', functionLabel(frame.function), ' ', make('small', '', note)),
      drawVariables(frame.variables, frame.function, step, before, previous));
  }).reverse();
  if (OPTIONS.isImage && calls.length > CALLS_IN_IMAGE) {
    calls.splice(CALLS_IN_IMAGE - 1, calls.length - CALLS_IN_IMAGE, make('p', 'frame note', `${calls.length - CALLS_IN_IMAGE} more calls`));
  }
  byId('frames').replaceChildren(...(calls.length || panels.length ? [make('h2', '', calls.length ? 'Calls and variables' : 'Variables')] : []),
    ...calls, ...panels);
}

/**
 * Draws boxes connected by lines. A box has x and y of its centre, a label, a class, and optional
 * texts inside (detail) and above it. A line has two boxes, a class, whether it is an arrow, and
 * for arrows whether it bends below other boxes and how far it is moved down.
 */
function drawDiagram(description, boxes, lines, size) {
  const svg = (tag, attributes, ...children) => {
    const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    element.append(...children);
    return element;
  };
  const arrowHead = (x, y, dx, dy, className) => {
    const corners = [[x, y], [x - dx * 11 - dy * 5, y - dy * 11 + dx * 5], [x - dx * 11 + dy * 5, y - dy * 11 - dx * 5]];
    return svg('polygon', {points: corners.map(corner => corner.join(',')).join(' '), class: className});
  };
  return make('div', 'diagram', svg('svg', {width: size.width, height: size.height, role: 'img', 'aria-label': description},
    ...lines.flatMap(([from, to, className = '', isArrow, {bend = 0, shift = 0} = {}]) => {
      if (from === to) {  // A loop at the side of the box
        const [x, y] = [from.x + from.width / 2, from.y];
        return [svg('path', {d: `M ${x - 4} ${y - 10} C ${x + 34} ${y - 26}, ${x + 34} ${y + 26}, ${x - 4} ${y + 10}`, class: className})];
      }
      if (!isArrow) return [svg('line', {x1: from.x, y1: from.y, x2: to.x, y2: to.y, class: className})];
      if (bend) {  // Below the boxes in between
        const [x, y] = [from.x + Math.sign(to.x - from.x) * 12, from.y + 20];
        const [endX, endY] = [to.x - Math.sign(to.x - from.x) * 12, to.y + 23];
        const depth = Math.min(bend, 14 + Math.abs(endX - x) / 20);
        return [svg('path', {d: `M ${x} ${y} C ${x} ${y + depth}, ${endX} ${endY + depth}, ${endX} ${endY + 8}`, class: className}),
          arrowHead(endX, endY, 0, -1, className)];
      }
      const length = Math.hypot(to.x - from.x, to.y - from.y);
      const [dx, dy] = [(to.x - from.x) / length, (to.y - from.y) / length];
      const edge = box => Math.min((box.width / 2 + 3) / Math.max(Math.abs(dx), 1e-9), 23 / Math.max(Math.abs(dy), 1e-9));
      const [x, y] = [to.x - dx * edge(to), to.y + shift - dy * edge(to)];  // Just outside the box
      return [svg('line', {x1: from.x + dx * edge(from), y1: from.y + shift + dy * edge(from), x2: x - dx * 8, y2: y - dy * 8, class: className}),
        arrowHead(x, y, dx, dy, className)];
    }),
    ...boxes.map(box => svg('g', {class: box.className},
      svg('rect', {x: box.x - box.width / 2, y: box.y - 20, width: box.width, height: 40}),
      svg('text', {x: box.x, y: box.y + (box.detail ? -3 : 5)}, box.label),
      ...(box.detail ? [svg('text', {x: box.x, y: box.y + 13, class: 'detail'}, box.detail)] : []))),
    ...boxes.filter(box => box.above).map(box => svg('text', {x: box.x, y: box.y - 28, class: 'above'}, box.above))));
}

/**
 * Lists the calls of recursive functions, with their places in the finished tree. So a call
 * keeps its place while the tree grows. Returns no calls if none calls itself more than once.
 */
function findCalls() {
  const calls = [];
  const open = [];
  const recursive = new Set();
  trace.steps.forEach((step, index) => {
    if (step.event === 'call') {
      const frame = topFrame(step);
      if (open.some(call => call.name === frame.function)) recursive.add(frame.function);
      const given = Object.entries(frame.variables).map(([name, value]) => {
        if (!isPointer(value)) return value === null || isReference(value) ? null : showVariable(step, value, describeVariable(name, frame.function));
        const target = structOf(step, value);
        return target === null ? null : nodeLabel(step, target);
      }).filter(text => text !== null);
      const call = {name: frame.function, start: index, end: Infinity, value: null, parent: open[open.length - 1], children: [],
        label: `${functionLabel(frame.function)}(${given.join(', ')})`};
      open.push(call);
      calls.push(call);
    } else if (step.event === 'return') {
      const call = open.pop();
      call.end = index;
      if (trace.returns[call.name]) call.value = showVariable(step, step.value, {type: trace.returns[call.name]});
    }
  });
  const shown = calls.filter(call => recursive.has(call.name));
  for (const call of shown) {
    while (call.parent && !recursive.has(call.parent.name)) call.parent = call.parent.parent;
    if (call.parent) call.parent.children.push(call);
  }
  if (!shown.some(call => call.children.length > 1)) return [];
  if (shown.length > CALLS_IN_TREE) return [];
  let right = 0;
  const place = (call, depth) => {
    call.width = Math.max(call.label.length, (call.value || '').length + 2) * 8.6 + 16;
    call.y = 24 + depth * 64;
    call.children.forEach(child => place(child, depth + 1));
    if (call.children.length) {
      call.x = (call.children[0].x + call.children[call.children.length - 1].x) / 2;
    } else {
      call.x = right + call.width / 2 + 4;
    }
    right = Math.max(right, call.x + call.width / 2 + 8);
  };
  shown.filter(call => !call.parent).forEach(call => place(call, 0));
  return shown;
}

function drawCalls() {
  const started = tree.filter(call => call.start <= current);
  const panel = byId('calls');
  panel.hidden = !started.length;
  panel.replaceChildren();
  if (!started.length) return;
  const isOpen = call => current <= call.end;
  const running = started.filter(isOpen).pop();
  const boxes = started.map(call => ({...call, detail: !isOpen(call) || current === call.end ? call.value === null ? 'done' : `= ${call.value}` : '',
    className: call === running ? 'running' : isOpen(call) ? 'waiting' : 'done'}));
  const text = boxes.map(box => `${box.label} ${box.className} ${box.detail}`.trim()).join(', ');
  panel.replaceChildren(make('h2', '', 'Call tree'), drawDiagram(text, boxes,
    started.filter(call => call.parent).map(call => [call.parent, call]),
    {width: Math.ceil(Math.max(...tree.map(call => call.x + call.width / 2)) + 4), height: Math.max(...tree.map(call => call.y)) + 24}),
  make('p', 'note', 'Filled: running. Thick border: waiting for a call. Pale: done.'));
}

function drawStack(step) {
  const panel = byId('stack');
  panel.hidden = trace.language !== 'sx';
  if (panel.hidden) return;
  const items = [];
  for (const stack of [...step.stacks].reverse()) {
    [...stack].reverse().forEach((value, index) => {
      items.push(make('li', index === 0 && items.length ? 'boundary' : '', show(value, step)));
    });
  }
  panel.replaceChildren(make('h2', '', 'Stack, top first'),
    items.length ? make('ul', 'values', ...items) : make('p', 'note', 'Empty'));
}

function drawOutput(step) {
  let before = trace.steps.slice(0, current).map(other => other.printed || '').join('');
  let printed = step.printed || '';
  const panel = byId('output');
  panel.hidden = !before && !printed;
  if (OPTIONS.isImage) {
    const shorten = text => text.split('\n').slice(-OUTPUT_IN_IMAGE.lines).join('\n').slice(-OUTPUT_IN_IMAGE.characters);
    const all = before + printed;
    printed = shorten(printed);
    before = shorten(all).slice(0, -printed.length || undefined);
    if (before.length + printed.length < all.length) before = `… (the start is left out)\n${before}`;
  }
  panel.replaceChildren(make('h2', '', 'Output'), make('pre', '', before, printed ? make('span', 'new', printed) : null));
}

function drawCount() {
  let reads = 0;
  let writes = 0;
  for (const step of trace.steps.slice(0, current + 1)) {
    reads += (step.reads || []).filter(([block]) => !about(block).isVariable).length;
    writes += (step.writes || []).filter(([block]) => !about(block).isVariable).length;
  }
  const accesses = reads || writes ? ` · cells read ${reads}, set ${writes}` : '';
  const open = learning ? [...questions.keys()].filter(index => !(answers.get(index) || {}).done).length : 0;
  byId('count').replaceChildren(open ? make('span', 'open', `${open} ${open === 1 ? 'question' : 'questions'} left · `) : '',
    `Step ${current + 1} of ${trace.steps.length}${accesses}`);
}

/**
 * Draws the run as a map: a mark for each step, from left to right, at the height of its line. Only lines
 * that run have a height, so loops and calls have clear shapes. In Learn mode the marks after the
 * current step are hidden, as they would give the answers away.
 */
function drawMap() {
  const lines = trace.steps.map(lineOf);
  const used = [...new Set(lines)].filter(line => line).sort((a, b) => a - b);
  const mark = (line, index) => line ? `M${index + .06} ${used.indexOf(line) + .1}h.88v.8h-.88z` : '';
  const draw = (tag, attributes, ...children) => {
    const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    element.append(...children);
    return element;
  };
  const marks = lines.map(mark).join('');
  const height = Math.max(used.length, 1);
  // The inner svgs cut out the marks up to the current step, and the mark of that step
  const svg = draw('svg', {viewBox: `0 0 ${lines.length} ${height}`, preserveAspectRatio: 'none', 'aria-hidden': 'true'},
    draw('path', {d: marks, class: 'later'}), draw('svg', {id: 'mapDone', height}, draw('path', {d: marks})), draw('svg', {id: 'mapStep', height, width: 1}, draw('path', {d: marks, class: 'step'})));
  byId('mapSteps').replaceChildren(svg);
  byId('map').style.setProperty('--steps', lines.length);
}

function drawPlace() {
  const count = trace.steps.length;
  byId('map').style.setProperty('--at', current);
  byId('mapDone').setAttribute('width', current);
  byId('mapStep').setAttribute('x', current);
  byId('mapStep').setAttribute('viewBox', `${current} 0 1 ${byId('mapStep').getAttribute('height')}`);
  const slider = byId('slider');
  slider.value = current;
  const line = lineOf(trace.steps[current]);
  slider.setAttribute('aria-valuetext', `Step ${current + 1} of ${count}${line ? `, line ${line}` : ''}`);
  byId('mapMarks').replaceChildren(...!learning ? [] : [...questions].map(([index, {answer: right}]) => {
    const reply = answers.get(index);
    const mark = make('span', `mapMark${reply && reply.done ? reply.tries[0] === right ? ' right' : ' wrong' : ''}`);
    mark.style.left = `${(index + .5) / count * 100}%`;
    return mark;
  }));
}

function draw() {
  const step = trace.steps[current];
  const previous = trace.steps[current - 1];
  drawLines(step, previous);
  drawStory(step, previous);
  drawQuestion();
  drawArrays(step);
  drawStructs(step);
  drawCalls();
  drawStack(step);
  drawFrames(step, previous);
  drawOutput(step);
  drawCount();
  if (OPTIONS.isImage) drawImageParts();
  drawPlace();
  byId('back').disabled = byId('first').disabled = current === 0;
  byId('next').disabled = current === trace.steps.length - 1;
  byId('play').textContent = timer ? 'Pause' : 'Play';
}

// Prediction questions

/**
 * Picks the steps to ask about: a condition the first time and when it goes another way than
 * before, and a line that changes one number in an array.
 */
function findQuestions() {
  const found = new Map();
  const history = new Map();
  trace.steps.forEach((step, index) => {
    const place = position(step);
    const nextStep = trace.steps[index + 1];
    if (trace.language !== 'c' || step.event !== 'line' || !nextStep) return;
    const known = history.get(step.step) || {count: 0, line: null};
    history.set(step.step, known);
    if (place.kind !== 'condition') {
      const cell = changedCell(step, nextStep);
      if (cell && known.count < QUESTIONS_PER_CELL_LINE) {
        found.set(index, cell);
        known.count++;
      }
      return;
    }
    const following = position(nextStep);
    if (!following || following.line === place.line) return;
    if (known.line !== following.line && known.count < QUESTIONS_PER_CONDITION) {
      found.set(index, {kind: 'line', answer: following.line});
      known.count++;
    }
    known.line = following.line;
  });
  return found;
}

/** Returns the question about the cell that a step changes, if it is exactly one whole number. */
function changedCell(step, nextStep) {
  if (!nextStep.writes || nextStep.writes.length !== 1 || nextStep.frames.length !== step.frames.length) return null;
  const [block, index] = nextStep.writes[0];
  const before = content(step, block);
  const after = content(nextStep, block);
  if (!before || !after || typeof after[index] !== 'number' || before[index] === after[index]) return null;
  if (about(block).struct ? memberOf(block, index).type.endsWith('*') : about(block).type === 'p') return null;
  const name = cellName(step, block, index);
  return name && {kind: 'cell', answer: after[index], name};
}

/** Returns the C name of a cell, such as a[2] or p->items[1], or null for text and memory without a name. */
function cellName(step, number, index) {
  const {type, isVariable, name} = about(number);
  if (isVariable) return name;
  if (type === 'c') return null;
  const path = blockPath(step, number, namedBlocks(step));
  return path && path + placeIn(number, index, path);
}

/** Returns the C expression for a block, or null. An arrow at the end means that it is a struct behind a pointer. */
function blockPath(step, number, named) {
  const [first] = named.get(number) || [];
  if (first) return first.label;
  for (const other of Object.keys(step.blocks).map(Number)) {
    const cells = content(step, other);
    const index = cells.findIndex(cell => isReference(cell) && cell.ref === number);
    if (index < 0) continue;
    if (about(other).isVariable) return about(other).name;
    const path = blockPath(step, other, named);
    if (!path) return null;
    return about(other).origin === 'heap' && !about(other).struct && cells.length === 1 ? `${path}->` : path + placeIn(other, index, path);
  }
  return null;
}

function placeIn(number, index, path) {
  if (!about(number).struct) return `[${index}]`;
  return (path.endsWith('->') ? '' : '.') + memberOf(number, index).name;
}

const mustAsk = () => learning && questions.has(current) && !(answers.get(current) || {}).done;

function chooseLine(line) {
  if (asking && questions.get(current).kind === 'line') answer(line);
}

function answer(value) {
  const reply = answers.get(current) || {tries: [], done: false};
  if (reply.done || reply.tries.includes(value)) return;
  reply.tries.push(value);
  reply.done = value === questions.get(current).answer || reply.tries.length >= 2;
  answers.set(current, reply);
  draw();
  if (reply.done) byId('question').querySelector('button').focus();
  else if (questions.get(current).kind === 'cell') byId('question').querySelector('input').focus();
}

/** Lists the values that decide the condition of the current step. */
function valuesInCondition() {
  const step = trace.steps[current];
  const following = trace.steps[current + 1];
  const text = position(step).text;
  const frame = topFrame(step);
  const values = [];
  for (const [name, value] of Object.entries(merge(step.globals, frame.variables))) {
    const known = describeVariable(name, frame.function);
    if (!isReference(value) && new RegExp(`\\b${known.name}\\b`).test(text)) values.push(`${known.name} = ${showVariable(step, value, known)}`);
  }
  if (following.event === 'line') {
    for (const [block, index] of following.reads || []) {
      const isShown = block in step.blocks;
      const name = isShown && (about(block).type === 'c' && about(block).name ? `${about(block).name}[${index}]` : cellName(step, block, index));
      if (name) values.push(`${name} = ${showCell(step, block, index)}`);
    }
  }
  return [...new Set(values)];
}

function drawQuestion() {
  const panel = byId('question');
  panel.hidden = !asking;
  document.body.classList.toggle('answering', asking);  // The question takes the place of the sentence about the step
  if (!asking) return;
  const reply = answers.get(current) || {tries: [], done: false};
  const {kind, answer: right, name} = questions.get(current);
  const text = make('code', '', position(trace.steps[current]).text);
  const parts = [];
  if (!reply.done && kind === 'line') {
    parts.push(make('p', '', make('strong', '', 'Which line runs next?'), ' The program is about to check ', text, '. Choose a line in the code.'));
    if (reply.tries.length) parts.push(make('p', 'wrong', `Not line ${reply.tries[0]}. Look at the values and try once more.`));
  } else if (!reply.done) {
    const input = make('input');
    input.inputMode = 'numeric';
    input.setAttribute('aria-label', `New value of ${name}`);
    const check = make('button', 'main', 'Check');
    const form = make('form', 'actions', input, check);
    form.addEventListener('submit', event => {
      event.preventDefault();
      const value = input.value.trim();
      if (/^[-+]?\d+$/.test(value)) answer(Number(value));
      else input.focus();
    });
    parts.push(make('p', '', make('strong', '', 'What will ', make('code', '', name), ' hold?'), ' The program is about to run ', text, '.'), form);
    if (reply.tries.length) parts.push(make('p', 'wrong', `Not ${reply.tries[0]}. Look at the values and try once more.`));
  } else {
    const isRight = reply.tries[reply.tries.length - 1] === right;
    const values = valuesInCondition();
    const result = kind === 'line' ? `line ${right}` : `${right}`;
    parts.push(make('p', isRight ? '' : 'wrong', make('strong', '', isRight ? `Yes, ${result}.` : `It is ${result}.`)));
    if (values.length) parts.push(make('p', '', kind === 'line' ? 'The program checks ' : 'The program runs ', text, ' with ', make('code', '', values.join(', ')), '.'));
  }
  const button = make('button', reply.done ? 'main' : '', reply.done ? 'Continue' : 'Skip');
  button.type = 'button';
  button.addEventListener('click', () => go(current + 1));
  const form = parts.find(part => part.tagName === 'FORM');
  if (form) form.append(button);
  else parts.push(make('div', 'actions', button));
  const done = [...answers.entries()].filter(([, entry]) => entry.done);
  if (done.length) {
    const first = done.filter(([index, entry]) => entry.tries[0] === questions.get(index).answer).length;
    parts.push(make('p', 'note', `Right first time: ${first} of ${done.length}`));
  }
  panel.replaceChildren(...parts);
}

// Moving

function go(target) {
  const from = current;
  current = Math.max(0, Math.min(trace.steps.length - 1, target));
  asking = false;
  if (current === trace.steps.length - 1) stop();
  const isMoving = Math.abs(current - from) === 1 && canMove();
  document.body.classList.toggle('moving', isMoving);
  const places = isMoving ? findPlaces() : null;
  draw();
  if (isMoving) move(places);
}

const wantsLessMotion = matchMedia('(prefers-reduced-motion: reduce)');
const canMove = () => !OPTIONS.isImage && !wantsLessMotion.matches && !document.hidden;

/** Returns where the things are that can move from one step to the next: the next line, and the markers of arrays. */
function findPlaces() {
  const next = byId('code').querySelector('.next');
  const markers = new Map();
  byId('arrays').querySelectorAll('.array').forEach((array, index) => {
    for (const marker of array.querySelectorAll('.marker')) {
      const key = `${index} ${marker.textContent}`;
      if (!markers.has(key)) markers.set(key, [marker, marker.getBoundingClientRect().left + array.lastChild.scrollLeft]);
    }
  });
  return {top: next ? next.offsetTop : null, markers};
}

/** Lets things glide from their old places. The page is already complete, so this can be left out or stopped at any time. */
function move(old) {
  const {top, markers} = findPlaces();
  const timing = {duration: 170, easing: 'cubic-bezier(.2, .7, .3, 1)'};
  if (top !== null && old.top !== null && top !== old.top) {
    const line = byId('code').querySelector('.next');
    const [height, distance] = [line.offsetHeight, old.top - top];
    line.animate([{transform: `translateY(${Math.min(distance, 0)}px) scaleY(${Math.abs(distance) / height + 1})`}, {transform: 'none'}], {...timing, pseudoElement: '::before'});
  }
  for (const [key, [marker, left]] of markers) {
    const distance = old.markers.has(key) ? old.markers.get(key)[1] - left : 0;
    if (distance) marker.animate([{transform: `translateX(${distance}px)`}, {transform: 'none'}], timing);
  }
  for (const value of document.querySelectorAll('.write .value, .changed dd')) {
    value.animate([{transform: 'translateY(-7px)'}, {transform: 'none'}], timing);
  }
}

/** Returns how far this page has to scroll down to the picture. scrollIntoView would also move a page around this one. */
function findPicture() {
  const picture = document.querySelector('.picture');
  return picture.getBoundingClientRect().top - parseFloat(getComputedStyle(picture).scrollMarginTop);
}

/**
 * Scrolls down to the sentence about the step if it is still below, as after reading the text of a lesson.
 * A reader who went further down, to the variables or the output, stays there.
 */
function showWork() {
  if (asking || OPTIONS.isImage) return;
  const isNarrow = getComputedStyle(byId('code').parentElement).gridRowStart === 'auto';
  const lowestPart = isShown('story') ? byId('story').getBoundingClientRect().bottom : document.querySelector('.picture').getBoundingClientRect().top;
  const code = document.querySelector('.code').getBoundingClientRect();
  const highest = isNarrow ? code.bottom : code.top;
  const lowest = document.querySelector('.controls').getBoundingClientRect().top;
  const distance = findPicture();
  if (distance > 0 && lowestPart > highest + (lowest - highest) * .5) window.scrollBy({top: distance, behavior: canMove() ? 'smooth' : 'auto'});
}

/** Moves back or forward by hand. */
function stepBy(direction) {
  stop();
  if (direction > 0) next();
  else go(current - 1);
  showWork();
}

/** Repeats the step while a button is held down, until a question comes. */
function repeatWhileHeld(button, direction) {
  let wait = null;
  let isRepeated = false;
  const end = () => { clearTimeout(wait); wait = null; };
  const repeat = () => {
    if (button.disabled || asking) return end();
    isRepeated = true;
    stepBy(direction);
    wait = setTimeout(repeat, HOLD.step);
  };
  button.addEventListener('pointerdown', event => {
    isRepeated = false;
    if (event.button === 0) { end(); wait = setTimeout(repeat, HOLD.wait); }
  });
  for (const name of ['pointerup', 'pointercancel', 'pointerleave']) button.addEventListener(name, end);
  button.addEventListener('contextmenu', event => { if (isRepeated) event.preventDefault(); });
  button.addEventListener('click', event => {
    if (!isRepeated || event.detail === 0) stepBy(direction);  // 0: not from a pointer
    isRepeated = false;
  });
}

/** Lets the map be dragged with a finger or a mouse. The keyboard uses the slider inside it. */
function startMap() {
  const map = byId('map');
  const goTo = event => {
    const {left, width} = map.getBoundingClientRect();
    const target = Math.max(0, Math.min(trace.steps.length - 1, Math.floor((event.clientX - left) / width * trace.steps.length)));
    if (target !== current) go(target);
  };
  map.addEventListener('pointerdown', event => {
    if (event.button !== 0) return;
    stop();
    map.setPointerCapture(event.pointerId);
    goTo(event);
    draw();
  });
  map.addEventListener('pointermove', event => { if (map.hasPointerCapture(event.pointerId)) goTo(event); });
}

/** Moves one step on, or opens the question of this step first. */
function next() {
  if (!asking && mustAsk()) {
    stop();
    asking = true;
    draw();
    window.scrollBy(0, findPicture());  // With the data that gives the answer
    const input = byId('question').querySelector('input');
    if (input) input.focus({preventScroll: true});
  } else if (!asking || (answers.get(current) || {}).done) {
    go(current + 1);
  }
}

function stop() {
  clearInterval(timer);
  timer = null;
}

function togglePlay() {
  if (timer) {
    stop();
  } else {
    if (current === trace.steps.length - 1) go(0);
    timer = setInterval(next, Number(byId('speed').value));
  }
  draw();
}

function setMode(isLearning) {
  learning = isLearning;
  asking = false;
  stop();
  byId('explore').setAttribute('aria-pressed', !learning);
  byId('learn').setAttribute('aria-pressed', learning);
  byId('lesson').hidden = !learning || !DATA.lesson;
  byId('more').hidden = !learning || !(DATA.lesson || DATA.following);
  document.body.classList.toggle('learning', learning);
  draw();
}

function openProgram(index) {
  stop();
  trace = DATA.programs[index];
  current = 0;
  const scopes = [...trace.calls, ...trace.steps.map(step => ({function: '', variables: step.globals}))];
  walkers = new Set(scopes.flatMap(scope => Object.entries(scope.variables)
    .filter(([, value]) => isPointer(value) && value.to[1] > 0).map(([name]) => `${scope.function}|${name}`)));
  linked = findLinked();
  questions = findQuestions();
  tree = trace.language === 'c' ? findCalls() : [];
  answers = new Map();
  [...byId('programs').children].forEach((button, other) => button.setAttribute('aria-pressed', other === index));
  byId('modes').hidden = trace.language !== 'c';
  byId('slider').max = trace.steps.length - 1;
  byId('barsLabel').hidden = !trace.steps.some(step => Object.keys(step.blocks).some(number =>
    !about(number).struct && !about(number).isVariable && about(number).type !== 'c' && canHaveBars(content(step, number))));
  drawCode();
  drawMap();
  setMode(learning && trace.language === 'c');
}

function drawLesson() {
  const lesson = DATA.lesson;
  if (!lesson) return;
  const answerPanel = make('details', '', make('summary', '', 'Show the answer'), make('p', '', lesson.change.answer));
  byId('lesson').replaceChildren(...[
    make('h2', 'goal', lesson.goal),
    ...lesson.intro.map(text => make('p', '', text))]);
  const following = DATA.following ? make('a', 'following', `Next lesson: ${DATA.following.title}`) : null;
  if (following) following.href = DATA.following.address;
  byId('more').replaceChildren(...[
    make('details', '', make('summary', '', 'Then change one thing'), make('p', '', lesson.change.task), answerPanel),
    lesson.growth ? drawGrowth(lesson.growth) : null, following].filter(Boolean));
}

/** Shows how much work the algorithm does for several sizes, as counted when the page was made. */
function drawGrowth(growth) {
  const most = Math.max(...growth.rows.map(([, count]) => count));
  const measure = growth.measure === 'reads' ? 'Cells read' : 'Calls';
  return make('details', '', make('summary', '', 'How does the work grow?'),
    make('table', 'growth', make('tr', '', make('th', '', growth.label), make('th', '', measure), make('th', 'amount')),
      ...growth.rows.map(([size, count]) => {
        const bar = make('div');
        bar.style.width = `${count / most * 100}%`;
        return make('tr', '', make('td', '', String(size)), make('td', '', String(count)), make('td', 'amount', bar));
      })),
    make('p', '', growth.text));
}

function drawProgramButtons() {
  byId('programs').hidden = DATA.programs.length < 2;
  byId('programs').replaceChildren(...DATA.programs.map((program, index) => {
    const button = make('button', '', program.label);
    button.type = 'button';
    button.addEventListener('click', () => openProgram(index));
    return button;
  }));
}

/** Changes the page for an image: the number of the step, and only the lines of a long program around the current one. */
function drawImageParts() {
  if (isShown('story')) byId('story').prepend(make('span', 'stepNumber', `Step ${current + 1} of ${trace.steps.length}`));
  const lines = [...byId('code').children];
  if (lines.length <= LINES_IN_IMAGE) return;
  const marked = lines.findIndex(line => /next|failed|ran/.test(line.className) && !(line.className === 'ran' && lines.some(other => other.classList.contains('next'))));
  const first = Math.max(0, Math.min(lines.length - LINES_IN_IMAGE, marked - LINES_IN_IMAGE / 2));
  lines.forEach((line, index) => { line.hidden = index < first || index >= first + LINES_IN_IMAGE; });
}

function applyOptions() {
  if (OPTIONS.theme) document.documentElement.dataset.theme = OPTIONS.theme;
  document.body.classList.toggle('embedded', Boolean(OPTIONS.isEmbedded || OPTIONS.isImage));
  document.body.classList.toggle('image', Boolean(OPTIONS.isImage));
  document.body.classList.toggle('one-column', !isShown('code') || (OPTIONS.views || []).length === 1);
  for (const panel of document.querySelectorAll('[data-view]')) panel.toggleAttribute('data-off', !isShown(panel.dataset.view));
  if (OPTIONS.isImage) {  // An image has the same layout at any width
    const sheet = document.styleSheets[0];
    for (let index = sheet.cssRules.length - 1; index >= 0; index--) {
      const {media} = sheet.cssRules[index];
      if (media && media.mediaText.includes('max-width')) sheet.deleteRule(index);
    }
  }
  if (OPTIONS.step) go(OPTIONS.step);
}

function start() {
  byId('title').textContent = DATA.title;
  drawProgramButtons();
  byId('explore').addEventListener('click', () => setMode(false));
  byId('learn').addEventListener('click', () => setMode(true));
  byId('first').addEventListener('click', () => { stop(); go(0); });
  repeatWhileHeld(byId('back'), -1);
  repeatWhileHeld(byId('next'), 1);
  byId('play').addEventListener('click', togglePlay);
  startMap();
  byId('slider').addEventListener('input', event => { stop(); go(Number(event.target.value)); });
  byId('speed').addEventListener('change', () => { if (timer) { stop(); togglePlay(); } });
  byId('bars').addEventListener('change', draw);
  document.addEventListener('keydown', event => {
    if (event.ctrlKey || event.altKey || event.metaKey || event.target.matches('input, select')) return;
    if (event.key === ' ' && event.target.closest('button, summary')) return;
    const actions = {
      ArrowRight: () => stepBy(1),
      ArrowLeft: () => stepBy(-1),
      Home: () => { stop(); go(0); },
      End: () => { stop(); go(trace.steps.length - 1); },
      ' ': togglePlay
    };
    if (actions[event.key]) {
      event.preventDefault();
      actions[event.key]();
    }
  });
  drawLesson();
  openProgram(0);
  applyOptions();
}

start();
