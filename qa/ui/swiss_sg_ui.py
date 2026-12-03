import re
from playwright.sync_api import sync_playwright,expect
HK='Swiss Re Asia Pte. Ltd., Hong Kong Branch (Facility)';SG='Swiss Re Asia Pte. Ltd. (Facility)'
def field(scope,page,label):return scope.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile(r'^\s*'+re.escape(label)+r'\s*$'))).first
def section(page,title):return page.locator('.el-collapse-item').filter(has=page.locator('.el-collapse-item__header',has_text=title)).first
def select(scope,page,label,value):
 field(scope,page,label).locator('.el-select__wrapper').first.click()
 page.locator('.el-select__popper[aria-hidden="false"] .el-select-dropdown__item').filter(has_text=value).first.click()
 page.keyboard.press('Escape');page.wait_for_timeout(400)
def setdate(scope,page,label,value):
 inp=field(scope,page,label).locator('.el-date-editor input').first;inp.fill(value);inp.press('Enter');page.keyboard.press('Escape');page.wait_for_timeout(600)
with sync_playwright() as pw:
 browser=pw.chromium.launch(headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://nginx/login');page.get_by_label('Username').fill('ui.admin');page.get_by_label('Password',exact=True).fill('Ui-Test-Pass-1');page.get_by_role('button',name='Sign in',exact=True).click();page.wait_for_url('**/dashboard')
 page.goto('http://nginx/cases');page.get_by_role('button',name='+ New case').click();card=page.locator('[data-testid="reinsurance-structure-section"]');select(card,page,'Reinsurance Type','Quota Share');select(card,page,'Insurance Type','Commercial General Liability')
 risk=section(page,'Risk Details');risk.wait_for();setdate(risk,page,'Effective Date','2026-12-31')
 security=section(page,'Schedule of Security');row=security.locator('.repeat-card').first;select(row,page,'Reinsurer',HK)
 expect(field(row,page,'Reinsurer')).to_contain_text('Hong Kong Branch');print('PASS 2026 Swiss CGL selects HK',flush=True)
 setdate(risk,page,'Effective Date','2027-01-01');expect(field(row,page,'Reinsurer')).to_contain_text(SG);print('PASS 2027 cutover switches to SG',flush=True)
 setdate(risk,page,'Effective Date','2026-12-31');expect(field(row,page,'Reinsurer')).to_contain_text('Hong Kong Branch');print('PASS date changed back switches to HK',flush=True)
 assert not errors,errors;print('4/4 Swiss SG browser checks passed',flush=True);browser.close()
