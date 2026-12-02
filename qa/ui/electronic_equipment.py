"""Check Electronic Equipment QS entry and draft persistence in a browser."""
import re
from playwright.sync_api import sync_playwright, expect


def pick(page, label, value):
    field = page.locator('.el-form-item').filter(has=page.locator('.el-form-item__label', has_text=re.compile(r'^\s*' + re.escape(label) + r'\s*$'))).first
    field.locator('.el-select__wrapper').first.click()
    page.locator('.el-select__popper[aria-hidden="false"] .el-select-dropdown__item').filter(has_text=value).first.click()


with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto('http://nginx/login')
    page.get_by_label('Username').fill('ui.sales')
    page.get_by_label('Password').fill('Ui-Test-Pass-1')
    page.get_by_role('button', name='Sign in').click()
    page.locator('.app-shell').wait_for()
    page.locator('.nav-item', has_text='Account List').click()
    page.get_by_role('button', name='+ New case').click()
    pick(page, 'Reinsurance Type', 'Quota Share')
    pick(page, 'Insurance Type', 'Electronic Equipment')
    expect(page.get_by_role('heading', name='Coverage & Sum Insured')).to_be_visible()
    expect(page.get_by_role('heading', name='Occupation & Construction')).to_have_count(0)
    type_field = page.locator('.el-form-item').filter(has=page.locator('.el-form-item__label', has_text=re.compile(r'^\s*Type\s*$'))).first
    expect(type_field.locator('textarea')).to_have_value('Electronic Equipment')
    expect(type_field.locator('textarea')).to_be_disabled()
    expect(type_field).to_contain_text('Facultative Reinsurance')
    subject = page.locator('.el-form-item').filter(has=page.locator('.el-form-item__label', has_text=re.compile(r'^\s*Subject Matter Insured\s*$'))).locator('textarea')
    subject.fill('Battery Energy Storage System')
    first = page.locator('[data-section="sumInsured"] .sum-row').first
    first.get_by_placeholder('Amount > 0 *').fill('27492000')
    first.get_by_placeholder('Amount > 0 *').press('Tab')
    rows = page.locator('[data-section="sumInsured"] .sum-row')
    expect(rows).to_have_count(4)
    expect(rows.nth(1)).to_contain_text('Loss of External Data Storage Media')
    expect(rows.nth(2)).to_contain_text('Computer Extra Expenses')
    expect(rows.nth(3)).to_contain_text('Business Interruption Insurance')
    with page.expect_response(lambda response: '/api/cases' in response.url and response.request.method in ('POST', 'PUT') and '"amount":12345' in (response.request.post_data or '').replace(' ', ''), timeout=30000) as saved:
        rows.nth(1).get_by_text('Covered', exact=True).click()
        rows.nth(1).get_by_placeholder('Amount > 0 *').fill('12345')
        rows.nth(1).get_by_placeholder('Amount > 0 *').press('Tab')
    assert saved.value.ok, saved.value.status
    page.reload()
    expect(subject).to_have_value('Battery Energy Storage System', timeout=30000)
    expect(rows.first.get_by_placeholder('Amount > 0 *')).to_have_value('27,492,000')
    expect(rows.nth(1).locator('.el-checkbox')).to_have_class(re.compile('is-checked'))
    expect(rows.nth(1).get_by_placeholder('Amount > 0 *')).to_have_value('12,345')
    subject.fill('Computer Extra Expenses')
    rows.nth(2).get_by_text('Covered', exact=True).click()
    with page.expect_response(lambda response: '/api/cases' in response.url and response.request.method in ('POST', 'PUT') and '"amount":456' in (response.request.post_data or '').replace(' ', ''), timeout=30000) as saved:
        rows.nth(2).get_by_placeholder('Amount > 0 *').fill('456')
        rows.nth(2).get_by_placeholder('Amount > 0 *').press('Tab')
    assert saved.value.ok, saved.value.status
    page.reload()
    expect(subject).to_have_value('Computer Extra Expenses', timeout=30000)
    expect(rows.first.get_by_placeholder('Amount > 0 *')).to_have_value('27,492,000')
    expect(rows.nth(2).get_by_placeholder('Amount > 0 *')).to_have_value('456')
    assert not errors, errors
    print('PASS Electronic Equipment coverage entry and draft persistence')
    browser.close()
