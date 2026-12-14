'use strict';
// Capture a user-authorized FineReport preview. Authentication is supplied externally.
const fs = require('node:fs/promises');
const path = require('node:path');
const { createRequire } = require('node:module');
const { createHash } = require('node:crypto');

function canonical(value) {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value && typeof value === 'object') {
    return '{' + Object.keys(value).sort().map(key => JSON.stringify(key) + ':' + canonical(value[key])).join(',') + '}';
  }
  return JSON.stringify(value);
}

function digest(value) { return createHash('sha256').update(value).digest('hex'); }

function argumentsFrom(argv) {
  const args = {};
  for (let index = 0; index < argv.length; index += 2) {
    if (!argv[index].startsWith('--') || argv[index + 1] === undefined) {
      throw new Error('Expected --name value pairs');
    }
    args[argv[index].slice(2)] = argv[index + 1];
  }
  return args;
}

async function main() {
  const args = argumentsFrom(process.argv.slice(2));
  if (!args.model || !args.url || !args.out) {
    throw new Error('Usage: node capture_runtime.cjs --model model.json --url URL --out DIR [--runtime-root DIR] [--storage-state private.json] [--browser EXE]');
  }
  const dependencyRequire = args['runtime-root']
    ? createRequire(path.resolve(args['runtime-root'], 'package.json')) : require;
  const { chromium } = dependencyRequire('playwright');
  const model = JSON.parse(await fs.readFile(args.model, 'utf8'));
  const sourceStoreBytes = await fs.readFile(path.resolve(path.dirname(args.model), model.source_store));
  if (digest(sourceStoreBytes) !== model.source_store_sha256) throw new Error('Source store file does not match model.json');
  const sourceStore = JSON.parse(sourceStoreBytes.toString('utf8'));
  const output = path.resolve(args.out);
  const assetDir = path.join(output, 'assets', 'runtime');
  await fs.mkdir(assetDir, { recursive: true });
  const warnings = [];
  const origin = new URL(args.url).origin;
  let executablePath = args.browser;
  if (!executablePath && args['runtime-root']) {
    const resolver = path.resolve(args['runtime-root'], 'packages', 'engine', 'browser.cjs');
    if (require('node:fs').existsSync(resolver)) executablePath = require(resolver).resolveBrowser();
  }
  if (!executablePath) {
    const candidates = [chromium.executablePath(),
      'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
      'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'];
    executablePath = candidates.find(candidate => require('node:fs').existsSync(candidate));
  }
  if (!executablePath) throw new Error('No installed browser found. Supply an existing executable with --browser.');
  const browser = await chromium.launch({ headless: true, executablePath });
  try {
    const context = await browser.newContext({ viewport: { width: model.width, height: model.height },
      deviceScaleFactor: 1, ...(args['storage-state'] ? { storageState: args['storage-state'] } : {}) });
    await context.addInitScript(() => {
      window.__fvsCanvasText = new WeakMap();
      const originalFill = CanvasRenderingContext2D.prototype.fillText;
      const originalClear = CanvasRenderingContext2D.prototype.clearRect;
      CanvasRenderingContext2D.prototype.clearRect = function(x, y, width, height) {
        if (x <= 0 && y <= 0 && width >= this.canvas.width && height >= this.canvas.height) window.__fvsCanvasText.set(this.canvas, []);
        return originalClear.apply(this, arguments);
      };
      CanvasRenderingContext2D.prototype.fillText = function(text, x, y) {
        const records = window.__fvsCanvasText.get(this.canvas) || [];
        const matrix = this.getTransform();
        const font = document.createElement('span').style;
        font.font = this.font;
        const metrics = this.measureText(text);
        const ascent = metrics.fontBoundingBoxAscent || metrics.actualBoundingBoxAscent;
        const descent = metrics.fontBoundingBoxDescent || metrics.actualBoundingBoxDescent;
        let left = x;
        if (['center'].includes(this.textAlign)) left -= metrics.width / 2;
        if (['right', 'end'].includes(this.textAlign)) left -= metrics.width;
        let baseline = y;
        if (this.textBaseline === 'top') baseline += ascent;
        if (this.textBaseline === 'middle') baseline += (ascent - descent) / 2;
        if (this.textBaseline === 'bottom') baseline -= descent;
        const point = matrix.transformPoint({ x: left, y: baseline });
        records.push({ text: String(text), x: point.x, baseline: point.y, fontSize: parseFloat(font.fontSize) * matrix.a,
          fontFamily: font.fontFamily, fontWeight: font.fontWeight, fontStyle: font.fontStyle,
          color: typeof this.fillStyle === 'string' ? this.fillStyle : '#ffffff', opacity: this.globalAlpha });
        window.__fvsCanvasText.set(this.canvas, records.slice(-2000));
        return originalFill.apply(this, arguments);
      };
    });
    const page = await context.newPage();
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin === origin || ['data:', 'blob:', 'about:'].includes(url.protocol)) return route.continue();
      warnings.push('Blocked external origin: ' + url.origin);
      return route.abort();
    });
    const [, storeResponse] = await Promise.all([
      page.goto(args.url, { waitUntil: 'domcontentloaded', timeout: 90000 }),
      page.waitForResponse(response => new URL(response.url()).pathname.endsWith('/duchamp/store') && response.ok(), { timeout: 30000 }),
    ]);
    const responseBody = await storeResponse.json();
    const expectedStoreHash = digest(canonical(sourceStore));
    const serverStoreHash = digest(canonical(responseBody.store));
    if (expectedStoreHash !== serverStoreHash) {
      throw new Error('FineReport served a different store revision. Refresh/reopen the exact source preview before capturing.');
    }
    const storeVerification = { matched: true, source_file_sha256: digest(sourceStoreBytes),
      expected_store_sha256: expectedStoreHash, server_store_sha256: serverStoreHash,
      template_last_modified_time: responseBody.tplLastModifiedTime };
    console.log('Server store independently matches the selected FVS');
    await page.locator('[data-id][data-type]').first().waitFor({ state: 'attached', timeout: 30000 }).catch(() => {
      throw new Error('No FVS components loaded. Open this exact preview and supply an authorized storage state if sign-in is required.');
    });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForFunction(() => {
      const widgets = [...document.querySelectorAll('[data-id][data-type="d-workbook-x"]')];
      return widgets.filter(el => el.getBoundingClientRect().width && getComputedStyle(el).visibility !== 'hidden')
        .every(el => el.innerText.trim() || el.querySelector('canvas,svg,img'));
    }, undefined, { timeout: 20000 }).catch(() => warnings.push('Some workbooks were still empty after the readiness wait'));
    await page.waitForTimeout(1800);
    // Freeze this loaded preview so scrolling tables and refresh timers share one capture state.
    await page.evaluate(() => {
      document.getAnimations().forEach(animation => animation.pause());
      const lastTimer = window.setTimeout(() => {}, 0);
      for (let timer = 1; timer <= lastTimer; timer++) {
        window.clearTimeout(timer);
        window.clearInterval(timer);
      }
      const lastFrame = window.requestAnimationFrame(() => {});
      for (let frame = 1; frame <= lastFrame; frame++) window.cancelAnimationFrame(frame);
    });
    const captureTime = new Date().toISOString();
    await page.screenshot({ path: path.join(output, 'fvs-runtime.png'), fullPage: false, animations: 'disabled' });
    await page.addStyleTag({ content: '[id^="c2VydmVyLXdhdGVybWFyaw"],#data-sentinel-button{display:none!important}' });
    const externalOverlays = await page.evaluate(() => {
      const overlays = [...document.querySelectorAll('body *')].filter(element =>
        !element.closest('[data-id][data-type]') && [...element.childNodes].some(node =>
          node.nodeType === 3 && node.textContent.includes('您使用了未注册的功能')));
      for (const element of overlays) element.style.setProperty('display', 'none', 'important');
      return overlays.length;
    });
    if (externalOverlays) warnings.push('FineReport licensing banner is outside FVS components; runtime screenshots may retain it because the engine can restore the overlay. Component captures isolate FVS widgets.');
    await page.screenshot({ path: path.join(output, 'fvs-components.png'), fullPage: false, animations: 'disabled' });
    let pageBackground;
    if (!/^(#|rgba?\(|transparent$)/.test(String(model.background))) {
      const hideWidgets = await page.addStyleTag({ content: '[data-id][data-type]{opacity:0!important}' });
      try {
        await page.screenshot({ path: path.join(assetDir, 'page-background.png'), omitBackground: true, animations: 'disabled' });
        pageBackground = 'assets/runtime/page-background.png';
      } finally { await hideWidgets.evaluate(element => element.remove()); }
    }
    console.log('Saved baseline; reading component text and geometry');

    const captured = await page.evaluate(() => {
      const records = [];
      for (const element of document.querySelectorAll('[data-id][data-type]')) {
        const rect = element.getBoundingClientRect();
        const style = getComputedStyle(element);
        if (rect.width < 1 || rect.height < 1 || style.visibility === 'hidden' || style.display === 'none') continue;
        if (element.dataset.type === 'd-group') continue;
        const runs = [];
        if (['d-text-title', 'd-text', 'd-workbook-x'].includes(element.dataset.type)) {
          const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
          const textNodes = [];
          let node;
          while ((node = walker.nextNode())) textNodes.push(node);
          for (const node of textNodes) {
            const parent = node.parentElement;
            if (!node.nodeValue.trim() || parent.closest('script,style,svg')) continue;
            const textStyle = getComputedStyle(parent);
            if (textStyle.visibility === 'hidden' || textStyle.display === 'none') continue;
            const range = document.createRange();
            range.selectNodeContents(node);
            const box = range.getBoundingClientRect();
            if (box.width < 0.1 || box.height < 0.1) continue;
            const marker = document.createElement('span');
            marker.style.cssText = 'display:inline-block;width:0;height:0;padding:0;margin:0;border:0;line-height:0;vertical-align:baseline;';
            parent.insertBefore(marker, node.nextSibling);
            const baseline = marker.getBoundingClientRect().y - rect.y;
            marker.remove();
            let opacity = 1;
            let gradient = textStyle.backgroundImage;
            let gradientOwner = parent;
            for (let ancestor = parent; ancestor; ancestor = ancestor.parentElement) {
              const ancestorStyle = getComputedStyle(ancestor);
              opacity *= Number(ancestorStyle.opacity);
              if ((!gradient || gradient === 'none') && ancestorStyle.backgroundImage.includes('gradient')) {
                gradient = ancestorStyle.backgroundImage;
                gradientOwner = ancestor;
              }
            }
            const gradientRect = gradientOwner.getBoundingClientRect();
            runs.push({ text: node.nodeValue, x: box.x - rect.x, y: box.y - rect.y,
              width: box.width, height: box.height, baseline, fontSize: textStyle.fontSize,
              fontFamily: textStyle.fontFamily, fontWeight: textStyle.fontWeight, fontStyle: textStyle.fontStyle,
              color: textStyle.color, letterSpacing: textStyle.letterSpacing, opacity,
              backgroundImage: gradient, gradientBox: { x: gradientRect.x - rect.x, y: gradientRect.y - rect.y,
                width: gradientRect.width, height: gradientRect.height },
              textFillColor: textStyle.webkitTextFillColor, textShadow: textStyle.textShadow });
          }
          if (element.dataset.type === 'd-workbook-x' && !runs.length) {
            for (const canvas of element.querySelectorAll('canvas')) {
              const box = canvas.getBoundingClientRect();
              const scaleX = box.width / canvas.width, scaleY = box.height / canvas.height;
              for (const drawn of window.__fvsCanvasText.get(canvas) || []) {
                runs.push({ ...drawn, x: box.x - rect.x + drawn.x * scaleX,
                  baseline: box.y - rect.y + drawn.baseline * scaleY, fontSize: drawn.fontSize * scaleY,
                  canvas_text: true });
              }
            }
          }
        }
        records.push({ id: element.dataset.id, type: element.dataset.type,
          rect: { x: rect.x, y: rect.y, width: rect.width, height: rect.height }, runs,
          rendered_text: element.innerText || '' });
      }
      return records;
    });
    const known = new Map(model.widgets.map(widget => [widget.id, widget]));
    const widgets = captured.filter(widget => known.has(widget.id) && !known.get(widget.id).hidden);
    console.log('Read ' + widgets.length + ' visible components; capturing assets');
    if (!widgets.length) throw new Error('Preview widget IDs do not match the provided FVS');
    const unknown = captured.filter(widget => !known.has(widget.id));
    if (unknown.length) warnings.push('Runtime includes IDs outside this FVS model: ' + unknown.map(widget => widget.id).join(','));

    for (let index = 0; index < widgets.length; index++) {
      const widget = widgets[index];
      if (widget.type === 'd-image' && known.get(widget.id).source_asset) {
        widget.material_origin = 'fvs-original';
        continue;
      }
      if (['d-text-title', 'd-text'].includes(widget.type)) {
        widget.render_mode = 'editable-text';
        continue;
      }
      const file = path.join(assetDir, widget.id + '.png');
      const allowed = await page.evaluate(({ id, x, y }) => {
        const target = [...document.querySelectorAll('[data-id][data-type]')].find(element => element.dataset.id === id);
        const main = target.closest('.duchamp-main');
        if (!main) throw new Error('No FVS drawing plane found');
        window.__fvsExportPlane = { main, style: main.getAttribute('style') };
        // Move the complete drawing plane without changing component layout or canvas size.
        main.style.setProperty('transform', 'translate(' + (-x) + 'px,' + (-y) + 'px)', 'important');
        main.style.setProperty('transform-origin', '0 0', 'important');
        return [...document.querySelectorAll('[data-id][data-type]')]
          .filter(element => element.contains(target) || target.contains(element)).map(element => element.dataset.id);
      }, { id: widget.id, x: widget.rect.x, y: widget.rect.y });
      const isolation = await page.addStyleTag({ content:
        '[data-id][data-type]:not(' + allowed.map(id => '[data-id="' + id + '"]').join(',') + '){opacity:0!important}' +
        'html,body,.reserve-adaptive-container-background,.adaptive-wrapper-background{background:transparent!important}' });
      try {
        await page.screenshot({ path: file, clip: { x: 0, y: 0, width: widget.rect.width, height: widget.rect.height },
          omitBackground: true, animations: 'disabled', timeout: 15000 });
        widget.visual = path.relative(output, file).split(path.sep).join('/');
        widget.render_mode = 'baked-native';
      } finally {
        await isolation.evaluate(element => element.remove());
        await page.evaluate(() => {
          const saved = window.__fvsExportPlane;
          if (saved.style === null) saved.main.removeAttribute('style');
          else saved.main.setAttribute('style', saved.style);
          delete window.__fvsExportPlane;
        });
      }
      if ((index + 1) % 20 === 0) console.log('processed ' + (index + 1) + '/' + widgets.length);
    }
    const overlays = await page.getByText('您使用了未注册的功能', { exact: false }).count().catch(() => 0);
    if (overlays) warnings.push('FineReport runtime displays an unregistered-feature overlay; full runtime screenshot retains it');
    const runtime = { source_sha256: model.source_sha256, captured_at: captureTime, timers_frozen: true,
      url: args.url, width: model.width, height: model.height, page_background: pageBackground,
      store_verification: storeVerification, widgets, warnings: [...new Set(warnings)] };
    await fs.writeFile(path.join(output, 'runtime.json'), JSON.stringify(runtime, null, 2), 'utf8');
    console.log(JSON.stringify({ widgets: widgets.length, text_runs: widgets.reduce((total, widget) => total + widget.runs.length, 0), warnings: runtime.warnings }));
  } finally { await browser.close(); }
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
