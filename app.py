from flask import Flask, render_template, request, redirect, url_for, flash
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
import time
import logging
import os
from urllib.parse import urljoin

app = Flask(__name__)
app.secret_key = os.urandom(24).hex()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DELHI_HC_URL = "https://dhcmisc.nic.in/pcase/guiCaseWise.php"
DEBUG_DIR = "debug_logs"
os.makedirs(DEBUG_DIR, exist_ok=True)

def debug_page(driver, prefix="debug"):
    """Save debug information including screenshot and page source"""
    timestamp = int(time.time())
    screenshot_path = os.path.join(DEBUG_DIR, f"{prefix}_{timestamp}.png")
    html_path = os.path.join(DEBUG_DIR, f"{prefix}_{timestamp}.html")
    
    driver.save_screenshot(screenshot_path)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(driver.page_source)
    return f"Debug files saved: {screenshot_path} and {html_path}"

def fetch_case_details(case_type, case_number, year):
    options = Options()
    options.add_argument("--disable-gpu")
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
    
    driver = None
    try:
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        driver.get(DELHI_HC_URL)
        wait = WebDriverWait(driver, 20)

        result = {
            "case": f"{case_type} {case_number}/{year}",
            "filing_details": [],
            "listing_details": [],
            "order_pdfs": [],
            "debug_info": "",
            "status": "success"
        }

        # Initial debug
        initial_debug = debug_page(driver, "initial")
        logger.info(initial_debug)

        # Wait for form elements
        wait.until(EC.presence_of_element_located((By.ID, "randomid")))
        
        # Get CAPTCHA
        captcha_code = driver.find_element(By.ID, "randomid").get_attribute("value")
        result["debug_info"] = f"CAPTCHA detected: {captcha_code}"

        # Fill form carefully
        try:
            # Case Type
            select = Select(driver.find_element(By.NAME, "ctype"))
            select.select_by_visible_text(case_type)
            
            # Case Number
            regno_field = driver.find_element(By.NAME, "regno")
            regno_field.clear()
            for char in str(case_number):
                regno_field.send_keys(char)
                time.sleep(0.1)
            
            # Year
            select_year = Select(driver.find_element(By.NAME, "regyr"))
            select_year.select_by_visible_text(str(year))
            
            # CAPTCHA
            captcha_field = driver.find_element(By.NAME, "captcha_code")
            captcha_field.clear()
            captcha_field.send_keys(captcha_code)
            
            # Pre-submit debug
            debug_page(driver, "pre_submit")
            
            # Submit form using JavaScript
            submit_button = driver.find_element(By.NAME, "Submit")
            driver.execute_script("arguments[0].click();", submit_button)
            
            # Wait for response - checking for either results or error messages
            try:
                # Wait for either success or error conditions
                wait.until(lambda d: (
                    len(d.find_elements(By.XPATH, "//table[contains(.,'Filing') or contains(.,'Listing')]")) > 0 or
                    len(d.find_elements(By.XPATH, "//*[contains(.,'error') or contains(.,'invalid') or contains(.,'not found')]")) > 0
                ))
            except TimeoutException:
                if driver.current_url == DELHI_HC_URL:
                    result["status"] = "error"
                    result["debug_info"] = "Form submission failed - still on search page"
                    return result
                raise

            time.sleep(3)  # Additional delay for dynamic content
            
            # Post-submit debug
            debug_info = debug_page(driver, "post_submit")
            logger.info(debug_info)
            
            # Check for errors
            page_text = driver.page_source.lower()
            if "invalid captcha" in page_text:
                result["status"] = "error"
                result["debug_info"] = "Invalid CAPTCHA entered"
                return result
            if "case not found" in page_text or "not found in records" in page_text:
                result["status"] = "error"
                result["debug_info"] = "Case not found in records"
                return result

            # Parse results
            soup = BeautifulSoup(driver.page_source, "html.parser")
            
            # Extract basic case information
            case_info = {}
            case_info_rows = soup.find_all('tr')
            for row in case_info_rows:
                cols = row.find_all('td')
                if len(cols) >= 2:
                    key = cols[0].get_text(strip=True)
                    value = cols[1].get_text(strip=True)
                    if key and value:
                        case_info[key] = value
            
            # Extract Filing Details
            filing_table = soup.find(lambda tag: tag.name == "table" and 
                                   ("Filing Details" in tag.get_text() or 
                                    "Filing details" in tag.get_text()))
            if filing_table:
                for row in filing_table.find_all("tr")[1:]:  # Skip header row
                    cols = [col.get_text(strip=True) for col in row.find_all("td")]
                    if cols and any(cols):
                        result["filing_details"].append(cols)

            # Extract Listing Details
            listing_table = soup.find(lambda tag: tag.name == "table" and 
                                     ("Listing Details" in tag.get_text() or 
                                      "Listing details" in tag.get_text()))
            if listing_table:
                for row in listing_table.find_all("tr")[1:]:  # Skip header row
                    cols = [col.get_text(strip=True) for col in row.find_all("td")]
                    if cols and any(cols):
                        result["listing_details"].append(cols)

            # Extract Order PDFs
            base_url = DELHI_HC_URL.rsplit("/", 1)[0]
            for link in soup.find_all("a", href=True):
                href = link["href"].lower()
                if href.endswith(".pdf"):
                    pdf_url = urljoin(base_url, link["href"])
                    result["order_pdfs"].append({
                        "text": link.get_text(strip=True) or "View PDF",
                        "url": pdf_url
                    })

            # Add basic case info to result
            result["case_info"] = case_info

            return result

        except NoSuchElementException as e:
            result["status"] = "error"
            result["debug_info"] = f"Form element missing: {str(e)}"
            return result

    except Exception as e:
        logger.error(f"Error in fetch_case_details: {str(e)}", exc_info=True)
        debug_info = debug_page(driver, "error") if driver else "No driver available"
        return {
            "status": "error",
            "debug_info": f"System error: {str(e)}. {debug_info}",
            "page_source": driver.page_source if driver else "No driver"
        }
    finally:
        if driver:
            driver.quit()

@app.route("/", methods=["GET", "POST"])
def index():
    case_types = ["W.P.(C)", "CS(COMM)", "BAIL APPLN.", "O.M.P.", "FAO", "RFA"]
    years = [str(y) for y in range(2025, 2000, -1)]
    
    if request.method == "POST":
        ctype = request.form.get("case_type")
        cnum = request.form.get("case_number").strip()
        cyear = request.form.get("year")
        
        if not all([ctype, cnum, cyear]):
            flash("All fields are required.", "error")
            return redirect(url_for("index"))
            
        if not cnum.isdigit():
            flash("Case number must contain only digits.", "error")
            return redirect(url_for("index"))
            
        result = fetch_case_details(ctype, cnum, cyear)
        
        if result.get("status") == "error":
            error_msg = result.get('debug_info', 'Unknown error')
            if "CAPTCHA" in error_msg:
                flash("CAPTCHA verification failed. Please try again.", "error")
            elif "not found" in error_msg.lower():
                flash("Case not found. Please verify the details.", "error")
            elif "System error" in error_msg:
                flash("System error occurred. Please try again later.", "error")
            else:
                flash("An error occurred while fetching case details.", "error")
            return redirect(url_for("index"))
            
        return render_template("result.html", result=result, debug_mode=app.debug)
        
    return render_template("index.html", case_types=case_types, years=years)

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)