"""Property XOL entry and draft persistence in the isolated browser environment."""
import re
from playwright.sync_api import sync_playwright, expect

def field(page, label):
    return page.locator('.el-form-item').filter(has=page.locator('.el-form-item__label', has_text=re.compile(r'^\s*' + re.escape(label) + r'\s*$'))).first

def pick(page, label, value):
    field(page, label).locator('.el-select__wrapper').first.click()
    page.locator('.el-select__popper[aria-hidden="false"] .el-select-dropdown__item').filter(has_text=value).first.click()

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    page.goto('http://nginx/login')
    page.get_by_label('Username').fill('ui.sales')
    page.get_by_label('Password').fill('Ui-Test-Pass-1')
    page.get_by_role('button', name='Sign in').click()
    page.locator('.app-shell').wait_for()
    page.locator('.nav-item', has_text='Account List').click()
    page.get_by_role('button', name='+ New case').click()
    pick(page, 'Reinsurance Type', 'Excess of Loss')
    pick(page, 'Insurance Type', 'Property')
    item = field(page, 'Limit of Liability')
    expect(item.get_by_text('xs', exact=True)).to_be_visible()
    inputs = item.locator('input')
    assert inputs.count() == 2, inputs.count()
    inputs.nth(0).fill('20000000')
    inputs.nth(0).press('Tab')
    inputs.nth(1).fill('15000000')
    inputs.nth(1).press('Tab')
    expect(field(page, 'Underlying Limits')).to_contain_text('15,000,000')
    page.get_by_text('Draft saved automatically').first.wait_for(timeout=30000)
    inputs.nth(1).fill('0')
    inputs.nth(1).press('Tab')
    expect(field(page, 'Underlying Limits')).to_have_count(0)
    print('PASS Property XOL limit inputs, underlying display and draft autosave')
    pick(page, 'Reinsurance Type', 'Quota Share')
    expect(field(page, 'Limit of Liability').get_by_text('xs', exact=True)).to_have_count(0)
    pick(page, 'Reinsurance Type', 'Excess of Loss')
    expect(field(page, 'Limit of Liability').get_by_text('xs', exact=True)).to_be_visible()
    page.get_by_text('Draft saved automatically').first.wait_for(timeout=30000)
    print('PASS Property Draft switches between QS and XOL')
    browser.close()
