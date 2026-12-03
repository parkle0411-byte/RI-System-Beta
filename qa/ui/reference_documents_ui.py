"""Exercise latest-case navigation and independent leases in real browser tabs."""
from playwright.sync_api import sync_playwright, expect, TimeoutError as PlaywrightTimeoutError
import time

BASE = 'http://nginx'


def acquire_until(ready, button):
    """Click Acquire control until `ready` shows (2026-12-03). The workspace also takes control by itself (on entry, or when the
    other tab lets go), so the button can disappear between finding it and clicking it: a click that finds no button within
    1 second is not a failure, the loop just looks again. The caller still waits for `ready` afterwards."""
    for _ in range(20):
        if ready.count():
            return
        try:
            button.click(timeout=1000)
        except PlaywrightTimeoutError:
            pass
        time.sleep(.2)


def open_latest(page):
    page.locator('.nav-item', has_text='Account List').click()
    page.locator('.insured-preview-link', has_text='Reference QA Original').first.click()
    dialog = page.locator('.case-preview-dialog')
    expect(dialog.get_by_text('Reference QA Latest')).to_be_visible()
    expect(dialog.get_by_text('TW-REF-QA-01-E01')).to_be_visible()
    expect(dialog.get_by_text('2099-01-01')).to_be_visible()
    dialog.get_by_role('button', name='Open full case').click()
    expect(page.get_by_text('Endorsement · TW-REF-QA-01-E01', exact=False)).to_be_visible()


