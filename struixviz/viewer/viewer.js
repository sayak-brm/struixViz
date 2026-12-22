'use strict';
// The page is drawn from the current step alone, so going back and forward gives the same picture.

// The keys of many objects are C names. Without a prototype, a name such as constructor is only found if it is there.
const merge = (...parts) => Object.assign(Object.create(null), ...parts);
const NOTHING = Object.freeze(merge());
const DATA = JSON.parse(document.getElementById('data').textContent,
  (key, value) => value && typeof value === 'object' && !Array.isArray(value) ? merge(value) : value);
const QUESTIONS_PER_CONDITION = 4;
const QUESTIONS_PER_CELL_LINE = 2;
const CALLS_IN_TREE = 64;
const CELLS_IN_TREE = 31;
const NODES_IN_GRAPH = 12;
const byId = id => document.getElementById(id);
for (const program of DATA.programs) {
  for (const step of program.steps) step.frames = step.frames.map(index => program.calls[index]);
}

let trace;            // The trace on the page
let current = 0;      // Number of the current step
let learning = DATA.learn;
let timer = null;
let questions;        // Step number -> {kind: 'line' or 'cell', answer, name of the cell}
let answers;          // Step number -> {tries: [numbers], done}
let tree;             // The calls of recursive functions
let asking = false;   // Whether the question of the current step is open

/** Makes an element. Text always goes in as text, never as HTML. */
function make(tag, className, ...children) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children.filter(child => child !== null && child !== undefined));
  return element;
}

// Reading the trace

/** Returns the C name of a function. The compiler adds $2 if a struixLang word has the same name. */
const functionLabel = name => trace.language === 'c' ? name.replace(/\$\d+$/, '') : name;
const position = step => step && step.step !== undefined ? trace.code_steps[step.step] : null;
const topFrame = step => step.frames[step.frames.length - 1];
const content = (step, number) => trace.contents[step.blocks[number]];
const isReference = value => value !== null && typeof value === 'object' && 'ref' in value;

function lineOf(step) {
  const place = position(step);
  if (place) return place.line;
  const frame = topFrame(step);
  return frame ? frame.line : null;
}

function describeVariable(name, functionName) {
  const known = (trace.variables[functionName] || NOTHING)[name] || (trace.variables[''] || NOTHING)[name];
  return known || {name, type: '', isText: false};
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
  if (!isReference(value)) return value.text;
  const items = content(step, value.ref);
  if (isText) {
    const end = items.indexOf(0);
    return JSON.stringify(String.fromCharCode(...items.slice(0, end < 0 ? items.length : end)));
  }
  if (depth > 2) return '[ … ]';
  if (trace.language === 'c' && items.length && items.every(isReference)) {
    return `${items.length} × ${content(step, items[0].ref).length} cells`;
  }
  const open = trace.language === 'c' ? ['{', ', ', '}'] : ['[ ', ' ', ' ]'];
  const shown = items.slice(0, 12).map(item => show(item, step, false, depth + 1));
  if (items.length > 12) shown.push('…');
  return open[0] + shown.join(open[1]) + open[2];
}

function showCharacter(code) {
  const names = {0: '\\0', 9: '\\t', 10: '\\n', 13: '\\r', 32: '␠'};
  return names[code] || (code > 32 && code < 127 ? String.fromCharCode(code) : `\\${code}`);
}

