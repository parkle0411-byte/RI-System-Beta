"""CGL XOL draft form smoke test against the isolated UI environment."""
import re
from playwright.sync_api import sync_playwright, expect

def field(page,label):
    return page.locator('.el-form-item').filter(has=page.locator('.el-form-item__label',has_text=re.compile(r'^\s*'+re.escape(label)+r'\s*$'))).first
def pick(page,label,value):
    field(page,label).locator('.el-select__wrapper').first.click()
    page.locator('.el-select__popper[aria-hidden="false"] .el-select-dropdown__item').filter(has_text=value).first.click()
def fill(page,label,value):
    item=field(page,label).locator('input, textarea').first;item.fill(value);item.press('Tab')

with sync_playwright() as p:
    browser=p.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':900})
    page.goto('http://nginx/login');page.get_by_label('Username').fill('ui.sales');page.get_by_label('Password').fill('Ui-Test-Pass-1');page.get_by_role('button',name='Sign in').click();page.locator('.app-shell').wait_for()
    page.locator('.nav-item',has_text='Account List').click();page.get_by_role('button',name='+ New case').click()
    pick(page,'Reinsurance Type','Excess of Loss');pick(page,'Insurance Type','Commercial General Liability')
    expect(field(page,'Currency')).to_contain_text('USD')
    expect(field(page,'Underlying Limits')).to_be_visible()
    assert field(page,'Aggregate Limit').count()==0
    assert page.get_by_text('Underlying Policy Deductible',exact=True).count()==1
    fill(page,'Original Insured (EN)','UI CGL XOL Draft')
    fill(page,'Limit of Indemnity','20000000');fill(page,'Underlying Limits','10000000')
    page.get_by_role('button',name='+ Add Sub-Limit').click()
    page.get_by_role('button',name='+ Add another retention').click()
    expect(page.get_by_text('Underlying Policy Self-Insured Retention',exact=True)).to_be_visible()
    deductible=page.get_by_test_id('xol-deductible');sir=page.get_by_test_id('xol-sir')
    deductible.locator('input').first.fill('100000');deductible.locator('input').first.press('Tab')
    sir.locator('input').first.fill('12000000');sir.locator('input').first.press('Tab')
    deductible.get_by_role('button',name='Remove').click()
    expect(page.get_by_test_id('xol-deductible')).to_have_count(0)
    assert 'Self-Insured Retention' in field(page,'Underlying Limits basis').inner_text()
    page.get_by_role('button',name='+ Add another retention').click()
    assert page.get_by_test_id('xol-deductible').locator('input').first.input_value().replace(',','')=='100000'
    pick(page,'Underlying Limits basis','any one claim')
    page.get_by_text('Draft saved automatically').first.wait_for(timeout=20000)
    pick(page,'Currency','TWD')
    dialog=page.get_by_role('dialog').filter(has_text='Change currency');expect(dialog).to_be_visible()
    assert 'Limit of Indemnity' in dialog.inner_text() and 'Underlying Limits' in dialog.inner_text()
    dialog.get_by_role('button',name='Cancel').click()
    expect(field(page,'Currency')).to_contain_text('USD')
    assert field(page,'Limit of Indemnity').locator('input').first.input_value().replace(',','')=='20000000'
    pick(page,'Currency','TWD');page.get_by_role('dialog').filter(has_text='Change currency').get_by_role('button',name='Change and clear').click()
    assert not field(page,'Limit of Indemnity').locator('input').first.input_value()
    assert not page.get_by_test_id('xol-deductible').locator('input').first.input_value()
    print('PASS CGL XOL defaults, retentions, restore, sublimits, autosave and currency confirmation')
    browser.close()
