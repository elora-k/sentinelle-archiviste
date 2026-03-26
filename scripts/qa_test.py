#!/usr/bin/env python3
"""Automated QA testing with Playwright — usable by AI agents.

Requires: pip install playwright && python -m playwright install chromium
App must be running: PYTHONPATH=src streamlit run src/sentinelle/app.py

Usage:
    python scripts/qa_test.py                  # Run all tests
    python scripts/qa_test.py --json           # Output as JSON for AI parsing
    python scripts/qa_test.py --screenshots    # Save screenshots to /tmp/qa_*.png
"""

import argparse
import asyncio
import json
import sys


async def run_tests(save_screenshots: bool = False) -> dict:
    from playwright.async_api import async_playwright

    results = {
        "passed": 0, "failed": 0, "warnings": [],
        "pages": {}, "metrics": {},
    }

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1400, "height": 900})

        # Test 1: Landing page loads
        await page.goto("http://localhost:8501", wait_until="domcontentloaded")
        await page.wait_for_timeout(5000)
        content = await page.content()

        if "Sentinelle" in content:
            results["passed"] += 1
            results["pages"]["landing"] = "OK"
        else:
            results["failed"] += 1
            results["pages"]["landing"] = "FAIL: title not found"

        if save_screenshots:
            await page.screenshot(path="/tmp/qa_01_landing.png", full_page=True)

        # Test 2: Launch pipeline (demo mode)
        buttons = await page.query_selector_all("button")
        clicked = False
        for btn in buttons:
            text = await btn.inner_text()
            if "ancer" in text.lower() or "pipeline" in text.lower():
                await btn.click()
                clicked = True
                break

        if clicked:
            results["passed"] += 1
            results["pages"]["launch"] = "OK"
        else:
            results["failed"] += 1
            results["pages"]["launch"] = "FAIL: button not found"

        # Test 3: Pipeline completes
        if save_screenshots:
            await page.wait_for_timeout(2000)
            await page.screenshot(path="/tmp/qa_02_running.png", full_page=True)

        try:
            await page.wait_for_selector("text=termin", timeout=60000)
            results["passed"] += 1
            results["pages"]["pipeline"] = "OK"
        except Exception:
            results["failed"] += 1
            results["pages"]["pipeline"] = "FAIL: no completion in 60s"

        await page.wait_for_timeout(2000)
        if save_screenshots:
            await page.screenshot(path="/tmp/qa_03_done.png", full_page=True)

        # Extract metrics from page
        body = await page.inner_text("body")
        import re
        for label in ["Lots", "Entit", "Concordances", "Signaux"]:
            match = re.search(rf"(\d+)\s*{label}", body)
            if match:
                results["metrics"][label] = int(match.group(1))

        # Test 4-7: Navigate pages
        for page_name, keyword in [
            ("resultats", "sultat"),
            ("rapport", "apport"),
            ("graphe", "raphe"),
            ("config", "onfig"),
        ]:
            labels = await page.query_selector_all("label")
            found = False
            for label in labels:
                t = await label.inner_text()
                if keyword in t.lower():
                    await label.click()
                    await page.wait_for_timeout(3000)
                    found = True
                    break

            if found:
                results["passed"] += 1
                results["pages"][page_name] = "OK"
            else:
                results["failed"] += 1
                results["pages"][page_name] = "FAIL: nav not found"

            if save_screenshots:
                await page.screenshot(
                    path=f"/tmp/qa_{page_name}.png", full_page=True
                )

        await browser.close()

    results["total"] = results["passed"] + results["failed"]
    results["score"] = f"{results['passed']}/{results['total']}"
    return results


async def main():
    parser = argparse.ArgumentParser(description="QA tests for Sentinelle")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--screenshots", action="store_true")
    args = parser.parse_args()

    results = await run_tests(save_screenshots=args.screenshots)

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print(f"\nQA Results: {results['score']}")
        for page, status in results["pages"].items():
            icon = "✓" if status == "OK" else "✗"
            print(f"  {icon} {page}: {status}")
        if results["metrics"]:
            print(f"\nMetrics: {results['metrics']}")
        if results["warnings"]:
            print(f"\nWarnings: {results['warnings']}")


if __name__ == "__main__":
    asyncio.run(main())