with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    context = browser.new_context(accept_downloads=True)
    first = context.new_page()
    first.goto(BASE + '/login')
    first.get_by_label('Username').fill('ui.admin')
    first.get_by_label('Password').fill('Ui-Test-Pass-1')
    first.get_by_role('button', name='Sign in').click()
    first.locator('.app-shell').wait_for()
    open_latest(first)
    first.get_by_role('tab', name='Documentation').click()
    ref = first.get_by_test_id('reference-documents')
    expect(ref.get_by_text('Reference documents in use by UI Admin.')).to_be_visible(timeout=15000)

    # A stale save must keep the typed reference visible for copying.
    first.get_by_role('tab', name='SOA / Transactions').click()
    first.get_by_test_id('case-edit-references').click()
    editor = first.locator('.el-dialog').filter(has_text='Edit Reconciliation References')
    statement = editor.locator('.el-form-item').filter(has_text='Statement No.').locator('input')
    statement.fill('UNSAVED-REFERENCE')
    def conflicting_save(route):
        if route.request.method == 'POST':
            return route.fulfill(status=409, content_type='application/json',
                                 body='{"error":"version_conflict","message":"Case changed."}')
        route.continue_()
    first.route('**/api/case-reconciliation-references', conflicting_save)
    editor.get_by_role('button', name='Save references').click()
    expect(editor.get_by_text('Your input is retained here.', exact=False)).to_be_visible()
    assert statement.input_value() == 'UNSAVED-REFERENCE'
    expect(statement).to_have_attribute('readonly', '')
    expect(editor.get_by_role('button', name='Save references')).to_be_disabled()
    editor.get_by_role('button', name='Cancel').click()
    first.unroute('**/api/case-reconciliation-references', conflicting_save)
    first.get_by_role('tab', name='Documentation').click()
    expect(ref.get_by_text('Reference documents in use by UI Admin.')).to_be_visible(timeout=15000)

    second = context.new_page()
    second.goto(BASE + '/cases')
    second.locator('.app-shell').wait_for()
    open_latest(second)
    expect(second.get_by_text('Read-only — UI Admin is using this case.')).to_be_visible()
    second.get_by_role('tab', name='SOA / Transactions').click()
    expect(second.get_by_test_id('case-edit-references')).to_be_disabled()
    second.get_by_role('tab', name='Documentation').click()
    other = second.get_by_test_id('reference-documents')
    expect(other.get_by_text('Read-only — UI Admin is using the shared document list.')).to_be_visible()
    third = context.new_page()
    third.goto(BASE + '/cases')
    third.locator('.app-shell').wait_for()
    third.locator('.insured-preview-link', has_text='Reference QA Renewal').first.click()
    third.locator('.case-preview-dialog').get_by_role('button', name='Open full case').click()
    expect(third.get_by_text('In use by UI Admin.')).to_be_visible(timeout=15000)
    third.get_by_role('tab', name='Documentation').click()
    renewal_ref = third.get_by_test_id('reference-documents')
    expect(renewal_ref.get_by_text('Read-only — UI Admin is using the shared document list.')).to_be_visible()
    ref.locator('input[type=file]').set_input_files([{'name': 'survey.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-test'}])
    ref.get_by_role('button', name='Upload selected files').click()
    expect(ref.get_by_role('cell', name='survey.pdf')).to_be_visible(timeout=15000)
    expect(other.get_by_role('cell', name='survey.pdf')).to_be_visible(timeout=15000)
    expect(renewal_ref.get_by_role('cell', name='survey.pdf')).to_be_visible(timeout=15000)
    third.close()
    with second.expect_download() as download:
        other.get_by_role('button', name='Download').first.click()
    assert download.value.suggested_filename == 'survey.pdf'

    first.get_by_role('tab', name='Overview').click()
    acquire_until(other.locator('input[type=file]'), other.get_by_role('button', name='Acquire control'))
    expect(other.locator('input[type=file]')).to_be_visible(timeout=15000)
    expect(second.get_by_text('Read-only — UI Admin is using this case.')).to_be_visible()
    first.get_by_role('button', name='Back to Account List').click()
    acquire_until(second.get_by_text('In use by UI Admin.'), second.get_by_role('button', name='Acquire control').first)
    expect(second.get_by_text('In use by UI Admin.')).to_be_visible(timeout=15000)
    second.get_by_role('tab', name='Documentation').click()
    resumable = second.get_by_test_id('reference-documents')
    expect(resumable.locator('input[type=file]')).to_be_visible(timeout=15000)
    resumable.locator('input[type=file]').set_input_files([
        {'name': 'resume-first.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-first'},
        {'name': 'resume-second.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-second'},
    ])
    attempts = {'stages': 0}
    def interrupt_second(route):
        data = route.request.post_data_json or {}
        if data.get('action') == 'stage':
            attempts['stages'] += 1
            if attempts['stages'] == 2:
                return route.abort('failed')
        route.continue_()
    second.route('**/api/reference-documents', interrupt_second)
    resumable.get_by_role('button', name='Upload selected files').click()
    expect(resumable.get_by_text('Uploaded and awaiting batch completion', exact=False)).to_be_visible(timeout=15000)
    for _ in range(100):
        if attempts['stages'] == 2:
            break
        time.sleep(.1)
    assert attempts['stages'] == 2
    second.unroute('**/api/reference-documents', interrupt_second)
    second.reload()
    second.locator('.app-shell').wait_for()
    open_latest(second)
    second.get_by_role('tab', name='Documentation').click()
    resumed = second.get_by_test_id('reference-documents')
    acquire_until(resumed.get_by_text('Unfinished upload batches'), resumed.get_by_role('button', name='Acquire control'))
    expect(resumed.get_by_text('Unfinished upload batches')).to_be_visible(timeout=15000)
    resumed.get_by_role('button', name='Resume batch').click()
    resumed.get_by_label('Reselect resume-second.pdf').set_input_files(
        {'name': 'resume-second.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-second'})
    resumed.get_by_role('button', name='Upload selected files').click()
    expect(resumed.get_by_role('cell', name='resume-first.pdf')).to_be_visible(timeout=15000)
    expect(resumed.get_by_role('cell', name='resume-second.pdf')).to_be_visible(timeout=15000)
    second.screenshot(path='out/reference-documents.png', full_page=True)
    manual = context.new_page()
    manual.goto(BASE + '/cases')
    manual.locator('.app-shell').wait_for()
    manual.locator('.insured-preview-link', has_text='Reference QA Manual Renew').first.click()
    manual.locator('.case-preview-dialog').get_by_role('button', name='Open full case').click()
    manual.get_by_role('tab', name='Documentation').click()
    manual_ref = manual.get_by_test_id('reference-documents')
    expect(manual_ref.locator('input[type=file]')).to_be_visible(timeout=15000)
    expect(manual_ref.get_by_text('The renewal relationship needs review.', exact=False)).to_have_count(0)
    manual.close()
    print('Reference documents browser checks passed: latest case, independent locks, download, control, and interrupted batch resume')
    context.close()
    browser.close()
