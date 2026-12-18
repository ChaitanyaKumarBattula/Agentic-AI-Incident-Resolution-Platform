"""Real browser acceptance smoke; local disposable SQLite, mock provider, no external services."""
import os, json, secrets, tempfile, subprocess, socket, time, urllib.request, sys, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

def main():
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    with tempfile.TemporaryDirectory() as tmp:
        env={**os.environ,'P05_USERS_JSON':json.dumps([{'id':'DemoEngineer','role':'HR01','token':secrets.token_hex(32)},{'id':'Approver123','role':'HR02','token':secrets.token_hex(32)}]),'P05_DEMO_LOGIN':'1','P05_ENABLE_FIXTURE_UI':'1','P05_STORE':'sqlite','P05_SQLITE_PATH':str(Path(tmp)/'smoke.sqlite'),'P05_RETRIEVAL_BACKEND':'memory','P05_DIAGNOSTIC_TRANSPORT':'direct','P05_REASONING_PROVIDER':'mock','P05_MODEL_ORIGIN':'supplied'}
        env.update(P05_DEMO_USER_ID='DemoEngineer',P05_OPERATOR_PASSWORD='DemoOnly123');env.pop('P05_APPROVER_PASSWORD',None)
        with open('reports/v9-browser-server.log','w',encoding='utf-8') as log:
            proc=subprocess.Popen([sys.executable,'-m','uvicorn','src.api:app','--host','127.0.0.1','--port',str(port)],env=env,stdout=log,stderr=subprocess.STDOUT)
            try:
                for _ in range(100):
                    if proc.poll() is not None:raise RuntimeError('server exited')
                    try:
                        with urllib.request.urlopen(url,timeout=1) as r:
                            if r.status==200:break
                    except OSError:time.sleep(.15)
                else:raise RuntimeError('server startup timed out')
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=shutil.which('chromium') or None,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':1000});page.set_default_timeout(15000);page.goto(url)
                    page.locator('#loginToggle').click();page.locator('#username').fill('DemoEngineer');page.locator('#password').fill('DemoOnly123');page.get_by_role('button',name='Sign in').click();expect(page.locator('#homePage')).to_be_visible();print('PASS: login and home')
                    page.screenshot(path='reports/v9-home-browser.png',full_page=True)
                    page.locator('#homePage [data-page=manual]').click();expect(page.locator('#fixture')).to_be_enabled();expect(page.locator('#investigate')).to_be_disabled();expect(page.locator('#cancel')).to_be_disabled();page.locator('#fault').select_option('INC001');page.locator('#fixture').click();expect(page.locator('#result')).to_contain_text('IN PROGRESS');expect(page.locator('#fixture')).to_be_disabled();expect(page.locator('#investigate')).to_be_enabled();page.locator('#investigate').click();expect(page.locator('#result')).to_contain_text('PENDING APPROVAL');print('PASS: manual reporting')
                    def approve():
                        expect(page.locator('#approve')).to_be_enabled();page.locator('#approve').click();expect(page.locator('#execute')).to_be_enabled();page.locator('#execute').click();expect(page.locator('#result')).to_contain_text('RESOLVED')
                    approve();print('PASS: manual approval and resolution')
                    expect(page.locator('#fixture')).to_be_enabled();page.locator('#fixture').click();expect(page.locator('#investigate')).to_be_enabled();page.locator('#cancel').click();expect(page.locator('#result')).to_have_text('No active incident.');expect(page.locator('#fixture')).to_be_enabled();expect(page.locator('#investigate')).to_be_disabled();expect(page.locator('#cid')).to_have_value('');print('PASS: manual cancellation resets controls and report')
                    page.locator('nav [data-page=auto]').click();expect(page.locator('#healthMetrics .health-tile')).to_have_count(6);expect(page.locator('#result')).to_contain_text('PENDING APPROVAL',timeout=45000);expect(page.locator('#result')).to_contain_text('AUTO_DETECTED');expect(page.locator('#healthMetrics .health-tile.bad')).to_have_count(1);print('PASS: automatic detection and dashboard update')
                    page.screenshot(path='reports/v9-auto-browser.png',full_page=True)
                    approve();expect(page.locator('#healthMetrics .health-tile.bad')).to_have_count(0,timeout=10000);print('PASS: recovery visible on health monitor')
                    page.locator('nav [data-page=home]').click();expect(page.locator('#homePage')).to_be_visible();page.locator('#logout').click();expect(page.locator('#loginPage')).to_be_visible();print('PASS: navigation and logout')
                    browser.close()
            finally:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
if __name__=='__main__':main()
