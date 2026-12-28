// The run on the start page. Without scripts, the page shows one of its steps.
{
  const {lines, steps} = JSON.parse(document.getElementById('demoData').textContent);
  const [map, slider, code, cells, story] = ['demoMap', 'demoSlider', 'demo', 'demoCells', 'demoStep'].map(id => document.getElementById(id));
  const rows = code.querySelectorAll('.demoCode li');
  const [done, step] = map.querySelectorAll('svg svg');

  const show = index => {
    const [line, text, values] = steps[index];
    map.style.setProperty('--at', index);
    done.setAttribute('width', index);
    step.setAttribute('x', index);
    step.setAttribute('viewBox', `${index} 0 1 ${lines}`);
    rows.forEach((row, number) => row.classList.toggle('next', number === line));
    story.textContent = text;
    values.forEach(([value, state], number) => {
      const cell = cells.children[number];
      cell.className = `cell ${{set: 'write', read: 'read'}[state] || ''}`;
      cell.children[0].textContent = state;
      cell.children[1].textContent = value;
    });
    slider.setAttribute('aria-valuetext', text);
  };
  slider.addEventListener('input', () => show(Number(slider.value)));

  // A finger can start anywhere on the map, not only on the small handle of the slider
  const goTo = event => {
    const {left, width} = map.getBoundingClientRect();
    slider.value = Math.max(0, Math.min(steps.length - 1, Math.floor((event.clientX - left) / width * steps.length)));
    show(Number(slider.value));
  };
  slider.style.pointerEvents = 'none';
  map.addEventListener('pointerdown', event => {
    if (event.button !== 0) return;
    map.setPointerCapture(event.pointerId);
    goTo(event);
  });
  map.addEventListener('pointermove', event => { if (map.hasPointerCapture(event.pointerId)) goTo(event); });
}
