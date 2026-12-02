"""Exercise a linked Oversea renewal through the browser in isolated QA."""
from pathlib import Path

exec(Path('/ui/oversea_business.py').read_text().split('with sync_playwright() as pw:')[0])
with sync_playwright() as pw:
 browser=pw.chromium.launch(headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':1100});errors=[]
 page.on('pageerror',lambda error:errors.append(str(error)))
 page.goto('http://nginx/login');page.get_by_label('Username').fill('ui.admin');page.get_by_label('Password',exact=True).fill('Ui-Test-Pass-1');page.get_by_role('button',name='Sign in',exact=True).click();page.wait_for_url('**/dashboard')
 page.goto('http://nginx/cases?case=dd1d9592-429f-45c0-9000-000000000101')
 button=page.get_by_role('button',name='Create renewal',exact=True);expect(button).to_be_visible();button.click()
 page.locator('.el-message-box:visible').get_by_role('button',name='Create draft',exact=True).click()
 expect(page.get_by_test_id('oversea-business-form')).to_be_visible()
 expect(field(page,'New / Renew')).to_contain_text('Renew');check('linked renewal is classified as Renew')
 expect(field(page,'New / Renew').locator('.el-select__wrapper')).to_have_class(re.compile('is-disabled'));check('linked classification is locked')
 expect(page.get_by_label('Policy effective date',exact=True)).to_have_value('2050-01-01');expect(page.get_by_label('Policy expiration date',exact=True)).to_have_value('2051-01-01');check('renewal dates follow prior policy')
 check('full-period premium is prefilled',float(field(page,'100% Premium').locator('input').last.input_value().replace(',',''))==100000)
 expect(field(page,'Receipt / Payment Date').locator('input')).to_have_value('');check('receipt date is not copied')
 field(page,'100% Premium').locator('input').last.fill('110000')
 with page.expect_response(lambda r:r.url.endswith('/api/cases') and r.request.method=='PUT') as saved:page.get_by_role('button',name='Save changes',exact=True).last.click()
 check('renewal draft saves',saved.value.status==200);uid=saved.value.json()['case']['caseUid'];case=request(page,'/api/cases?caseUid='+uid,None,'GET')['body']['case']
 check('saved renewal keeps its verified source',case['payload']['newOrRenew']=='Renew' and case['payload']['renewedFromTwRef']=='TWFA4901999')
 check('manually adjusted premium persists',float(case['payload']['originalPremium'])==110000)
 check('no browser errors',not errors)
 Path('out/oversea-renewal-ui.json').write_text(json.dumps({'passed':True,'checks':checks,'consoleErrors':errors},indent=2));print(str(len(checks))+' passed Oversea renewal UI checks');browser.close()
