"""Headless Playwright 1920x1080 screenshot capture script for BlinkPay Check."""

from __future__ import annotations

import logging
from pathlib import Path
from playwright.sync_api import sync_playwright

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("blinkpay.screenshots")

BASE_URL = "http://127.0.0.1:8093"
OUT_DIR = Path(__file__).resolve().parent.parent / "docs" / "screenshots"


def capture_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            device_scale_factor=1,
        )
        page = context.new_page()

        # 1. Pre-Swap Safety Check Screenshot (BERN Token-2022 2.69% Transfer Fee live check)
        logger.info("Opening %s for Screenshot 01 (Pre-Swap Safety Check)...", BASE_URL)
        page.goto(BASE_URL, wait_until="networkidle", timeout=45000)
        page.locator('[data-testid="safety-report-loaded"]').wait_for(state="visible", timeout=30000)
        page.locator('[data-testid="verdict-badge"]').wait_for(state="visible", timeout=15000)
        shot_1 = OUT_DIR / "01_preswap_safety_check.png"
        page.screenshot(path=str(shot_1), full_page=False)
        logger.info("Saved %s (%d bytes)", shot_1, shot_1.stat().st_size)

        # 2. Cross-Token Bill Split & Solana Pay QR Screenshot
        logger.info("Switching to Cross-Token Split & Pay tab for Screenshot 02...")
        page.locator('[data-testid="tab-split"]').click()
        page.locator('[data-testid="split-result-loaded"]').wait_for(state="visible", timeout=40000)
        page.locator('[data-testid="solana-pay-qr"] svg').wait_for(state="visible", timeout=15000)
        shot_2 = OUT_DIR / "02_cross_token_split_pay.png"
        page.screenshot(path=str(shot_2), full_page=False)
        logger.info("Saved %s (%d bytes)", shot_2, shot_2.stat().st_size)

        # 3. Live Solana Blink Previewer Screenshot
        logger.info("Switching to Live Solana Blinks Previewer tab for Screenshot 03...")
        page.locator('[data-testid="tab-blinks"]').click()
        page.locator('[data-testid="blink-card-rendered"]').wait_for(state="visible", timeout=30000)
        page.locator('[data-testid="blink-tx-response"]').wait_for(state="visible", timeout=30000)
        shot_3 = OUT_DIR / "03_solana_blink_preview.png"
        page.screenshot(path=str(shot_3), full_page=False)
        logger.info("Saved %s (%d bytes)", shot_3, shot_3.stat().st_size)

        context.close()
        browser.close()


if __name__ == "__main__":
    capture_all()
