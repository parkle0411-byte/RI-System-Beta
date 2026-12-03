"""User feedback layer (2026-12-03): busy buttons, friendly errors, unsaved-dialog guard, retry banner, remembered filters, copy button.
Runs in the disposable UI stack; requests are held/faked in the browser only, no data is changed.
Each check proves the promised property, not only that an element exists."""
import re
from playwright.sync_api import sync_playwright
BASE = "http://nginx"; PASSWORD = "Ui-Test-Pass-1"
checks = []
def check(name, ok, detail=''):
    assert ok, (name, detail)
    checks.append(name); print('PASS ' + name, flush=True)
errors = []

def login(page, user):
    page.goto(BASE + "/login"); page.get_by_label("Username").fill(user); page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click(); page.wait_for_selector(".app-shell")

def open_password_dialog(page):
    page.get_by_role("button", name="Change password").first.click()
    page.wait_for_selector(".review-dialog")
    page.get_by_label("Current password").fill("wrong-current-1")
    page.get_by_label("New password", exact=True).fill("Brand-New-Pass-9")
    page.get_by_label("Confirm new password").fill("Brand-New-Pass-9")

def toast_texts(page): return page.locator(".el-message").all_inner_texts()

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 900}); page = ctx.new_page(); page.set_default_timeout(30000)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    login(page, "ui.admin")
    page.goto(BASE + "/personnel"); page.wait_for_selector(".app-shell")

    # 1. busy button: the clicked button locks while the write is in flight, a second click sends nothing, it unlocks afterwards
    posts = []; held = []
    def hold(route, req):
        if req.method == "POST" and "/api/auth/change-password" in req.url: posts.append(req.url); held.append(route)
        else: route.continue_()
    page.route("**/api/**", hold)
    open_password_dialog(page)
    btn = page.get_by_role("button", name="Update password")
    btn.click()
    page.wait_for_function("() => document.querySelector('.el-button.ri-busy')")
    check("busy: the clicked button shows the busy state while the request is in flight", btn.evaluate("e => e.classList.contains('ri-busy') && e.getAttribute('aria-busy') === 'true'"))
    page.screenshot(path="/ui/out/feedback-busy.png")
    btn.click(force=True); btn.click(force=True); page.wait_for_timeout(300)
    check("busy: extra clicks while busy send no second request", len(posts) == 1, posts)
    # 2. failure with only a status code: the message tells what happened and what to do, not 'HTTP 500'
    held[0].fulfill(status=500, content_type="application/json", body="{}")
    page.wait_for_selector(".el-message--error")
    msg = " ".join(toast_texts(page))
    check("messages: a bare HTTP 500 is replaced by a plain explanation with a next step", "HTTP 500" not in msg and "try again" in msg.lower() and "System Administrator" in msg, msg)
    check("busy: the button is released after the request ends (failure)", not btn.evaluate("e => e.classList.contains('ri-busy')"))
    page.unroute("**/api/**", hold)
    # network failure
    page.route("**/api/auth/change-password", lambda route, req: route.abort())
    btn.click(); page.wait_for_function("() => [...document.querySelectorAll('.el-message--error')].some(e => /Could not reach the server/.test(e.textContent))")
    check("messages: a dropped connection says the server could not be reached", True)
    check("busy: the button is released after a network failure", page.wait_for_function("() => !document.querySelector('.el-button.ri-busy')") is not None)
    page.unroute("**/api/auth/change-password")
    page.keyboard.press("Escape"); page.wait_for_timeout(300)

    # 5. unsaved dialog guard (a dialog without passwords): untouched closes freely; edited asks first, Keep editing keeps it, Discard closes
    page.reload(); page.wait_for_selector(".app-shell")
    page.get_by_role("button", name=re.compile(r"\+ Add (personnel|subordinate)")).first.click()
    dlg = page.locator(".master-dialog:visible").first; dlg.wait_for()
    dlg.locator(".el-dialog__headerbtn").click(); page.wait_for_timeout(500)
    check("dialog guard: closing an untouched dialog needs no confirmation", page.locator(".el-message-box").count() == 0 and page.locator(".master-dialog:visible").count() == 0)
    page.get_by_role("button", name=re.compile(r"\+ Add (personnel|subordinate)")).first.click()
    dlg = page.locator(".master-dialog:visible").first; dlg.wait_for()
    dlg.get_by_label("Name", exact=True).fill("Draft Person")
    dlg.locator(".el-dialog__headerbtn").click(); page.wait_for_selector(".el-message-box")
    check("dialog guard: closing an edited dialog asks before discarding", "unsaved" in page.locator(".el-message-box").inner_text().lower() or "not saved" in page.locator(".el-message-box").inner_text().lower())
    page.screenshot(path="/ui/out/feedback-dialog-guard.png")
    page.get_by_role("button", name="Keep editing").click(); page.wait_for_timeout(400)
    check("dialog guard: Keep editing leaves the dialog open with the typed text", page.locator(".master-dialog:visible").count() == 1 and dlg.get_by_label("Name", exact=True).input_value() == "Draft Person")
    dlg.locator(".el-dialog__headerbtn").click(); page.wait_for_selector(".el-message-box")
    page.get_by_role("button", name="Discard").click(); page.wait_for_timeout(600)
    check("dialog guard: Discard closes the dialog", page.locator(".master-dialog:visible").count() == 0)
    page.get_by_role("button", name=re.compile(r"\+ Add (personnel|subordinate)")).first.click()
    dlg = page.locator(".master-dialog:visible").first; dlg.wait_for()
    check("dialog guard: reopening starts clean (the old edit is not remembered)", dlg.get_by_label("Name", exact=True).input_value() == "")
    dlg.locator(".el-dialog__headerbtn").click(); page.wait_for_timeout(500)
    check("dialog guard: a reopened untouched dialog closes without asking", page.locator(".el-message-box").count() == 0)

    # 9. failed load: banner explains and Retry reloads the page's data
    mode = {"fail": True}
    def dash(route, req):
        if req.method == "GET" and re.search(r"/api/dashboard($|\?)", req.url) and mode["fail"]: route.fulfill(status=500, content_type="application/json", body="{}")
        else: route.continue_()
    page.route("**/api/**", dash)
    page.goto(BASE + "/dashboard"); page.wait_for_selector("[data-testid=retry-load]")
    banner = page.locator(".el-alert--error").first.inner_text()
    check("retry: a failed page load shows a plain explanation and a Retry button", "HTTP 500" not in banner and "Retry" in banner, banner)
    page.screenshot(path="/ui/out/feedback-retry.png")
    mode["fail"] = False
    page.get_by_test_id("retry-load").click(); page.wait_for_selector(".rdash")
    page.wait_for_function("() => !document.querySelector('[data-testid=retry-load]') && document.querySelector('.rdash')")
    check("retry: Retry reloads the data and the banner goes away", page.locator("[data-testid=retry-load]").count() == 0)
    page.unroute("**/api/**", dash)

    # 14. remembered filters / sort, per user and per browser only
    page.goto(BASE + "/cases"); page.wait_for_selector("[data-testid=account-list-table]")
    check("filters: no badge while nothing is filtered", page.locator("[data-testid=filter-chip]").count() == 0)
    page.locator(".status-filter").click(); page.get_by_role("option", name="Draft").click()
    page.wait_for_selector("[data-testid=filter-chip]")
    check("filters: the badge counts the applied filter", page.locator("[data-testid=filter-chip] b").inner_text() == "1")
    page.locator("[data-testid=account-list-table] th", has_text="Insured (EN)").locator(".caret-wrapper").click()
    page.wait_for_timeout(500)
    page.goto(BASE + "/dashboard"); page.wait_for_selector(".rdash"); page.goto(BASE + "/cases"); page.wait_for_selector("[data-testid=account-list-table]")
    check("filters: the status filter is still Draft after leaving and coming back", "Draft" in page.locator(".status-filter").inner_text() and page.locator("[data-testid=filter-chip]").count() == 1)
    check("filters: the sort order is still applied after coming back", page.locator("[data-testid=account-list-table] th.ascending, [data-testid=account-list-table] th.descending").count() >= 1)
    page.reload(); page.wait_for_selector("[data-testid=account-list-table]")
    check("filters: they survive a full page reload", "Draft" in page.locator(".status-filter").inner_text())
    page.screenshot(path="/ui/out/feedback-filters.png")
    # another user on the same browser must not see them
    page.get_by_role("button", name="Log out").click(); page.wait_for_selector("input")
    login(page, "ui.finance"); page.goto(BASE + "/cases"); page.wait_for_selector("[data-testid=account-list-table], .app-shell")
    page.wait_for_timeout(500)
    if page.locator(".status-filter").count():
        check("filters: another user on the same browser starts with the default filter", "All statuses" in page.locator(".status-filter").inner_text() and page.locator("[data-testid=filter-chip]").count() == 0)
    page.get_by_role("button", name="Log out").click(); page.wait_for_selector("input")
    login(page, "ui.admin"); page.goto(BASE + "/cases"); page.wait_for_selector("[data-testid=account-list-table]")
    check("filters: the first user's filter is still there after the other user used the browser", "Draft" in page.locator(".status-filter").inner_text())
    page.locator("[data-testid=filter-chip] button").click(); page.wait_for_timeout(400)
    check("filters: Clear all restores the default and hides the badge", "All statuses" in page.locator(".status-filter").inner_text() and page.locator("[data-testid=filter-chip]").count() == 0)
    page.reload(); page.wait_for_selector("[data-testid=account-list-table]")
    check("filters: a cleared filter stays cleared after reload", "All statuses" in page.locator(".status-filter").inner_text())

    # 13. copy button
    rows = page.locator("[data-testid=account-list-table] .case-ref")
    if rows.count():
        first = rows.first; first.hover(); btn = page.locator(".ri-copy-btn").first
        page.wait_for_timeout(250)
        check("copy: the copy button appears when the TW Ref is hovered", float(btn.evaluate("e => getComputedStyle(e).opacity")) > 0.3)
        page.screenshot(path="/ui/out/feedback-copy.png")
        btn.click(); page.wait_for_selector(".el-message--success")
        check("copy: clicking it confirms with 'Copied: <ref>'", "Copied:" in " ".join(toast_texts(page)))
        check("copy: clicking the copy button does not open the case", "/cases" in page.url and page.locator(".case-preview, .case-preview-item").count() == 0)
    else:
        print("SKIP copy: no cases in the list", flush=True)
    check("no console errors", not errors, errors[:3])
    b.close()
print(f"feedback: {len(checks)} checks passed")
