import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(url="http://127.0.0.1:8001", credentials=None):
    credentials = credentials or json.loads(Path("private/login.json").read_text())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        p = browser.new_page(
            viewport={"width": 1440, "height": 960}, accept_downloads=True
        )
        errors = []
        p.on("pageerror", lambda e: errors.append(e))
        p.goto(url)
        p.get_by_label("Username").fill(credentials["username"])
        p.get_by_label("Password").fill(credentials["password"])
        p.keyboard.press("Enter")

        def btn(name):
            return p.get_by_role("button", name=name, exact=True)

        p.locator(".list button").filter(has_text="R101").click()
        p.locator(".aspect button").filter(has_text="Cleanliness").click()
        expect(p.locator("mark")).to_have_text("the waiting area was not clean")
        p.evaluate("window.scrollTo(0,0)")
        p.screenshot(path="docs/screens/evidence.png", full_page=True)
        btn("Insights").click()
        expect(btn("Cleanliness Negative")).to_be_visible()
        p.screenshot(path="docs/screens/insights.png", full_page=True)
        btn("Cleanliness Negative").focus()
        p.keyboard.press("Enter")
        expect(p.locator(".list button")).to_have_count(2)
        btn("Clear filters").click()
        btn("Import Excel").click()
        p.locator("input[type=file]").set_input_files("samples/Cedar.xlsx")
        btn("Preview workbook").click()
        expect(p.get_by_text("4 valid · 1 invalid · 0 duplicates")).to_be_visible()
        p.keyboard.press("Escape")
        expect(btn("Import Excel")).to_be_focused()
        btn("New review").click()
        p.get_by_label("Review ID", exact=True).fill("Synthetic preview")
        p.get_by_label("Review text", exact=True).fill("The staff were helpful.")
        p.keyboard.press("Escape")
        expect(btn("New review")).to_be_focused()
        btn("Exports").click()
        p.locator("tbody").get_by_role("checkbox").first.check()
        p.locator("tbody").get_by_role("checkbox").nth(1).check()
        p.screenshot(path="docs/screens/exports.png", full_page=True)
        with p.expect_download() as combined:
            btn("Export to Excel (2)").click()
        assert not combined.value.failure()
        with p.expect_download() as result:
            p.get_by_text("Download").first.click()
        assert not result.value.failure()
        btn("Attributes").click()
        expect(p.get_by_text("Food Quality", exact=True).first).to_be_visible()
        p.screenshot(path="docs/screens/attributes.png", full_page=True)
        btn("Reviews").click()
        p.set_viewport_size({"width": 320, "height": 760})
        p.locator(".list button").filter(has_text="R103").click()
        expect(p.locator("article")).to_be_visible()
        assert p.evaluate("document.documentElement.scrollWidth<=320")
        p.locator("article").scroll_into_view_if_needed()
        p.screenshot(path="docs/screens/mobile.png")
        btn("Back to results").click()
        p.get_by_label("Brand", exact=True).select_option("b2")
        expect(p.locator(".list button").filter(has_text="R104")).to_be_visible()
        for brand, sample in [
            ("b3", "HARBOR"),
            ("b4", "ASPEN"),
            ("b5", "JUNIPER"),
            ("b6", "PINE"),
        ]:
            p.get_by_label("Brand", exact=True).select_option(brand)
            expect(
                p.locator(".list button").filter(has_text=f"SAMPLE-{sample}-01")
            ).to_be_visible()
        btn("Sign out").click()
        expect(btn("Sign in")).to_be_visible()
        assert not errors
        browser.close()
        print("Browser flows passed", url)


if __name__ == "__main__":
    check()
