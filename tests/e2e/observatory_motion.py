"""Run against the local UI with uv run --with playwright python tests/e2e/observatory_motion.py URL."""

import argparse

from playwright.sync_api import Page, expect, sync_playwright


def check_reading_edge(page: Page) -> None:
    def reading_at(top: float) -> float:
        page.locator(".reading-track").evaluate(
            "(p, top) => window.scrollTo(0, scrollY + p.getBoundingClientRect().top - innerHeight * top)", top
        )
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        return page.locator(".reveal-word span").evaluate_all(
            "letters => letters.filter(l => getComputedStyle(l).opacity === '1').length / letters.length"
        )

    assert reading_at(0.94) == 0
    earlier = reading_at(0.65)
    later = reading_at(0.37)
    assert 0 < earlier < later < 1
    assert abs(reading_at(0.65) - earlier) < 0.03
    # Wheel input is damped only while reading. The copy holds its position while
    # more letters appear, even with ordinary (non-wheel) page scrolling.
    page.mouse.move(100, 370)
    y = page.evaluate("scrollY")
    page.mouse.wheel(0, 100)
    page.wait_for_timeout(1100)
    assert 40 <= page.evaluate("scrollY") - y <= 85
    reading_at(0.12)
    held = page.locator(".statement p").bounding_box()["y"]
    reading_at(0.02)
    assert abs(page.locator(".statement p").bounding_box()["y"] - held) < 2
    assert reading_at(-0.55) == 1
    assert reading_at(0.65) == 1


def check_buttons_and_scene(page: Page) -> None:
    cta = page.locator(".hero-intro .raised-link").first
    face = cta.locator(".raised-face")
    cta.hover()
    expect(face).to_have_css("transform", "matrix(1, 0, 0, 1, 5, -5)")
    arrow = face.locator(".moving-chevron")
    assert arrow.evaluate("a => getComputedStyle(a, '::before').opacity") == '0'
    page.mouse.move(1, 1)
    expect(face).to_have_css("transform", "matrix(1, 0, 0, 1, 0, 0)")
    page.keyboard.press("Tab")
    cta.focus()
    expect(face).to_have_css("transform", "matrix(1, 0, 0, 1, 5, -5)")
    page.locator('.stage-switch [aria-label="Studio"]').click()
    expect(page.locator(".readout strong")).to_have_text("Studio")

    page.get_by_role("button", name="Inspect Rookie machine", exact=True).click()
    expect(page.locator(".readout strong")).to_have_text("Rookie")
    console = page.get_by_role("button", name="Replay Rookie console")
    console.click()
    # Check a face inside a solid after the entrance animation has finished.
    # Changes here come from the typed input, chart and status lights.
    face_snapshot = """() => {
      const c = document.querySelector('.hero-scene canvas');
      return c.toDataURL();
    }"""
    page.mouse.move(0, 0)
    page.wait_for_timeout(1150)
    first = page.evaluate(face_snapshot)
    page.wait_for_function("before => document.querySelector('.hero-scene canvas').toDataURL() !== before", arg=first)
    for selector in ("Mentor", "Rookie", "Studio", "Evidence", "Watch"):
        page.locator(".workflow-switch").get_by_role("button", name=selector).click()
        expect(page.locator(".workflow-role strong")).to_have_text(selector)
    page.get_by_role("tab", name="Repair trial").click()
    expect(page.get_by_role("tabpanel", name="Repair trial")).to_be_visible()
    page.get_by_role("tab", name="Repair trial").press("ArrowRight")
    expect(page.get_by_role("tabpanel", name="Studio handoff")).to_be_visible()
    canvas = page.locator(".folds canvas")
    canvas.scroll_into_view_if_needed()
    snapshot = "() => document.querySelector('.folds canvas').toDataURL()"
    before = page.evaluate(snapshot)
    page.wait_for_function("before => document.querySelector('.folds canvas').toDataURL() !== before", arg=before)
    page.emulate_media(reduced_motion="reduce")
    expect(page.locator("[data-playback]")).to_be_hidden()
    expect(page.locator(".reveal-word span").first).to_have_css("opacity", "1")
    # Sample two paints after the preference change has reached the renderer.
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    stopped = page.evaluate(snapshot)
    page.wait_for_timeout(100)
    assert page.evaluate(snapshot) == stopped


def check_machine_cells(page: Page, touch: bool) -> None:
    canvas = page.locator(".workflow-scene canvas")
    for role in ("Mentor", "Rookie", "Studio", "Evidence", "Watch"):
        page.locator(".workflow-switch").get_by_role("button", name=role).click()
        canvas.evaluate("e => e.scrollIntoView({block:'center'})")
        page.wait_for_timeout(800)  # Let the camera settle on this machine.
        box = canvas.bounding_box()
        size = max(box["width"] * 0.127, box["height"] * 0.23)

        def cell_center(col, row):
            u = (col + 0.5) * size / 5
            v = (row + 0.5) * size * 1.14 / 5
            return [box["width"] / 2 + u, box["height"] * 0.51 - 0.575 * u + v]

        def green_channel(point):
            return canvas.evaluate("""(c, [x,y]) => c.getContext('2d').getImageData(
                x*c.width/c.clientWidth, y*c.height/c.clientHeight, 1, 1).data[1]""", point)

        first, second = cell_center(0, 0), cell_center(2, 1)
        for point, distant in [(first, second), (second, first)]:
            assert green_channel(point) == 255
            interact = page.touchscreen.tap if touch else page.mouse.move
            interact(box["x"] + point[0], box["y"] + point[1])
            page.wait_for_timeout(220)
            assert green_channel(point) < 150
            assert green_channel(distant) == 255
            if not touch:
                page.mouse.move(1, 1)
            page.wait_for_timeout(1200 if touch else 900)
            assert green_channel(point) == 255


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--channel", help="Installed Chromium channel, such as chrome")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=args.channel)
        for width, height in [(1280, 900), (390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(args.url)
            expect(page.locator(".reveal-word span").first).to_be_visible()
            check_reading_edge(page)
            check_buttons_and_scene(page)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            page.close()
        for touch in [False, True]:
            page = browser.new_page(
                viewport={"width": 390 if touch else 1440, "height": 844 if touch else 900},
                has_touch=touch, is_mobile=touch, device_scale_factor=2 if touch else 1,
                reduced_motion="reduce" if touch else "no-preference",
            )
            page.goto(args.url)
            check_machine_cells(page, touch)
            page.close()
        browser.close()
    print("Desktop and mobile motion checks passed.")
