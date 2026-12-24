
// The editor. It only exists on the website, because programs run in a web worker that needs a web server.

const RUN_LIMIT = {seconds: 10};
const DRAFT = `struixviz:${location.pathname}`;
let runner = null;       // The worker, or null
let isReady = false;     // Whether Python has started in the worker
let runNumber = 0;       // Number of the last run. Answers to earlier ones are ignored.
let isRunning = false;
let runTimer = null;
let isKept = false;      // Whether everything is stored for use without a connection

const editor = byId('source');

/** Keeps the text of the editor in the browser, so that it is there after a reload. */
function saveDraft() {
  try {
    localStorage.setItem(DRAFT, JSON.stringify({code: editor.value, stdin: byId('stdin').value}));
  } catch { /* The browser does not allow it. The editor works without. */ }
}

function loadDraft() {
  try {
    return JSON.parse(localStorage.getItem(DRAFT));
  } catch {
    return null;
  }
}

function drawEditor(badLines = []) {
  const lines = editor.value.split('\n');
  byId('gutter').replaceChildren(...lines.map((_, index) => make('li', badLines.includes(index + 1) ? 'bad' : '', String(index + 1))));
  editor.style.height = `${lines.length * parseFloat(getComputedStyle(editor).lineHeight) + 24}px`;
  editor.style.width = `max(100%, ${Math.max(...lines.map(line => line.length)) + 4}ch)`;
}

function showResult(...parts) {
  byId('result').replaceChildren(...parts);
}

function drawRunState() {
  byId('run').disabled = isRunning;
  byId('stopRun').disabled = !isRunning;
}

/** Starts Python in a worker, unless it is there. */
function startRunner() {
  if (runner) return;
  isReady = false;
  const worker = new Worker(`${DATA.live.runtime}worker.mjs`, {type: 'module'});
  runner = worker;
  worker.onmessage = ({data}) => worker === runner && receive(data);
  worker.onerror = event => {
    if (worker !== runner) return;
    event.preventDefault();
    receive({type: 'failed', message: event.message || ''});
  };
}

/** Stores Python in the browser, so that programs also run without a connection. */
async function keepForLater() {
  if (!('serviceWorker' in navigator) || isKept) return;
  const registration = await navigator.serviceWorker.ready;
  const {port1, port2} = new MessageChannel();
  port1.onmessage = ({data}) => {
    isKept = data;
    byId('offlineNote').hidden = !data;
  };
  registration.active.postMessage('keep', [port2]);
}

/** Ends the worker, and with it the program that it runs. */
function endRunner() {
  clearTimeout(runTimer);
  if (runner) runner.terminate();
  runner = null;
  isReady = false;
  isRunning = false;
  drawRunState();
}

function receive({type, id, text, message}) {
  if (type === 'ready') {
    isReady = true;
    keepForLater();
  } else if (type === 'failed') {
    const wasRunning = isRunning;
    endRunner();
    if (wasRunning) showResult(make('p', 'bad', 'Python could not be started. Check your connection and run the program again.'), make('p', 'note', message));
  } else if (id !== runNumber || !isRunning) {
    return;
  } else if (type === 'running') {
    showResult(make('p', '', 'Running…'));
    runTimer = setTimeout(() => {
      endRunner();
      showResult(make('p', 'bad', `Stopped after ${RUN_LIMIT.seconds} seconds.`),
        make('p', '', 'The program may have an endless loop, or calculate with huge numbers.'));
      startRunner();
    }, RUN_LIMIT.seconds * 1000);
  } else if (type === 'crashed') {
    endRunner();
    showResult(make('p', 'bad', 'The program used too much memory, or too many calls inside each other, and was stopped.'));
    startRunner();
  } else {
    clearTimeout(runTimer);
    isRunning = false;
    drawRunState();
    const {trace: result, errors} = parseData(text);
    if (errors) showErrors(errors);
    else showSteps(result);
  }
}

function showErrors(errors) {
  drawEditor(errors.map(error => error.line));
  showResult(make('p', 'bad', errors.length === 1 ? 'There is a mistake in the program:' : `There are ${errors.length} mistakes in the program:`),
    make('ul', '', ...errors.map(({message, line}) => {
      if (!line) return make('li', '', message);
      const button = make('button', 'link', `Line ${line}`);
      button.type = 'button';
      button.addEventListener('click', () => selectLine(line));
      return make('li', '', button, `: ${message}`);
    })));
  byId('result').scrollIntoView({block: 'nearest'});
}

