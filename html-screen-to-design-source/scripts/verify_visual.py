#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 渲染 SVG 与 HTML 原图逐像素对比。用法: python verify_visual.py --html ... --page ry_key --svg out/01-ry-key/design.svg --slug 01-ry-key
import argparse, json
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image, ImageChops
import numpy as np

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

VENDOR = Path(__file__).resolve().parent / 'vendor'
VENDOR_MAP = [('cdn.tailwindcss.com','tailwind.js'), ('chart.js','chart.umd.js'), ('lucide','lucide.min.js')]

def _route(route):
    url = route.request.url
    for key, fname in VENDOR_MAP:
        if key in url and (VENDOR / fname).exists():
            route.fulfill(path=str(VENDOR / fname), content_type='application/javascript'); return
    route.continue_()

def html_shot(browser, html, pid, H, out):
    page = browser.new_page(viewport={'width':2000,'height':H+320}, device_scale_factor=1)
    page.route('**/*', _route)
    page.goto(Path(html).resolve().as_uri(), wait_until='load', timeout=120000)
    page.wait_for_timeout(1200)
    page.evaluate("()=>{ if(window.Chart){ try{Chart.defaults.animation=false;}catch(e){} try{Chart.defaults.animations=false;}catch(e){} } }")
    page.evaluate("(id)=>{ if(typeof navigateTo==='function') navigateTo(id); }", pid)
    page.wait_for_timeout(300)
    page.evaluate("()=>{ document.getElementById('stage-scaler').style.transform='none'; window.scrollTo(0,0); }")
    page.wait_for_timeout(1800)
    page.query_selector('#screen-canvas').screenshot(path=str(out))
    page.close()

def svg_shot(browser, svg, W, H, out):
    page = browser.new_page(viewport={'width':W,'height':H}, device_scale_factor=1)
    page.goto(Path(svg).resolve().as_uri(), wait_until='load', timeout=60000)
    page.wait_for_timeout(800)
    page.screenshot(path=str(out), clip={'x':0,'y':0,'width':W,'height':H})
    page.close()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--html', required=True)
    ap.add_argument('--page', required=True)
    ap.add_argument('--svg', required=True)
    ap.add_argument('--slug', required=True)
    ap.add_argument('--browser', default=CHROME)
    args = ap.parse_args()
    outdir = Path(args.svg).parent
    hp = outdir / 'html_ref.png'; sp = outdir / 'svg_render.png'; dp = outdir / 'diff.png'
    # get H from svg
    import re
    svgtxt = Path(args.svg).read_text(encoding='utf-8')
    W = int(float(re.search(r'width="([\d.]+)"', svgtxt).group(1)))
    H = int(float(re.search(r'height="([\d.]+)"', svgtxt).group(1)))
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, executable_path=args.browser,
                              args=['--allow-file-access-from-files','--hide-scrollbars','--force-color-profile=srgb'])
        html_shot(b, args.html, args.page, H, hp)
        svg_shot(b, args.svg, W, H, sp)
        b.close()
    a = Image.open(hp).convert('RGB'); c = Image.open(sp).convert('RGB')
    if a.size != c.size:
        c = c.resize(a.size)
    na = np.asarray(a).astype(np.int16); nc = np.asarray(c).astype(np.int16)
    diff = np.abs(na-nc).max(axis=2)
    strong = (diff > 40)
    ratio = strong.mean()*100
    # 保存差异热图
    hm = np.zeros((*diff.shape,3), dtype=np.uint8); hm[...,0] = np.clip(diff,0,255)
    Image.fromarray(hm).save(dp)
    print(f'{args.slug}: W={W} H={H} strong-diff-pixels={ratio:.3f}%  meanDiff={diff.mean():.2f}')
    print(f'  html_ref={hp.name} svg_render={sp.name} diff={dp.name}')

if __name__ == '__main__':
    main()
