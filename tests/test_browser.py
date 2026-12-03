"""Optional Playwright smoke check for a running 景窗 local service.

Set SCENE_BROWSER_URL to the printed local address. The audit package also
contains the CDP scripts actually used on the development Windows machine.
"""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get('SCENE_BROWSER_URL', 'http://127.0.0.1:8765')
EDGE = os.environ.get('SCENE_EDGE', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=EDGE, headless=True)
    page = browser.new_page(viewport={'width':1440,'height':900})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(BASE)
    page.wait_for_load_state('networkidle')
    previous = page.locator('#items button').count()
    page.locator('#photo').set_input_files(ROOT/'assets/lake-demo.jpg')
    page.get_by_role('button', name='生成景深壁纸', exact=True).click()
    expect(page.locator('#controls')).to_be_visible(timeout=120_000)
    expect(page.locator('#items button')).to_have_count(previous+1)
    expect(page.locator('#surface')).to_be_visible()
    page.locator('#pause').click()
    first = page.locator('#surface').screenshot()
    page.wait_for_timeout(400)
    assert first == page.locator('#surface').screenshot(), 'paused canvas changed'
    page.locator('#original').click()
    expect(page.locator('#surface')).to_be_hidden()
    expect(page.locator('#still')).to_be_visible()
    page.locator('#original').click()
    page.locator('#pause').click()
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    print('PASS upload, real model, save, pause, original and narrow layout')
    browser.close()
