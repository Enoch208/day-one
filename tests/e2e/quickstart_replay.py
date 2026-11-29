"""Exercise the public first click, custom SDK run and downloaded continuation."""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright


def check(page, url):
    page.goto(url)
    page.get_by_role("link", name="Recorded PyYAML repair").click()
    for sdk, example in [("pyyaml", "One\nTwo"), ("markdown", "My **next** command")]:
        page.get_by_role("link", name="Replay the example", exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("passed")
        page.locator("#sdk-value").fill(example)
        page.get_by_role("button", name="Run my input").click()
        expected = "['One', 'Two']" if sdk == "pyyaml" else "<p>My <strong>next</strong> command</p>"
        expect(page.locator("#your-input pre")).to_have_text(expected)
        page.wait_for_load_state("load")
        page.evaluate("() => document.fonts.ready.then(() => true)")
        page.wait_for_function("document.documentElement.scrollWidth <= innerWidth", timeout=3000)
        with page.expect_download() as saved:
            page.get_by_role("button", name="Download my example").click()
        assert saved.value.suggested_filename == sdk + "-my-example.zip"
        with tempfile.TemporaryDirectory() as folder:
            with ZipFile(saved.value.path()) as downloaded:
                downloaded.extractall(folder)
            observed = subprocess.check_output([sys.executable, "-S", "my_example.py"], cwd=Path(folder),
                                               env={}, text=True, timeout=10)
            assert observed.rstrip("\n") == expected
        if sdk == "pyyaml":
            page.get_by_role("link", name="Try the Markdown first run").click()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--engine", choices=("chromium", "firefox", "webkit"), default="chromium")
    parser.add_argument("--channel")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = getattr(playwright, args.engine).launch(channel=args.channel)
        for width, js in [(320, True), (390, False), (1440, True)]:
            page = browser.new_page(viewport={"width": width, "height": 850}, java_script_enabled=js)
            check(page, args.url)
            page.close()
            print(f"{args.engine} {width}px JS={js}: both SDKs passed", flush=True)
        browser.close()
