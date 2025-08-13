# Tradify Selenium Automation Guide

This document explains the Selenium-based automation for adding invoices to Tradify jobs.

## Overview

The system uses Selenium WebDriver to automate the browser interaction with Tradify, providing a reliable way to:
- Search for specific jobs by job number
- Navigate to the Bills section
- Create new bills with invoice data
- Add line items from parsed invoices

## Key Features

### 1. Headless Mode Fix
- Uses `--headless=new` flag for better compatibility
- Sets explicit window size (1920x1080) to prevent zoom issues
- Forces device scale factor to 1 for consistent screenshots
- Properly handles viewport in headless mode

### 2. Job Search
- Searches for jobs using the search box with job numbers (e.g., JB00103)
- Waits for search results to load
- Clicks on the specific job to open it

### 3. Bills Navigation
- Automatically finds the Bills tab (either visible or in More dropdown)
- Handles dynamic UI elements
- Creates new bills with proper form filling

### 4. Invoice Data Entry
- Fills supplier information (with auto-complete support)
- Enters invoice date in DD/MM/YYYY format
- Adds invoice number/reference
- Sets tax calculation method (Exclusive/Inclusive)
- Adds line items (miscellaneous or from price list)

### 5. Chrome Profile Support
- Saves login session for persistent authentication
- Avoids repeated 2FA requirements
- Stores profile in `./chrome_profiles/` directory

## Installation

1. Install Python dependencies:
```bash
pip install selenium loguru
```

## Usage

### Basic Command Line Usage

```bash
# Test login only
python tradify_selenium.py

# Search for a specific job
python tradify_selenium.py --job JB00103

# Process an invoice for a job
python tradify_selenium.py --job JB00103 --invoice "CNW invoice.pdf"

# Run in headless mode (no browser window)
python tradify_selenium.py --job JB00103 --invoice "CNW invoice.pdf" --headless

# Run without Chrome profile (requires login each time)
python tradify_selenium.py --no-profile
```

### Python API Usage

```python
from tradify_selenium import TradifyAutomation
from invoice_parser import InvoiceParser

# Initialize automation
automation = TradifyAutomation(headless=False, use_profile=True)

# Parse invoice
parser = InvoiceParser()
invoice_data = parser.parse_invoice("CNW invoice.pdf")

# Process invoice for job
success = automation.process_invoice_for_job("JB00103", invoice_data)

# Clean up
automation.close()
```

## First-Time Setup

### 1. Chrome Profile Setup (Recommended)

On first run with a Chrome profile:

```bash
# Run in non-headless mode for first-time setup
python tradify_selenium.py --job JB00103

# The script will:
# 1. Create a Chrome profile directory
# 2. Open the login page
# 3. Fill username/password automatically
# 4. Wait for you to complete 2FA manually
# 5. Save the session for future use
```

After successful 2FA, future runs will use the saved session.

### 2. Environment Variables

Create a `.env` file:

```env
# OpenAI for invoice parsing
OPENAI_API_KEY=sk-your-openai-api-key

# Tradify credentials
TRADIFY_USERNAME=your_email@example.com
TRADIFY_PASSWORD=your_password
```

## Troubleshooting

### Headless Mode Issues

If screenshots appear zoomed out in headless mode:
- The script now uses `--force-device-scale-factor=1`
- Sets explicit window size: `--window-size=1920,1080`
- Uses new headless mode: `--headless=new`

### Element Not Found Errors

If elements are not being found:
1. Run in non-headless mode to see what's happening
2. Take screenshots at each step
3. Check if the UI has changed
4. Verify selectors in the browser console

### Login Issues

If login fails:
1. Verify credentials in `.env` file
2. Check if 2FA is required (run without headless)
3. Try clearing the Chrome profile directory
4. Manually complete login once with profile enabled

### Job Not Found

If jobs are not being found:
1. Verify the job number format (e.g., JB00103)
2. Check if the job exists in Tradify
3. Ensure you're in the correct workspace/tenant
4. Try searching manually in the browser

## Advanced Configuration

### Custom Selectors

If Tradify's UI changes, update selectors in `tradify_selenium.py`:

```python
# Search box selector
search_box = driver.find_element(By.CSS_SELECTOR, 
    "div.search-box input.form-control")

# Job link selector
job_link = driver.find_element(By.XPATH, 
    f"//a[contains(text(), '{job_number}')]")

# Bills tab selector
bills_tab = driver.find_element(By.XPATH, 
    "//a[contains(@ng-click, 'bills')]")
```

### Timeout Settings

Adjust wait times in `tradify_selenium.py`:

```python
# Initialize wait with custom timeout
self.wait = WebDriverWait(self.driver, 20)  # 20 seconds

# Add explicit waits
time.sleep(3)  # Wait for dynamic content
```

### Screenshot Settings

Configure screenshot behavior:

```python
# Take screenshot with timestamp
filename = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
automation.save_screenshot(filename)
```

## Security Notes

- Chrome profiles store session cookies - keep them secure
- Don't commit `.env` files or Chrome profiles to git
- Use environment variables for sensitive data
- Consider using a dedicated Tradify user for automation
- Regularly rotate passwords and API keys

## Limitations

- Requires Chrome browser and ChromeDriver
- UI changes in Tradify may break selectors
- 2FA must be completed manually on first run
- Headless mode may not work with all features
- Rate limiting should be considered for bulk operations

## Support

For issues:
1. Check the logs for detailed error messages
2. Run tests to isolate the problem
3. Take screenshots to see the current state
4. Verify selectors match current Tradify UI
5. Check Chrome and ChromeDriver versions match
