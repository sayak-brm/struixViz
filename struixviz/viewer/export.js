// Turns the page into an SVG image with real shapes and text, so that it can be scaled, edited and searched.
// render.py runs this in a browser. Only the styles that the page uses are supported.
() => {
  const NS = 'http://www.w3.org/2000/svg';
  const shapes = [];
  const add = (tag, attributes, text) => {
    const element = document.createElementNS(NS, tag);
    for (const [name, value] of Object.entries(attributes)) if (value !== null && value !== '') element.setAttribute(name, value);
    if (text !== undefined) element.textContent = text;
    shapes.push(element);
  };
  const round = value => Math.round(value * 100) / 100;
  const styleOf = style => style.fontVariationSettings === 'normal' ? null : `font-variation-settings:${style.fontVariationSettings}`;
  const isVisible = color => color !== 'transparent' && !/, 0\)$/.test(color);
  const opacityOf = element => {
    let opacity = 1;
    for (; element; element = element.parentElement) opacity *= Number(getComputedStyle(element).opacity);
    return opacity === 1 ? null : opacity;
  };

  function drawBox(element, style) {
    const box = element.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const [x, y, width, height] = [box.x, box.y, box.width, box.height];
    const opacity = opacityOf(element);
    const radius = Math.min(parseFloat(style.borderTopLeftRadius) || 0, height / 2);
    const sides = ['Top', 'Right', 'Bottom', 'Left'].map(side => ({
      size: style[`border${side}Style`] === 'none' ? 0 : parseFloat(style[`border${side}Width`]),
      color: style[`border${side}Color`], dash: style[`border${side}Style`] === 'dashed' ? '4 3' : null}));
    const isEven = sides.every(side => side.size === sides[0].size && side.color === sides[0].color);
    const size = isEven ? sides[0].size : 0;
    const hasFill = isVisible(style.backgroundColor);
    if (hasFill || size) {
      add('rect', {x: round(x + size / 2), y: round(y + size / 2), width: round(width - size), height: round(height - size), rx: radius || null,
        fill: hasFill ? style.backgroundColor : 'none', stroke: size ? sides[0].color : null, 'stroke-width': size || null,
        'stroke-dasharray': sides[0].dash, opacity});
    }
    if (!isEven) {
      const lines = [[x, y, width, sides[0].size], [x + width - sides[1].size, y, sides[1].size, height],
        [x, y + height - sides[2].size, width, sides[2].size], [x, y, sides[3].size, height]];
      lines.forEach(([left, top, w, h], index) => sides[index].size
        && add('rect', {x: round(left), y: round(top), width: round(w), height: round(h), fill: sides[index].color, opacity}));
    }
    const shadow = style.boxShadow.match(/^(rgba?\([^)]*\)) (\S+)px (\S+)px (\S+)px (\S+)px inset$/);
    if (!shadow) return;
    const [side, offset, spread] = [Number(shadow[2]), Number(shadow[3]), Number(shadow[5])];
    if (spread) add('rect', {x: round(x + spread / 2), y: round(y + spread / 2), width: round(width - spread), height: round(height - spread), fill: 'none', stroke: shadow[1], 'stroke-width': spread});
    else if (offset < 0) add('rect', {x: round(x), y: round(y + height + offset), width: round(width), height: -offset, fill: shadow[1]});
    else if (side > 0) add('rect', {x: round(x), y: round(y), width: side, height: round(height), fill: shadow[1]});
  }

  /** Draws the text of a node, line by line. */
  function drawText(node, style) {
    const range = document.createRange();
    const text = node.textContent;
    const lines = [];
    for (let index = 0; index < text.length; index++) {
      range.setStart(node, index);
      range.setEnd(node, index + 1);
      const box = range.getClientRects()[0];
      if (!box || (!box.width && !text[index].trim())) continue;
      const last = lines[lines.length - 1];
      if (last && Math.abs(last.y - box.y) < 2) {
        last.text += text[index];
        last.right = box.right;
      } else {
        lines.push({text: text[index], x: box.x, y: box.y, right: box.right, height: box.height});
      }
    }
    const canvas = drawText.canvas = drawText.canvas || document.createElement('canvas').getContext('2d');
    canvas.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const {fontBoundingBoxAscent: up, fontBoundingBoxDescent: down} = canvas.measureText('x');
    for (const line of lines) {
      if (!line.text.trim()) continue;
      add('text', {x: round(line.x), y: round(line.y + (line.height - up - down) / 2 + up), fill: style.color, 'font-family': style.fontFamily,
        'font-size': style.fontSize, 'font-weight': style.fontWeight === '400' ? null : style.fontWeight,
        'text-decoration': decorationOf(node.parentElement), textLength: round(line.right - line.x), 'xml:space': 'preserve',
        style: styleOf(style), opacity: opacityOf(node.parentElement)}, line.text);
    }
  }

  const decorationOf = element => {
    for (; element && getComputedStyle(element).display !== 'block'; element = element.parentElement) {
      const line = getComputedStyle(element).textDecorationLine;
      if (line !== 'none') return line;
    }
    return element && getComputedStyle(element).textDecorationLine !== 'none' ? getComputedStyle(element).textDecorationLine : null;
  };

  function copyDrawing(svg) {
    const box = svg.getBoundingClientRect();
    const group = document.createElementNS(NS, 'g');
    group.setAttribute('transform', `translate(${round(box.x)} ${round(box.y)})`);
    for (const child of svg.children) group.append(child.cloneNode(true));
    const names = ['fill', 'stroke', 'stroke-width', 'stroke-dasharray', 'font-family', 'font-size', 'font-weight', 'text-anchor', 'text-decoration-line', 'paint-order'];
    const originals = svg.querySelectorAll('rect, line, path, polygon, text');
    group.querySelectorAll('rect, line, path, polygon, text').forEach((copy, index) => {
      const style = getComputedStyle(originals[index]);
      for (const name of names) {
        const value = style.getPropertyValue(name);
        if (value && value !== 'none' && value !== 'normal' || name === 'fill') copy.setAttribute(name.replace('-line', ''), value.replace(/(\d)px/g, '$1'));
      }
      if (copy.tagName === 'text') copy.setAttribute('style', styleOf(style) || '');
    });
    group.querySelectorAll('[class]').forEach(element => element.removeAttribute('class'));
    shapes.push(group);
  }

  function draw(element) {
    const style = getComputedStyle(element);
    if (style.display === 'none' || style.visibility === 'hidden') return;
    if (element.tagName === 'svg') {
      copyDrawing(element);
      return;
    }
    drawBox(element, style);
    for (const child of element.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) drawText(child, style);
      else if (child.nodeType === Node.ELEMENT_NODE) draw(child);
    }
  }

  const main = document.querySelector('main');
  const {width, height} = main.getBoundingClientRect();
  add('title', {}, document.getElementById('story').textContent.replace(/^Step \d+ of \d+/, ''));
  add('rect', {width: Math.ceil(width), height: Math.ceil(height), fill: getComputedStyle(document.body).backgroundColor});
  draw(main);
  const image = document.createElementNS(NS, 'svg');
  for (const [name, value] of Object.entries({width: Math.ceil(width), height: Math.ceil(height), viewBox: `0 0 ${Math.ceil(width)} ${Math.ceil(height)}`, role: 'img'})) image.setAttribute(name, value);
  // The font is part of the image, as it may be shown anywhere
  const fonts = document.createElementNS(NS, 'style');
  fonts.textContent = [...document.styleSheets[0].cssRules].filter(rule => rule instanceof CSSFontFaceRule).map(rule => rule.cssText).join('');
  image.append(fonts, ...shapes);
  // XML does not allow control characters and halves of surrogate pairs, which a program can print
  return new XMLSerializer().serializeToString(image).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]|\p{Surrogate}/gu, '\ufffd');
}