function selectLine(line) {
  const lines = editor.value.split('\n');
  const start = lines.slice(0, line - 1).reduce((sum, text) => sum + text.length + 1, 0);
  editor.focus();
  editor.setSelectionRange(start, start + (lines[line - 1] || '').length);
}

/** Shows the steps of a run as the last program of the page. */
function showSteps(result) {
  showResult();
  const label = 'Yours';
  const known = DATA.programs.findIndex(program => program.label === label);
  const index = known < 0 ? DATA.programs.length : known;
  DATA.programs[index] = prepare({...result, label});
  drawProgramButtons();
  setEditing(false);
  openProgram(index);
  const last = trace.steps[trace.steps.length - 1];
  const note = byId('runNote');
  note.hidden = last.event !== 'error' && !last.limit;
  if (!note.hidden) {
    const button = make('button', '', 'Show this step');
    button.type = 'button';
    button.addEventListener('click', () => { stop(); go(trace.steps.length - 1); });
    note.replaceChildren(make('span', '', last.limit ? `The program was stopped after ${last.limit}. ` : `The program stops with an error at step ${trace.steps.length}. `), button);
  }
  byId('next').focus();
}

function run() {
  if (isRunning) return;
  saveDraft();
  drawEditor();
  isRunning = true;
  runNumber++;
  drawRunState();
  startRunner();
  showResult(make('p', '', isReady ? 'Running…' : 'Starting Python. The first time, this loads about 6 MB.'));
  runner.postMessage({id: runNumber, code: editor.value, stdin: byId('stdin').value});
}

function setEditing(isEditing) {
  stop();
  document.body.classList.toggle('editing', isEditing);
  byId('editor').hidden = !isEditing;
  byId('edit').hidden = isEditing;
  if (!isEditing) return;
  asking = false;
  startRunner();
  drawEditor();
}

/** Opens the editor with the program that is shown, or with the text from before if that has been changed. */
function openEditor() {
  const draft = loadDraft();
  const isOwn = trace.label === 'Yours' || (draft && draft.code !== undefined && !editor.value);
  if (isOwn && draft) {
    editor.value = draft.code;
    byId('stdin').value = draft.stdin || '';
  } else if (!isOwn) {
    editor.value = trace.code;
  }
  setEditing(true);
  editor.focus({preventScroll: true});
  editor.setSelectionRange(0, 0);
}

function startEditor() {
  const note = make('p', 'runNote');
  note.id = 'runNote';
  note.hidden = true;
  byId('story').before(note);
  const button = make('button', '', 'Edit');
  button.type = 'button';
  button.id = 'edit';
  byId('modes').before(button);
  button.addEventListener('click', openEditor);
  byId('programs').addEventListener('click', () => {
    note.hidden = true;
    setEditing(false);
  });
  byId('run').addEventListener('click', run);
  byId('closeEditor').addEventListener('click', () => {
    if (isRunning) endRunner();
    showResult();
    setEditing(false);
    draw();
  });
  byId('stopRun').addEventListener('click', () => {
    endRunner();
    showResult(make('p', '', 'Stopped.'));
    startRunner();
  });
  byId('original').addEventListener('click', () => {
    const program = trace.label === 'Yours' ? DATA.programs[0] : trace;
    editor.focus();
    editor.select();
    // Unlike setting the value, this can be taken back with Ctrl+Z
    if (!document.execCommand('insertText', false, program.code)) editor.value = program.code;
    saveDraft();
    drawEditor();
    showResult();
  });
  editor.addEventListener('input', () => { drawEditor(); saveDraft(); });
  byId('stdin').addEventListener('input', saveDraft);
  let isLeaving = false;  // Esc lets the next Tab move the focus
  byId('editor').addEventListener('keydown', event => {
    event.stopPropagation();  // The keys of the steps
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      run();
    } else if (event.target !== editor || event.isComposing) {
      return;
    } else if (event.key === 'Tab' && !event.shiftKey && !isLeaving) {
      event.preventDefault();
      document.execCommand('insertText', false, '    ');
    } else if (event.key === 'Enter') {
      event.preventDefault();
      const before = editor.value.slice(0, editor.selectionStart);
      const line = before.slice(before.lastIndexOf('\n') + 1);
      document.execCommand('insertText', false, `\n${line.match(/^ */)[0]}${line.trimEnd().endsWith('{') ? '    ' : ''}`);
    }
    isLeaving = event.key === 'Escape';
  });
  if (DATA.live.isOpen) openEditor();
}

startEditor();