/** Lists the named arrays of a step, those of the running function first. */
function namedBlocks(step) {
  const blocks = new Map();
  const add = (name, functionName, value) => {
    if (!isReference(value)) return;
    if (!blocks.has(value.ref)) blocks.set(value.ref, []);
    blocks.get(value.ref).push({name, functionName, ...labelOf(name, functionName)});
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
  return {label: known.name, type: known.type, isText: known.isText};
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
      if (isReference(array || null) && array.ref === block && limits.every(limit => typeof limit === 'number')) {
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

function drawCode() {
  byId('code').replaceChildren(...trace.code.replace(/\n$/, '').split('\n').map((text, index) => {
    const line = make('li', '', make('span', 'tag'), make('span', 'number', String(index + 1)), make('code', '', text));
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
    line.lastChild.textContent = texts[line.dataset.line - 1];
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
    if (top < panel.scrollTop + 30) panel.scrollTop = top - 60;
    else if (top + 60 > panel.scrollTop + panel.clientHeight) panel.scrollTop = top + 90 - panel.clientHeight;
  }
}

function drawStory(step, previous) {
  const story = byId('story');
  const parts = [];
  const code = text => make('code', '', text);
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
    else parts.push(code(functionLabel(frame.function)), ' returns ', code(show(step.value, step)), '.');
    if (current === trace.steps.length - 1) parts.push(' The program ends.');
  } else if (step.event === 'end') {
    parts.push('The program ends.');
  } else if (step.event === 'word') {
    if (ran) parts.push(code(ran.text), ' ran. ');
    parts.push('Next: ', code(place.text));
  } else if (step.event === 'call') {
    parts.push(code(functionLabel(frame.function)), ' starts');
    const given = Object.entries(frame.variables);
    given.forEach(([name, value], index) => {
      const known = describeVariable(name, frame.function);
      parts.push(index ? ', ' : ' with ', code(`${known.name} = ${show(value, step, known.isText)}`));
    });
    parts.push('.');
  } else {
    if (ran && previous.event === 'line') parts.push('Ran ', code(ran.text), '. ');
    parts.push(place.kind === 'condition' ? `Next, line ${place.line} checks ` : `Next, line ${place.line}: `, code(place.text));
  }
  if (step.limit) parts.push(` Recording stopped here, after ${step.limit} steps.`);
  story.replaceChildren(...parts);
}

function accessOf(list, block, index) {
  return (list || []).some(([number, cell]) => number === block && cell === index);
}

function drawArray(step, block, names) {
  const items = content(step, block);
  const first = names[0];
  const title = make('h3', '', first ? first.label : 'list on the stack');
  const others = [...new Set(names.slice(1).filter(entry => entry.functionName !== first.functionName || entry.label !== first.label)
    .map(entry => entry.functionName ? `${entry.label} in ${functionLabel(entry.functionName)}` : entry.label))];
  const details = [first && first.functionName ? `in ${functionLabel(first.functionName)}` : '', others.length ? `same array as ${others.join(', ')}` : ''];
  title.append(' ', make('small', '', details.filter(Boolean).join(', ')));
  const markers = markersOf(step, block, names);
  const isGrid = items.length > 0 && items.every(isReference);
  const views = trace.language === 'c' ? diagramsOf(step, block, items, names, markers) : [];
  return make('div', 'array', title, ...views, ...(isGrid ? drawGrid : drawCells)(step, block, items, markers, first && first.isText).filter(Boolean));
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
      diagrams.push(drawGraph(step, items, isReference(value || null) ? content(step, value.ref) : [], markers));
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
  const boxes = items.map((item, index) => {
    const level = Math.floor(Math.log2(index + 1));
    const spacing = width / 2 ** level;
    const written = accessOf(step.writes, block, index);
    const read = accessOf(step.reads, block, index);
    return {x: (index + 1 - 2 ** level + .5) * spacing, y: 40 + level * 76, width: 56, label: show(item, step),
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

function drawCells(step, block, items, markers, isText) {
  const numbers = items.map(numberOf);
  const highest = Math.max(1, ...numbers);
  const withBars = byId('bars').checked && !isText && canHaveBars(items);
  const [low, high] = markers.range ? markers.range.map(marker => marker.index) : [0, items.length - 1];
  const places = markers.dimensions[0] || [];
  const cells = items.map((item, index) => {
    const written = accessOf(step.writes, block, index);
    const read = accessOf(step.reads, block, index);
    const cell = make('div', ['cell', written ? 'write' : read ? 'read' : '', index < low || index > high ? 'outside' : ''].join(' '));
    cell.append(make('div', 'access', written ? 'set' : read ? 'read' : ''));
    if (withBars) {
      const bar = make('div', 'bar');
      bar.style.height = `${Math.round(numbers[index] / highest * 120)}px`;
      cell.append(bar);
    }
    cell.append(make('div', 'value', show(item, step, isText)), make('div', 'index', String(index)),
      make('div', 'markers', ...places.filter(marker => marker.index === index).map(marker => make('span', 'marker', marker.label))));
    return cell;
  });
  const notes = places.filter(marker => marker.index < 0 || marker.index >= items.length)
    .map(marker => `${marker.label} = ${marker.index} is ${marker.index < 0 ? 'before the first' : 'after the last'} cell.`);
  if (markers.range) {
    const [from, to] = markers.range.map(marker => marker.label);
    if (low > high) notes.push(`${from} is above ${to}: no cells are left.`);
    else if (low > 0 || high < items.length - 1) notes.push(`Dashed cells are outside ${from} to ${to}.`);
  }
  return [make('div', 'cells', ...cells), notes.length ? make('p', 'note', notes.join(' ')) : null];
}

function canHaveBars(items) {
  return items.length > 1 && items.every(item => numberOf(item) !== null && numberOf(item) >= 0);
}

function drawGrid(step, block, rows, markers, isText) {
  const [rowMarkers = [], columnMarkers = []] = markers.dimensions;
  const at = (list, index) => list.filter(marker => marker.index === index).map(marker => make('span', 'marker', marker.label));
  const width = Math.max(...rows.map(row => content(step, row.ref).length));
  const head = make('tr', '', make('th', ''));
  for (let column = 0; column < width; column++) head.append(make('th', '', ...at(columnMarkers, column), ` ${column}`));
  const body = rows.map((row, index) => make('tr', '', make('th', '', ...at(rowMarkers, index), ` ${index}`),
    ...content(step, row.ref).map((item, column) => {
      const written = accessOf(step.writes, row.ref, column);
      const read = accessOf(step.reads, row.ref, column);
      return make('td', written ? 'write' : read ? 'read' : '', show(item, step, isText),
        written || read ? make('small', '', written ? 'set' : 'read') : null);
    })));
  return [make('table', 'grid', head, ...body)];
}

function drawArrays(step) {
  const shown = [...namedBlocks(step)].filter(([block]) => {
    const items = content(step, block);
    return items.length && !isCode(items);
  });
  byId('arrays').replaceChildren(...shown.map(([block, names]) => drawArray(step, block, names)));
  byId('arrays').hidden = !shown.length;
}

function drawVariables(variables, functionName, step, before, previous) {
  const names = Object.keys(variables);
  return make('dl', 'variables', ...names.map((name, index) => {
    const known = describeVariable(name, functionName);
    const isHidden = names.slice(index + 1).some(other => describeVariable(other, functionName).name === known.name);
    const text = show(variables[name], step, known.isText && isReference(variables[name]));
    const old = before && name in before ? show(before[name], previous, known.isText && isReference(before[name])) : null;
    const entry = make('div', previous && text !== old ? 'changed' : '',
      make('dt', '', known.name + (isHidden ? ' (outer)' : '')), make('dd', '', text));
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
  byId('frames').replaceChildren(...(calls.length || panels.length ? [make('h2', '', calls.length ? 'Calls and variables' : 'Variables')] : []),
    ...calls, ...panels);
}

/**
 * Draws boxes connected by lines. A box has x and y of its centre, a label, a class, and optional
 * texts inside (detail) and above it. A line has two boxes, a class and whether it is an arrow.
 */
function drawDiagram(description, boxes, lines, size) {
  const svg = (tag, attributes, ...children) => {
    const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    element.append(...children);
    return element;
  };
  return make('div', 'diagram', svg('svg', {width: size.width, height: size.height, role: 'img', 'aria-label': description},
    ...lines.flatMap(([from, to, className = '', isArrow]) => {
      if (from === to) {  // A loop at the side of the box
        const [x, y] = [from.x + from.width / 2, from.y];
        return [svg('path', {d: `M ${x - 4} ${y - 10} C ${x + 34} ${y - 26}, ${x + 34} ${y + 26}, ${x - 4} ${y + 10}`, class: className})];
      }
      const line = svg('line', {x1: from.x, y1: from.y, x2: to.x, y2: to.y, class: className});
      if (!isArrow) return [line];
      const length = Math.hypot(to.x - from.x, to.y - from.y);
      const [dx, dy] = [(to.x - from.x) / length, (to.y - from.y) / length];
      const [x, y] = [to.x - dx * 32, to.y - dy * 32];  // Just outside the box
      const corners = [[x, y], [x - dx * 11 - dy * 5, y - dy * 11 + dx * 5], [x - dx * 11 + dy * 5, y - dy * 11 - dx * 5]];
      return [line, svg('polygon', {points: corners.join(' '), class: className})];
    }),
    ...boxes.map(box => svg('g', {class: box.className},
      svg('rect', {x: box.x - box.width / 2, y: box.y - 20, width: box.width, height: 40, rx: 6}),
      svg('text', {x: box.x, y: box.y + (box.detail ? -3 : 5)}, box.label),
      ...(box.detail ? [svg('text', {x: box.x, y: box.y + 13, class: 'detail'}, box.detail)] : []))),
    ...boxes.filter(box => box.above).map(box => svg('text', {x: box.x, y: box.y - 26, class: 'above'}, box.above))));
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
      const given = Object.entries(frame.variables).filter(([, value]) => value !== null && !isReference(value));
      const call = {name: frame.function, start: index, end: Infinity, value: null, parent: open[open.length - 1], children: [],
        label: `${functionLabel(frame.function)}(${given.map(([, value]) => show(value, step)).join(', ')})`};
      open.push(call);
      calls.push(call);
    } else if (step.event === 'return') {
      const call = open.pop();
      call.end = index;
      if (trace.returns[call.name]) call.value = show(step.value, step);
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
  make('p', 'note', 'Filled: running. Thick border: waiting for a call. Grey: done.'));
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
  const before = trace.steps.slice(0, current).map(other => other.printed || '').join('');
  const panel = byId('output');
  panel.hidden = !before && !step.printed;
  panel.replaceChildren(make('h2', '', 'Output'), make('pre', '', before, step.printed ? make('span', 'new', step.printed) : null));
}

function drawCount() {
  let reads = 0;
  let writes = 0;
  for (const step of trace.steps.slice(0, current + 1)) {
    reads += (step.reads || []).length;
    writes += (step.writes || []).length;
  }
  const accesses = reads || writes ? ` · cells read ${reads}, set ${writes}` : '';
  byId('count').textContent = `Step ${current + 1} of ${trace.steps.length}${accesses}`;
}

function draw() {
  const step = trace.steps[current];
  const previous = trace.steps[current - 1];
  drawLines(step, previous);
  drawStory(step, previous);
  drawQuestion();
  drawArrays(step);
  drawCalls();
  drawStack(step);
  drawFrames(step, previous);
  drawOutput(step);
  drawCount();
  byId('slider').value = current;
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
  const name = cellName(step, block, index);
  return name && {kind: 'cell', answer: after[index], name};
}

/** Returns the C name of a cell in the running function, such as a[2], or null for text and unnamed arrays. */
function cellName(step, block, index) {
  for (const [number, [first]] of namedBlocks(step)) {
    if (!first || first.isText) continue;
    if (number === block) return `${first.label}[${index}]`;
    const row = content(step, number).findIndex(item => isReference(item) && item.ref === block);
    if (row >= 0) return `${first.label}[${row}][${index}]`;
  }
  return null;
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
    if (!isReference(value) && new RegExp(`\\b${known.name}\\b`).test(text)) values.push(`${known.name} = ${show(value, step)}`);
  }
  if (following.event === 'line') {
    const blocks = namedBlocks(step);
    for (const [block, index] of following.reads || []) {
      const names = blocks.get(block);
      if (names && names[0]) values.push(`${names[0].label}[${index}] = ${show(content(step, block)[index], step, names[0].isText)}`);
    }
  }
  return [...new Set(values)];
}

function drawQuestion() {
  const panel = byId('question');
  panel.hidden = !asking;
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
  parts.push(make('div', 'actions', button));
  const done = [...answers.entries()].filter(([, entry]) => entry.done);
  if (done.length) {
    const first = done.filter(([index, entry]) => entry.tries[0] === questions.get(index).answer).length;
    parts.push(make('p', 'note', `Right first time: ${first} of ${done.length}`));
  }
  panel.replaceChildren(...parts);
}

// Moving

function go(target) {
  current = Math.max(0, Math.min(trace.steps.length - 1, target));
  asking = false;
  if (current === trace.steps.length - 1) stop();
  draw();
}

/** Moves one step on, or opens the question of this step first. */
function next() {
  if (!asking && mustAsk()) {
    stop();
    asking = true;
    draw();
    byId('question').scrollIntoView({block: 'nearest'});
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
  draw();
}

function openProgram(index) {
  stop();
  trace = DATA.programs[index];
  current = 0;
  questions = findQuestions();
  tree = trace.language === 'c' ? findCalls() : [];
  answers = new Map();
  [...byId('programs').children].forEach((button, other) => button.setAttribute('aria-pressed', other === index));
  byId('modes').hidden = trace.language !== 'c';
  byId('slider').max = trace.steps.length - 1;
  byId('barsLabel').hidden = !trace.contents.some(items => canHaveBars(items));
  drawCode();
  setMode(learning && trace.language === 'c');
}

function drawLesson() {
  const lesson = DATA.lesson;
  if (!lesson) return;
  const answerPanel = make('details', '', make('summary', '', 'Show the answer'), make('p', '', lesson.change.answer));
  byId('lesson').replaceChildren(...[
    make('p', 'goal', lesson.goal),
    ...lesson.intro.map(text => make('p', '', text)),
    make('details', '', make('summary', '', 'Then change one thing'), make('p', '', lesson.change.task), answerPanel),
    lesson.growth ? drawGrowth(lesson.growth) : null].filter(Boolean));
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

function start() {
  byId('title').textContent = DATA.lesson ? DATA.lesson.title : DATA.programs[0].name;
  byId('programs').hidden = DATA.programs.length < 2;
  byId('programs').replaceChildren(...DATA.programs.map((program, index) => {
    const button = make('button', '', program.label);
    button.type = 'button';
    button.addEventListener('click', () => openProgram(index));
    return button;
  }));
  byId('explore').addEventListener('click', () => setMode(false));
  byId('learn').addEventListener('click', () => setMode(true));
  byId('first').addEventListener('click', () => { stop(); go(0); });
  byId('back').addEventListener('click', () => { stop(); go(current - 1); });
  byId('next').addEventListener('click', () => { stop(); next(); });
  byId('play').addEventListener('click', togglePlay);
  byId('slider').addEventListener('input', event => { stop(); go(Number(event.target.value)); });
  byId('speed').addEventListener('change', () => { if (timer) { stop(); togglePlay(); } });
  byId('bars').addEventListener('change', draw);
  document.addEventListener('keydown', event => {
    if (event.ctrlKey || event.altKey || event.metaKey || event.target.matches('input, select')) return;
    if (event.key === ' ' && event.target.closest('button, summary')) return;
    const actions = {
      ArrowRight: () => { stop(); next(); },
      ArrowLeft: () => { stop(); go(current - 1); },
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
}

start();
