import json, jmespath, random, time
from datetime import datetime
from playwright.sync_api import sync_playwright
from db import initialize_database, fetch_pending_urls, save_product_to_db, update_url_pipeline_status

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36"
]

def parse_coles_payload(script_string, url): 
    json_data = json.loads(script_string)
    productStartData = jmespath.search("props.pageProps.product", json_data)
    if not productStartData:
        queries = jmespath.search("props.pageProps.bffApi.queries", json_data) or {}
        for key, val in queries.items():
            if "getProductDetails" in key:
                productStartData = val.get("data", {})
                break

    if not productStartData:
        return None

    # Variations parsing
    raw_variations = productStartData.get("variations")
    if not isinstance(raw_variations, list):
        raw_variations = []

    productVariationDetails = []
    for eachVariant in raw_variations:
        v_pricing = eachVariant.get("pricing") or {}
        productVariationDetails.append({
            "productId": eachVariant.get("id"),
            "productName": eachVariant.get("name"),
            "brand": eachVariant.get("brand"),
            "productDescription": eachVariant.get("description"),
            "size": eachVariant.get("size"),
            "availability": eachVariant.get("availability", True),
            "finalPrice": v_pricing.get("now"),
            "comparablePrice": v_pricing.get("comparable")
        })

    productVariation = {
        "totalVariation": len(productVariationDetails),
        "productVariantDetails": productVariationDetails
    }

    m_heir = productStartData.get("merchandiseHeir") or {}
    pricing = productStartData.get("pricing") or {}
    brand_details = productStartData.get("brandDetails") or {}

    return {
        "productId": productStartData.get("id"),
        "brandId": brand_details.get("id"),
        "brandName": productStartData.get("brand"),
        "category": m_heir.get("category"),
        "subCategory": m_heir.get("categoryGroup"),
        "productName": productStartData.get("name"),
        "productDescription": productStartData.get("description"),
        "size": productStartData.get("size"),
        "productLongDescription": productStartData.get("longDescription"),
        "productVariations": productVariation,
        "availability": productStartData.get("availability", False),
        "finalPrice": pricing.get("now"),
        "comparablePrice": pricing.get("comparable"),
        "product_url": url 
    }

def start_crawler():
    initialize_database()
    urls_to_crawl = fetch_pending_urls()
    
    if not urls_to_crawl:
        print("No pending links left to parse.")
        return

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--blink-settings=imagesEnabled=false",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-features=IsolateOrigins,site-per-process",
                "--disable-gpu",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-sync",
                "--disable-notifications",
                "--disable-popup-blocking",
                "--disable-default-apps",
                "--mute-audio",
                "--no-first-run",
                "--no-default-browser-check"
            ]
        )
        context = browser.new_context(user_agent=random.choice(USER_AGENTS))
        page = context.new_page()

        for item in urls_to_crawl:
            url_id = item["id"]
            url = item["url"]
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Scraping Item ID {url_id}: {url}")

            try:
                time.sleep(random.uniform(0.1, 4.9))
                
                response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
                if response.status != 200:
                    status_flag = "blocked" if response.status in [403, 429] else f"error_{response.status}"
                    update_url_pipeline_status(url_id, status_flag)
                    continue

                script_locator = page.locator("//script[@id='__NEXT_DATA__']").first
                if script_locator.count() == 0:
                    update_url_pipeline_status(url_id, "failed_no_json")
                    continue

                script_content = script_locator.text_content()

                # Pass both the string context and the current looping url parameter 
                parsed_payload = parse_coles_payload(script_content, url) 
                
                if parsed_payload:
                    save_product_to_db(parsed_payload)
                    update_url_pipeline_status(url_id, "completed")
                    print(f"Successfully processed and stored product ID: {parsed_payload['productId']}")
                else:
                    update_url_pipeline_status(url_id, "failed_empty_payload")

            except Exception as e:
                print(f"Error handling Row ID {url_id}: {str(e)}")
                update_url_pipeline_status(url_id, "failed_exception")
                continue

        context.close()
        browser.close()

if __name__ == "__main__":
    start_crawler()