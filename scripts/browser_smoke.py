"""Optional real Chromium browser smoke test. Requires Playwright and Chromium.
Uses disposable SQLite database and generated temporary credentials; no external URL.
"""
import os, secrets, tempfile, subprocess, socket, time, urllib.request, sys, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

def main():
    op,ap=secrets.token_hex(24),secrets.token_hex(24)
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    with tempfile.TemporaryDirectory() as tmp:
        env={**os.environ,'P05_OPERATOR_TOKEN':op,'P05_APPROVER_TOKEN':ap,'P05_ENABLE_FIXTURE_UI':'1','P05_STORE':'sqlite','P05_SQLITE_PATH':str(Path(tmp)/'smoke.sqlite'),'P05_DIAGNOSTIC_TRANSPORT':'direct','P05_MODEL_ORIGIN':'supplied'};env.pop('P05_USERS_JSON',None)
        with open('reports/v3-browser-server.log','w',encoding='utf-8') as log:
            proc=subprocess.Popen([sys.executable,'-m','uvicorn','src.api:app','--host','127.0.0.1','--port',str(port)],env=env,stdout=log,stderr=subprocess.STDOUT)
            try:
                for _ in range(80):
                    if proc.poll() is not None:raise RuntimeError('server exited')
                    try:
                        with urllib.request.urlopen(url,timeout=1) as r:
                            if r.status==200:break
                    except OSError:time.sleep(.15)
                else:raise RuntimeError('server startup timed out')
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=shutil.which('chromium') or None,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1280,'height':1000});page.set_default_timeout(10000);page.goto(url+'/legacy')
                    page.locator('#token').fill(op);page.locator('#verify').click();expect(page.locator('#fixturePanel')).to_be_visible()
                    page.locator('#desc').fill('Manual report without connected telemetry');page.locator('#create').click();expect(page.locator('#result')).to_contain_text('IN PROGRESS');page.locator('#investigate').click();expect(page.locator('#result')).to_contain_text('ESCALATED');print('PASS: manual report with no telemetry escalated')
                    page.locator('#fixture').click();expect(page.locator('#result')).to_contain_text('v3_isolated_fixture');page.locator('#investigate').click();expect(page.locator('#result')).to_contain_text('PENDING APPROVAL');print('PASS: fixture diagnosis and plan')
                    page.locator('#list').click();expect(page.locator('#assignee')).to_have_value('local-approver');page.locator('#assign').click();expect(page.locator('#result')).to_contain_text('approver assigned');page.locator('#approverToken').fill(ap);page.locator('#approve').click();expect(page.locator('#execute')).to_be_enabled();page.locator('#execute').click();expect(page.locator('#result')).to_contain_text('RESOLVED');expect(page.locator('#result')).to_contain_text('Sustained stability: NOT VERIFIED');expect(page.locator('#result')).to_contain_text('AG10 Verification');print('PASS: distinct human approval, fixture execution and independent probe report')
                    page.locator('#token').fill('');page.locator('#approverToken').fill('');page.screenshot(path='reports/v3-dashboard-browser.png',full_page=True);browser.close()
            finally:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
if __name__=='__main__':main()
