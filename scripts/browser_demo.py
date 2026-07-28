"""Drive the full EchoSelf demo story through the real browser UI."""
import glob
import os

from playwright.sync_api import sync_playwright

SHOTS = os.path.join(os.path.dirname(__file__), "shots")
os.makedirs(SHOTS, exist_ok=True)
exe = sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux/chrome"))[-1]

def shot(page, name):
    page.screenshot(path=os.path.join(SHOTS, name + ".png"), full_page=False)
    print("shot:", name)

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=exe)
    page = browser.new_page(viewport={"width": 420, "height": 860})
    page.goto("http://localhost:8000/")
    page.wait_for_timeout(600)
    shot(page, "01-landing")

    # Sign up
    page.click("text=Create account")
    page.fill("#name", "Farris")
    page.fill("#email", "farris@example.com")
    page.fill("#pw", "demo-password-123")
    page.fill("#tz", "America/New_York")
    page.click("#go")
    page.wait_for_selector("#ph", timeout=5000)
    shot(page, "02-phone")

    # Phone verification (sim shows debug code)
    page.fill("#ph", "+15551230042")
    page.click("#startV")
    page.wait_for_selector("#vcode")
    code = page.locator(".amb b").inner_text()
    page.fill("#vcode", code)
    page.check("#vconsent")
    shot(page, "03-phone-code")
    page.click("#confirmV")
    page.wait_for_selector("#startEnroll", timeout=5000)

    # Voice enrollment
    page.check("#vc")
    page.click("#startEnroll")
    page.wait_for_selector("#simBtn")
    shot(page, "04-voice-enroll")
    for _ in range(3):
        page.click("#simBtn")
        page.wait_for_timeout(350)
    page.click("#finishBtn")
    page.wait_for_selector("#delVoice", timeout=5000)
    shot(page, "05-voice-ready")

    # NL reminder
    page.goto("http://localhost:8000/#/new")
    page.wait_for_selector("#nl")
    page.fill("#nl", "I want to run tomorrow at 3 p.m. Call me five minutes before, "
                     "and if I'm not ready, call me again in ten minutes.")
    page.click("#interpret")
    page.wait_for_selector("#confirm")
    shot(page, "06-proposal")
    page.click("#confirm")
    page.wait_for_selector("text=Mark complete", timeout=5000)
    shot(page, "07-reminder-detail")

    # Dashboard shows next call
    page.goto("http://localhost:8000/#/dashboard")
    page.wait_for_selector("#jumpNext")
    page.wait_for_timeout(400)
    shot(page, "08-dashboard")

    # Jump the demo clock to the call
    page.click("#jumpNext")
    page.wait_for_selector("#ansBtn", timeout=15000)
    shot(page, "09-incoming-call")
    page.click("#ansBtn")
    page.wait_for_selector("#sayBox", timeout=5000)
    page.wait_for_timeout(400)
    shot(page, "10-call-opening")

    # Snooze verbally
    page.fill("#sayBox", "I'm finishing work. Call me again in ten minutes.")
    page.click("#sayBtn")
    page.wait_for_timeout(800)
    shot(page, "11-snoozed")
    page.wait_for_timeout(2000)

    # Jump to follow-up
    page.wait_for_selector("#jumpNext", timeout=8000)
    page.click("#jumpNext")
    page.wait_for_selector("#ansBtn", timeout=15000)
    page.click("#ansBtn")
    page.wait_for_selector("#sayBox", timeout=5000)
    page.fill("#sayBox", "I'm putting my shoes on now.")
    page.click("#sayBtn")
    page.wait_for_timeout(800)
    shot(page, "12-completed-call")
    page.wait_for_timeout(2000)

    # History
    page.goto("http://localhost:8000/#/calls")
    page.wait_for_selector("text=Call history")
    page.wait_for_timeout(400)
    shot(page, "13-call-history")
    page.locator(".item").first.click()
    page.wait_for_selector("text=Transcript")
    page.wait_for_timeout(300)
    shot(page, "14-transcript")

    page.goto("http://localhost:8000/#/goals")
    page.wait_for_timeout(600)
    shot(page, "15-commitments")

    browser.close()
    print("UI DEMO COMPLETE")
