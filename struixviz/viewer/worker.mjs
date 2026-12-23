// Runs C programs with Pyodide. The page ends this worker to stop a program.
import {loadPyodide} from './pyodide.mjs';

const folder = new URL('.', import.meta.url).href;

async function prepare() {
  const [python, app] = await Promise.all([
    loadPyodide({indexURL: folder}),
    fetch(`${folder}app.zip`).then(response => {
      if (!response.ok) throw new Error(`app.zip: ${response.status}`);
      return response.arrayBuffer();
    })
  ]);
  python.unpackArchive(app, 'zip', {extractDir: '/app'});
  python.runPython("import sys; sys.path[:0] = ['/app', '/app/packages']; from struixviz import live");
  return python.pyimport('struixviz.live');
}

const ready = prepare();
ready.then(() => postMessage({type: 'ready'}), error => postMessage({type: 'failed', message: String(error)}));

onmessage = async ({data: {id, code, stdin}}) => {
  const live = await ready.catch(() => null);
  if (!live) return;
  postMessage({type: 'running', id});
  try {
    postMessage({type: 'result', id, text: live.run(code, stdin)});
  } catch (error) {
    postMessage({type: 'crashed', id, message: String(error)});
  }
};
