"""
Selenium automation script for Tradify HQ
Handles job search, bill creation, and invoice data entry
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException, NoSuchElementException, ElementClickInterceptedException
from selenium.webdriver.chrome.options import Options
import time
import os
from datetime import datetime, timedelta
from typing import Dict, Optional, List
from loguru import logger

from config import settings
from invoice_parser import InvoiceData

class TradifyAutomation:
    def __init__(self, headless=False, use_profile=True, profile_name="tradify_profile"):
        """
        Initialize the Selenium WebDriver
        
        Args:
            headless (bool): Run browser in headless mode if True
            use_profile (bool): Use a persistent Chrome profile if True
            profile_name (str): Name of the Chrome profile directory
        """
        self.driver = None
        self.wait = None
        self.use_profile = use_profile
        self.profile_name = profile_name
        self.setup_driver(headless)
        
    def setup_driver(self, headless=False):
        """Setup Chrome driver with options"""
        chrome_options = Options()
        
        # Set up Chrome profile for persistent login
        if self.use_profile:
            # Get the profile directory path
            profile_dir = self.get_profile_directory()
            logger.info(f"Using Chrome profile at: {profile_dir}")
            
            chrome_options.add_argument(f'--user-data-dir={profile_dir}')
            chrome_options.add_argument(f'--profile-directory={self.profile_name}')
            
            if not headless:
                logger.info("Using Chrome profile for persistent login.")
                logger.info("First run: You'll need to complete 2FA manually.")
                logger.info("Subsequent runs: Should bypass 2FA using saved session.")
        else:
            # Only add these when not using a profile
            chrome_options.add_argument('--disable-blink-features=AutomationControlled')
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # Add Chrome options that work with profiles
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        
        if headless:
            chrome_options.add_argument('--headless=new')  # Use new headless mode
            chrome_options.add_argument('--disable-gpu')
            # Fix for headless screenshot zoom issue
            chrome_options.add_argument('--window-size=1920,1080')
            chrome_options.add_argument('--force-device-scale-factor=1')
            logger.warning("Headless mode may not work well with profiles and 2FA")
        else:
            chrome_options.add_argument('--start-maximized')
            
        # Initialize the Chrome driver
        try:
            self.driver = webdriver.Chrome(options=chrome_options)
        except:
            self.driver = webdriver.Chrome(options=chrome_options)
        
        if not headless:
            self.driver.maximize_window()
        else:
            # Set window size for headless mode
            self.driver.set_window_size(1920, 1080)
            
        self.wait = WebDriverWait(self.driver, 10)
        
    def get_profile_directory(self):
        """
        Get or create the Chrome profile directory
        
        Returns:
            str: Path to the Chrome profile directory
        """
        from pathlib import Path
        
        # Create a profiles directory in the project folder
        project_dir = Path.cwd()
        profiles_dir = project_dir / "chrome_profiles"
        
        # Create the directory if it doesn't exist
        profiles_dir.mkdir(exist_ok=True)
        
        return str(profiles_dir)
        
    def check_and_handle_login(self):
        """
        Check if login is required and handle it
        
        Returns:
            bool: True if login was successful or not required, False otherwise
        """
        try:
            # Wait a bit for the page to load
            time.sleep(3)
            
            # Check for Tradify-specific login indicators
            login_indicators = [
                "//div[@id='login-form']",
                "//input[contains(@class, 'tx-username')]",
                "//input[contains(@class, 'tx-password')]",
                "//button[@id='login']",
                "//span[contains(text(), 'Log in to Your Tradify Account')]"
            ]
            
            login_required = False
            for indicator in login_indicators:
                try:
                    self.driver.find_element(By.XPATH, indicator)
                    login_required = True
                    logger.info(f"Tradify login page detected - found element: {indicator}")
                    break
                except NoSuchElementException:
                    continue
                    
            if login_required:
                if self.use_profile:
                    logger.info("LOGIN REQUIRED - Chrome Profile Mode")
                    logger.info("Attempting automatic login first...")
                    
                success = self.perform_login()
                
                if not success and self.use_profile:
                    logger.warning("MANUAL 2FA AUTHENTICATION REQUIRED")
                    logger.info("Please complete the login manually in the browser window.")
                    input("After successful login with 2FA, press Enter here to continue...")
                    
                    # Check if login was successful after manual intervention
                    time.sleep(2)
                    try:
                        self.driver.find_element(By.ID, "login-form")
                        logger.error("Still on login page. Please complete login and press Enter again...")
                        input()
                    except NoSuchElementException:
                        logger.success("Login successful! Session saved in Chrome profile.")
                        return True
                        
                return success
            else:
                logger.info("No login required or already logged in (using saved session)")
                return True
                
        except Exception as e:
            logger.error(f"Error checking for login: {e}")
            return False
            
    def perform_login(self):
        """
        Perform the login process for Tradify
        
        Returns:
            bool: True if login successful, False otherwise
        """
        try:
            # Get credentials from environment variables or config
            username = settings.tradify_username
            password = settings.tradify_password
            
            if not username or not password:
                logger.warning("Login credentials not found in environment variables")
                username = input("Enter username: ")
                password = input("Enter password: ")
            
            logger.info("Attempting to login to Tradify...")
            
            # Find and fill username field
            try:
                username_field = self.wait.until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "input.tx-username"))
                )
                username_field.clear()
                username_field.send_keys(username)
                logger.info("Username entered")
            except TimeoutException:
                logger.error("Could not find username field")
                return False
                
            # Find and fill password field
            try:
                password_field = self.driver.find_element(By.CSS_SELECTOR, "input.tx-password")
                password_field.clear()
                password_field.send_keys(password)
                logger.info("Password entered")
            except NoSuchElementException:
                logger.error("Could not find password field")
                return False
                
            # Optionally check the "Keep me logged in" checkbox
            try:
                remember_checkbox = self.driver.find_element(By.CSS_SELECTOR, "input.tx-remember-me")
                if not remember_checkbox.is_selected():
                    remember_checkbox.click()
                    logger.info("'Keep me logged in' checkbox selected")
            except NoSuchElementException:
                pass
                
            # Find and click the Sign in button
            try:
                login_button = self.driver.find_element(By.ID, "login")
                login_button.click()
                logger.info("Sign in button clicked")
            except NoSuchElementException:
                logger.error("Could not find login button")
                return False
                
            # Wait for login to complete
            logger.info("Waiting for login to complete...")
            time.sleep(5)
            
            # Check if login was successful
            try:
                self.driver.find_element(By.ID, "login-form")
                logger.error("Login may have failed - still on login page")
                return False
            except NoSuchElementException:
                logger.success("Login appears successful")
                return True
                
        except Exception as e:
            logger.error(f"Error during login: {e}")
            return False
            
    def navigate_to_jobs_page(self):
        """Navigate to the Tradify jobs page"""
        url = "https://go.tradifyhq.com/#/jobs/?statusfilter=activejobs&datefilter=anytime&assignedto=anyone&jobtype=allcategory%231&jobtype2=allcategory%232&sort=jobSequence&ascending=false"
        
        logger.info(f"Navigating to jobs page")
        self.driver.get(url)
        # Execute JavaScript to zoom to 50%
        self.driver.execute_script("document.body.style.zoom='50%'")
        
        # Check if login is required
        if self.check_and_handle_login():
            # If we had to login, navigate to the jobs page again
            if self.driver.current_url != url:
                logger.info("Re-navigating to jobs page after login...")
                self.driver.get(url)
                time.sleep(3)
                
        # Wait for the page to load completely
        logger.info("Waiting for page to load...")
        time.sleep(5)
        
    def search_for_job(self, job_number: str) -> bool:
        """
        Search for a specific job by job number
        
        Args:
            job_number: Job number to search for (e.g., "JB00103")
            
        Returns:
            bool: True if job found, False otherwise
        """
        logger.info(f"Searching for job: {job_number}")
        
        try:
            # Find the search box
            search_box = self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, 
                    "div.search-box input.form-control"))
            )
            
            # Clear and enter job number
            search_box.clear()
            search_box.send_keys(job_number)
            
            # Trigger search by pressing Enter
            search_box.send_keys(Keys.RETURN)
            
            logger.info("Search query entered, waiting for results...")
            time.sleep(3)
            
            # Check if job is found in results
            try:
                # Look for job link with the job number
                job_link = self.wait.until(
                    EC.presence_of_element_located((By.XPATH, 
                        f"//a[contains(text(), '{job_number}')]"))
                )
                logger.success(f"Job {job_number} found in search results")
                return True
            except TimeoutException:
                logger.warning(f"Job {job_number} not found in search results")
                return False
                
        except Exception as e:
            logger.error(f"Error searching for job: {e}")
            return False
    
    def click_job(self, job_number: str) -> bool:
        """
        Click on a specific job to open it
        
        Args:
            job_number: Job number to click
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Find and click the job link
            job_link = self.wait.until(
                EC.element_to_be_clickable((By.XPATH, 
                    f"//a[contains(text(), '{job_number}')]"))
            )
            job_link.click()
            
            logger.success(f"Clicked on job {job_number}")
            time.sleep(3)
            return True
            
        except Exception as e:
            logger.error(f"Error clicking job {job_number}: {e}")
            return False
    
    def navigate_to_bills_tab(self) -> bool:
        """
        Navigate to the Bills tab in a job
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # First try to find Bills tab directly
            try:
                bills_tab = self.wait.until(
                    EC.element_to_be_clickable((By.XPATH, 
                        "//a[contains(@ng-click, 'bills') and contains(text(), 'Bills')]"))
                )
                bills_tab.click()
                logger.success("Clicked on Bills tab")
                time.sleep(2)
                return True
            except TimeoutException:
                # If not found, check in More dropdown
                logger.info("Bills tab not found, checking More dropdown...")
                
                try:
                    more_button = self.driver.find_element(By.ID, "job-tab-dropdown")
                    more_button.click()
                    time.sleep(1)
                    
                    # Find Bills in dropdown
                    bills_option = self.driver.find_element(By.XPATH, 
                        "//a[contains(text(), 'Bills')]")
                    bills_option.click()
                    logger.success("Clicked on Bills from More dropdown")
                    time.sleep(2)
                    return True
                except NoSuchElementException:
                    logger.error("Could not find Bills tab or option")
                    return False
                    
        except Exception as e:
            logger.error(f"Error navigating to Bills tab: {e}")
            return False
    
    def select_supplier_from_dropdown(self, supplier_name: str) -> bool:
        """
        Helper method to properly select a supplier from the dropdown
        
        Args:
            supplier_name: Name of the supplier to select
            
        Returns:
            bool: True if supplier was selected, False otherwise
        """
        try:
            # Type the supplier name to trigger search
            supplier_input = self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, 
                    "div.customer-drop-down input[placeholder*='Supplier'], div.add-entity-option-container input[placeholder*='Supplier']"))
            )
            
            # Clear and type supplier name
            supplier_input.clear()
            supplier_input.send_keys(supplier_name)
            logger.info(f"Searching for supplier: {supplier_name}")
            
            # Wait for the dropdown to appear with results
            time.sleep(2)  # Give time for search to complete
            
            # Check for the dropdown panel
            dropdown_panel = None
            try:
                dropdown_panel = self.driver.find_element(By.CSS_SELECTOR, 
                    "div.wj-dropdown-panel.autocomplete-dropdown.add-entity-option")
            except:
                logger.debug("Dropdown panel not found with primary selector")
            
            # Get all dropdown items
            dropdown_items = self.driver.find_elements(By.CSS_SELECTOR, 
                "div.wj-dropdown-panel div.wj-listbox-item")
            
            if not dropdown_items:
                # Try alternative selector
                dropdown_items = self.driver.find_elements(By.CSS_SELECTOR, 
                    "div.autocomplete-dropdown div.wj-listbox-item")
            
            if dropdown_items:
                logger.info(f"Found {len(dropdown_items)} dropdown items")
                
                # Check each item
                exact_match = None
                add_new_option = None
                first_selectable = None
                
                for item in dropdown_items:
                    if not item.is_displayed():
                        continue
                        
                    item_text = item.text.strip()
                    logger.debug(f"Dropdown option: {item_text}")
                    
                    # Check if this is an exact match (existing supplier)
                    if item_text.upper() == supplier_name.upper():
                        exact_match = item
                        logger.info(f"Found exact match: {item_text}")
                        break
                    
                    # Check if this is a partial match for existing suppliers
                    # For example: "TLE Electrical Wholesalers" matches "TLE Electrical"
                    elif (supplier_name.upper() in item_text.upper() or 
                          item_text.upper() in supplier_name.upper()):
                        if "Add" not in item_text and "As New Supplier" not in item_text:
                            exact_match = item
                            logger.info(f"Found partial match: {item_text}")
                            break
                    
                    # Check if this is an "Add as new supplier" option
                    elif "Add" in item_text and "As New Supplier" in item_text:
                        add_new_option = item
                        logger.info(f"Found 'Add as new' option: {item_text}")
                    
                    # Keep track of first selectable item (not disabled, not "not found")
                    elif (first_selectable is None and 
                          "not found" not in item_text.lower() and
                          not item.get_attribute("disabled")):
                        first_selectable = item
                
                # Select the appropriate option
                if exact_match:
                    # You don't need to click the element, it's already selected
                    # exact_match.click()
                    logger.success(f"Selected existing supplier: {exact_match.text}")
                    return True
                elif add_new_option:
                    # If no exact match but there's an "Add as new" option, use it
                    # You don't need to click the element, it's already selected
                    # add_new_option.click()
                    logger.success(f"Selected to add new supplier: {supplier_name}")
                    return True
            
            # Check if there's a "no results" message with add option
            no_results_dropdown = None
            try:
                no_results_dropdown = self.driver.find_element(By.CSS_SELECTOR, 
                    "div.autocomplete-no-items")
                if no_results_dropdown.is_displayed():
                    add_button = no_results_dropdown.find_element(By.CSS_SELECTOR, 
                        "div.autocomplete-add-new")
                    if add_button:
                        add_button.click()
                        logger.success(f"Adding new supplier via no results dropdown: {supplier_name}")
                        return True
            except:
                pass
            
            logger.warning(f"Could not find or select supplier: {supplier_name}")
            return False
            
        except Exception as e:
            logger.error(f"Error selecting supplier from dropdown: {e}")
            return False
    
    def click_new_bill(self) -> bool:
        """
        Click the New Bill button
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            new_bill_button = self.wait.until(
                EC.element_to_be_clickable((By.ID, "new-bill-button"))
            )
            new_bill_button.click()
            logger.success("Clicked New Bill button")
            time.sleep(2)
            return True
            
        except Exception as e:
            logger.error(f"Error clicking New Bill button: {e}")
            return False
    
    def fill_bill_information(self, invoice_data: InvoiceData) -> bool:
        """
        Fill in bill information from invoice data
        
        Args:
            invoice_data: Parsed invoice data
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Select Supplier using the helper method
            if not self.select_supplier_from_dropdown(invoice_data.supplier):
                logger.warning(f"Could not select supplier {invoice_data.supplier} from dropdown")
                # Try to continue anyway - the field might have accepted the input
            
            # Fill Invoice Date
            if invoice_data.invoice_date:                
                # Now input the date
                date_input = self.driver.find_element(By.XPATH, 
                    "//span[contains(text(), 'Invoice Date')]/following::input[1]")
                date_input.clear()
                # Format date as needed (DD/MM/YYYY for Australian format)
                date_str = invoice_data.invoice_date
                if '-' in date_str:
                    # Convert from YYYY-MM-DD to DD/MM/YYYY
                    date_obj = datetime.fromisoformat(date_str)
                    date_str = date_obj.strftime("%-d %b %Y")
                date_input.send_keys(date_str)
                logger.info(f"Entered invoice date: {date_str}")
            
            # # Fill Due Date (if not provided, default to 30 days from invoice date)
            # due_date_str = None
            # if hasattr(invoice_data, 'due_date') and invoice_data.due_date:
            #     due_date_str = invoice_data.due_date
            # else:
            #     # Calculate due date as 30 days from invoice date
            #     if invoice_data.invoice_date:
            #         invoice_date_obj = datetime.fromisoformat(invoice_data.invoice_date)
            #         due_date_obj = invoice_date_obj + timedelta(days=30)
            #         due_date_str = due_date_obj.strftime("%d/%m/%Y")
            
            # if due_date_str:
            #     # Click the calendar button first to activate the date field
            #     try:
            #         due_calendar_button = self.driver.find_element(By.XPATH, 
            #             "//span[contains(text(), 'Due Date')]/following::button[contains(@class, 'wj-btn') and .//span[contains(@class, 'fa-calendar')]][1]")
            #         due_calendar_button.click()
            #         time.sleep(0.5)
            #         # Close the calendar dropdown by pressing ESC
            #         due_calendar_button.send_keys(Keys.ESCAPE)
            #     except:
            #         logger.debug("Could not find or click calendar button for Due Date")
                
            #     # Now input the due date
            #     due_date_input = self.driver.find_element(By.XPATH, 
            #         "//span[contains(text(), 'Due Date')]/following::input[1]")
            #     due_date_input.clear()
            #     # Format date if needed
            #     if '-' in due_date_str:
            #         # Convert from YYYY-MM-DD to DD/MM/YYYY
            #         due_date_obj = datetime.fromisoformat(due_date_str)
            #         due_date_str = due_date_obj.strftime("%d/%m/%Y")
            #     due_date_input.send_keys(due_date_str)
            #     logger.info(f"Entered due date: {due_date_str}")
            
            # Fill Invoice Number
            if invoice_data.invoice_number:
                invoice_num_input = self.driver.find_element(By.XPATH, 
                    "//span[contains(text(), 'Invoice No/Ref')]/following::input[1]")
                invoice_num_input.clear()
                invoice_num_input.send_keys(invoice_data.invoice_number)
                logger.info(f"Entered invoice number: {invoice_data.invoice_number}")
            
            # # Set Tax method (usually Exclusive for Australian invoices)
            # try:
            #     tax_dropdown = self.driver.find_element(By.XPATH, 
            #         "//span[contains(text(), 'Tax')]/following::div[contains(@class, 'combobox')]//input[1]")
            #     tax_dropdown.click()
            #     time.sleep(1)
                
            #     # Select Exclusive
            #     exclusive_option = self.driver.find_element(By.XPATH, 
            #         "//div[contains(@class, 'wj-listbox-item') and contains(text(), 'Exclusive')]")
            #     exclusive_option.click()
            #     logger.info("Set tax to Exclusive")
            # except NoSuchElementException:
            #     logger.warning("Could not set tax method")
            
            return True
            
        except Exception as e:
            logger.error(f"Error filling bill information: {e}")
            return False
    
    def add_line_items(self, invoice_data: InvoiceData) -> bool:
        """
        Add line items to the bill
        
        Args:
            invoice_data: Parsed invoice data with items
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # If we have specific line items, add them
            if invoice_data.items:
                for index, item in enumerate(invoice_data.items, start=1):
                    # Before adding each item after the 5th, ensure the button is visible
                    if index > 5:
                        try:
                            # Try to scroll the "Add line item" button into view
                            add_button = self.driver.find_element(By.ID, "add-new-supplierInvoice-line")
                            
                            # Method 1: Scroll element into view using scrollIntoView
                            self.driver.execute_script(
                                "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", 
                                add_button
                            )
                            time.sleep(0.5)
                            
                            # Method 2: If still not clickable, try ActionChains
                            if not self._is_element_clickable(add_button):
                                from selenium.webdriver.common.action_chains import ActionChains
                                actions = ActionChains(self.driver)
                                actions.move_to_element(add_button).perform()
                                time.sleep(0.5)
                            
                            # Method 3: If still having issues, scroll up a bit to account for fixed headers
                            if not self._is_element_clickable(add_button):
                                self.driver.execute_script("window.scrollBy(0, -100);")
                                time.sleep(0.3)
                                
                            logger.info(f"Scrolled to keep 'Add line item' button visible for item {index}")
                            
                        except Exception as scroll_error:
                            logger.warning(f"Scrolling attempt failed: {scroll_error}, continuing anyway...")
                    
                    self._add_single_line_item(
                        description=item.description,
                        quantity=item.quantity or 1,
                        unit_price=item.unit_price or item.total or 0,
                        total=item.total
                    )
            else:
                # Add a single miscellaneous line item with total
                self._add_single_line_item(
                    description=f"Invoice from {invoice_data.supplier}",
                    quantity=1,
                    unit_price=invoice_data.subtotal,
                    total=invoice_data.subtotal
                )
            
            return True
            
        except Exception as e:
            logger.error(f"Error adding line items: {e}")
            return False
    
    def _is_element_clickable(self, element) -> bool:
        """
        Check if an element is clickable (not obscured by other elements)
        
        Args:
            element: WebElement to check
            
        Returns:
            bool: True if clickable, False otherwise
        """
        try:
            # Check if element is displayed and enabled
            if not element.is_displayed() or not element.is_enabled():
                return False
            
            # Get element's location and size
            location = element.location_once_scrolled_into_view
            size = element.size
            
            # Check if element is in viewport
            viewport_height = self.driver.execute_script("return window.innerHeight")
            
            # If element's top is near the bottom of viewport, it might be obscured
            if location['y'] + size['height'] > viewport_height - 100:  # 100px buffer for fixed footer
                return False
                
            return True
        except:
            return False
    
    def _add_single_line_item(self, description: str, quantity: float, 
                             unit_price: float, total: Optional[float] = None) -> bool:
        """
        Add a single line item to the bill
        
        Args:
            description: Item description
            quantity: Item quantity
            unit_price: Unit price
            total: Total amount (optional)
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Click New Line Item button
            new_line_button = self.driver.find_element(By.ID, "add-new-supplierInvoice-line")
            
            # Try regular click first
            try:
                new_line_button.click()
            except Exception as click_error:
                # If regular click fails, try JavaScript click
                logger.warning(f"Regular click failed: {click_error}, trying JavaScript click")
                self.driver.execute_script("arguments[0].click();", new_line_button)
            
            time.sleep(1)
            
            # Select Miscellaneous
            misc_option = self.driver.find_element(By.XPATH, 
                "//a[contains(text(), 'Miscellaneous')]")
            misc_option.click()
            time.sleep(2)
            
            # Wait for modal to be visible and interactable
            try:
                # Wait for modal to appear
                modal = self.wait.until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, 
                        "div.modal.fade.in, div[role='dialog']"))
                )
                logger.debug("Modal dialog detected")
                time.sleep(1)  # Give modal time to fully render
            except:
                logger.debug("No modal detected, continuing...")
            
            # Fill in the line item details
            # Description - look for it within modal if present
            desc_textarea = None
            try:
                # Try to find within modal first
                desc_textarea = self.driver.find_element(By.CSS_SELECTOR, 
                    "div.modal.fade.in textarea, div[role='dialog'] textarea")
            except:
                # Fallback to original method
                desc_textarea = self.wait.until(
                    EC.presence_of_element_located((By.XPATH, 
                        "//span[contains(text(), 'Description')]/following::textarea[1]"))
                )
            
            if desc_textarea:
                desc_textarea.clear()
                desc_textarea.send_keys(description)
                logger.debug(f"Entered description: {description}")
            
            # Quantity
            qty_input = None
            try:
                # Try modal context first
                qty_input = self.driver.find_element(By.CSS_SELECTOR, 
                    "div.modal.fade.in input[type='tel'], div[role='dialog'] input[type='tel']")
            except:
                qty_input = self.driver.find_element(By.XPATH, 
                    "//span[contains(text(), 'Quantity')]/following::input[@type='tel'][1]")
            
            if qty_input:
                qty_input.clear()
                qty_input.send_keys(str(quantity))
                logger.debug(f"Entered quantity: {quantity}")
            
            # Unit Price - find the second tel input for price
            price_inputs = self.driver.find_elements(By.CSS_SELECTOR, 
                "div.modal.fade.in input[type='tel'], div[role='dialog'] input[type='tel']")
            if len(price_inputs) >= 2:
                price_input = price_inputs[1]  # Second tel input is usually price
            else:
                price_input = self.driver.find_element(By.XPATH, 
                    "//span[contains(text(), 'Unit Price')]/following::input[@type='tel'][1]")
            
            if price_input:
                price_input.clear()
                price_input.send_keys(str(unit_price))
                logger.debug(f"Entered unit price: {unit_price}")
            
            # # Set Tax Rate (GST)
            # try:
            #     tax_rate_dropdown = self.driver.find_element(By.XPATH, 
            #         "//span[contains(text(), 'Tax Rate')]/following::input[1]")
            #     tax_rate_dropdown.click()
            #     time.sleep(1)
                
            #     gst_option = self.driver.find_element(By.XPATH, 
            #         "//div[contains(@class, 'wj-listbox-item') and contains(text(), 'GST')]")
            #     gst_option.click()
            # except NoSuchElementException:
            #     logger.warning("Could not set tax rate")

            # Set the Account to be always "5-1021 - Materials"
            try:
                # Find the account combobox input field (might be in modal or main form)
                account_input = None
                
                # Try to find in modal first
                try:
                    modal_inputs = self.driver.find_elements(By.CSS_SELECTOR, 
                        "div.modal.fade.in div.combobox-container input[type='text'], div[role='dialog'] div.combobox-container input[type='text']")
                    # The account field is usually after quantity and price fields
                    if modal_inputs:
                        # Look for the one that's for Account (usually the last combobox in the modal)
                        for input_field in modal_inputs:
                            # Check if this is the account field by looking at its parent structure
                            parent = input_field.find_element(By.XPATH, "./ancestor::div[contains(@class, 'combobox-container')]")
                            if parent:
                                # Check if there's an "Account" label nearby
                                try:
                                    label = input_field.find_element(By.XPATH, 
                                        "./ancestor::div[contains(@class, 'form-group')]//span[contains(text(), 'Account')]")
                                    account_input = input_field
                                    logger.debug("Found account input in modal")
                                    break
                                except:
                                    # Might be the last combobox which is often the account field
                                    if input_field == modal_inputs[-1]:
                                        account_input = input_field
                                        logger.debug("Using last combobox as account input")
                except:
                    pass
                
                # Fallback to finding by label
                if not account_input:
                    account_input = self.driver.find_element(By.XPATH, 
                        "//span[contains(text(), 'Account')]/following::div[contains(@class, 'combobox-container')]//input[@type='text'][1]")
                    logger.debug("Found account input by label")
                
                if account_input:
                    # Clear and type the account code to trigger search
                    account_input.clear()
                    account_input.send_keys("5-1021")  # Type partial code to search
                    logger.debug("Searching for account code: 5-1021 - Materials")
                    
                    # Wait for dropdown to appear with search results
                    time.sleep(1.5)
                    
                    # Look for the dropdown item containing "5-1021" and "Materials"
                    try:
                        # Try to find in dropdown panel
                        account_option = self.driver.find_element(By.XPATH, 
                            "//div[contains(@class, 'wj-dropdown-panel')]//div[contains(@class, 'wj-listbox-item') and (contains(text(), '5-1021') or contains(text(), 'Materials'))]")
                        account_option.click()
                        logger.debug("Selected account: 5-1021 - Materials from dropdown")
                    except:
                        # If dropdown item not found, try pressing Enter to select the first/only result
                        account_input.send_keys(Keys.ENTER)
                        logger.debug("Selected account by pressing Enter (auto-select)")
                else:
                    logger.warning("Could not find account input field")
                    
            except Exception as e:
                logger.warning(f"Could not set account code: {e}")
            
            # Click OK or Save button to add the line item
            try:
                # Look for OK button in modal first
                ok_button = None
                modal_buttons = self.driver.find_elements(By.CSS_SELECTOR, 
                    "div.modal.fade.in button, div[role='dialog'] button")
                
                for button in modal_buttons:
                    button_text = button.text.lower()
                    if 'ok' in button_text or 'save' in button_text or 'add' in button_text:
                        ok_button = button
                        break
                
                if not ok_button:
                    # Fallback to original method
                    ok_button = self.driver.find_element(By.XPATH, 
                        "//button[contains(text(), 'OK') or contains(text(), 'Save') or contains(text(), 'Add')]")
                
                # Use JavaScript click if regular click fails
                try:
                    ok_button.click()
                except ElementClickInterceptedException:
                    logger.debug("Regular click intercepted, using JavaScript click")
                    self.driver.execute_script("arguments[0].click();", ok_button)
                
                logger.success(f"Added line item: {description}")
                
                # Wait for modal to close
                try:
                    self.wait.until(EC.invisibility_of_element_located(
                        (By.CSS_SELECTOR, "div.modal.fade.in, div[role='dialog']")))
                    logger.debug("Modal closed successfully")
                finally:
                    time.sleep(2)  # Fallback wait
                    
            except NoSuchElementException:
                logger.warning("Could not find OK button, line item may not be saved")
            
            return True
            
        except Exception as e:
            logger.error(f"Error adding line item: {e}")
            
            # Try to close any open modal
            try:
                close_buttons = self.driver.find_elements(By.CSS_SELECTOR, 
                    "button.close, button[aria-label='Close'], button[ng-click*='cancel']")
                for button in close_buttons:
                    if button.is_displayed():
                        button.click()
                        logger.debug("Closed modal due to error")
                        break
            except:
                pass
                
            return False
    
    def navigate_to_job_page(self, job_number: str = None) -> bool:
        """
        Navigate back to the Job page by clicking the job number in breadcrumb
        
        Args:
            job_number: Optional job number to navigate to. If not provided, 
                       will try to find it in the breadcrumb
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Try to find and click the job number in the breadcrumb
            # The job number (like JB00206) appears after "Jobs" in the breadcrumb
            breadcrumb = self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "ol.breadcrumb"))
            )
            
            # Find all breadcrumb items
            breadcrumb_items = breadcrumb.find_elements(By.CSS_SELECTOR, "li.active a")
            
            # Look for the job number in breadcrumb (format: JB#####)
            job_link = None
            for item in breadcrumb_items:
                item_text = item.text.strip()
                # Check if this is a job number (starts with JB or similar pattern)
                if item_text and item_text != "Jobs" and ("JB" in item_text.upper() or 
                    (job_number and job_number.upper() in item_text.upper())):
                    job_link = item
                    logger.debug(f"Found job link in breadcrumb: {item_text}")
                    break
            
            if job_link:
                # Click the job number link
                try:
                    job_link.click()
                except ElementClickInterceptedException:
                    # Use JavaScript click if regular click is intercepted
                    self.driver.execute_script("arguments[0].click();", job_link)
                
                logger.success(f"Navigated to job page via breadcrumb")
                time.sleep(2)
                return True
            else:
                logger.error("Could not find job number in breadcrumb and no job number provided")
                return False
                    
        except TimeoutException:
            logger.error("Breadcrumb not found on page")
            return False
        except Exception as e:
            logger.error(f"Error navigating to job page: {e}")
            return False
    
    def navigate_to_notes_tab(self) -> bool:
        """
        Navigate to the Notes tab in a job
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Try to find Notes tab directly
            try:
                notes_tab = self.wait.until(
                    EC.element_to_be_clickable((By.XPATH, 
                        "//a[contains(@ng-click, 'notes') and contains(text(), 'Notes')]"))
                )
                notes_tab.click()
                logger.success("Clicked on Notes tab")
                time.sleep(2)
                return True
            except TimeoutException:
                # If not found, try alternative selector
                logger.info("Notes tab not found with primary selector, trying alternatives...")
                
                try:
                    # Try to find by text only
                    notes_tab = self.driver.find_element(By.XPATH, 
                        "//a[contains(text(), 'Notes')]")
                    notes_tab.click()
                    logger.success("Clicked on Notes tab")
                    time.sleep(2)
                    return True
                except NoSuchElementException:
                    logger.error("Could not find Notes tab")
                    return False
                    
        except Exception as e:
            logger.error(f"Error navigating to Notes tab: {e}")
            return False
    
    def add_invoice_note(self, invoice_data: InvoiceData, pdf_file_path: str) -> bool:
        """
        Add a note with invoice information and attach the PDF file
        
        Args:
            invoice_data: The invoice data object
            pdf_file_path: Path to the PDF file to attach
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Click New Note button
            new_note_button = self.wait.until(
                EC.element_to_be_clickable((By.XPATH, 
                    "//button[contains(@ng-click, 'addNewJobNote') and contains(text(), 'New Note')]"))
            )
            new_note_button.click()
            logger.info("Clicked New Note button")
            time.sleep(2)
            
            # Wait for note form to appear
            try:
                # Find the note textarea
                note_textarea = self.wait.until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, 
                        "div.note-textarea textarea, textarea[ng-model*='note']"))
                )
                
                # Enter the note text with invoice number
                note_text = f"Invoice: {invoice_data.invoice_number}"
                note_textarea.clear()
                note_textarea.send_keys(note_text)
                logger.info(f"Entered note text: {note_text}")
                
                # Attach the PDF file
                try:
                    # Find the file input element
                    file_input = self.driver.find_element(By.CSS_SELECTOR, 
                        "input[type='file'][id='files']")
                    
                    # Make sure the file path is absolute
                    import os
                    if not os.path.isabs(pdf_file_path):
                        pdf_file_path = os.path.abspath(pdf_file_path)
                    
                    # Send the file path to the input
                    file_input.send_keys(pdf_file_path)
                    logger.info(f"Attached file: {pdf_file_path}")
                    time.sleep(2)  # Wait for file to upload
                    
                except Exception as e:
                    logger.warning(f"Could not attach file: {e}")
                
                # Save the note
                try:
                    # Look for OK/Save button with specific selectors
                    save_button = None
                    
                    # Try multiple selectors for the save button
                    save_selectors = [
                        "//button[contains(@class, 'btn-save') and contains(text(), 'OK')]",
                        "//button[contains(@ng-click, 'vm.save()')]",
                        "//button[contains(@class, 'btn-tradify') and contains(@class, 'btn-save')]",
                        "//button[normalize-space(text())='OK']",
                        "//button[contains(text(), 'Save')]"
                    ]
                    
                    for selector in save_selectors:
                        try:
                            save_button = self.driver.find_element(By.XPATH, selector)
                            if save_button and save_button.is_displayed():
                                logger.debug(f"Found save button with selector: {selector}")
                                break
                        except:
                            continue
                    
                    if save_button:
                        # Try regular click first
                        try:
                            save_button.click()
                        except ElementClickInterceptedException:
                            # Use JavaScript click if regular click is intercepted
                            logger.debug("Save button click intercepted, using JavaScript click")
                            self.driver.execute_script("arguments[0].click();", save_button)
                        
                        logger.success("Saved note with invoice information")
                        time.sleep(2)
                    else:
                        logger.warning("Could not find Save/OK button for note")
                        
                except Exception as e:
                    logger.warning(f"Error saving note: {e}")
                
                try:
                    # Look for Save & Continue or Save & Exit buttons
                    save_buttons = self.driver.find_elements(By.XPATH, 
                        "//button[contains(text(), 'Save')]")
                    
                    save_button = None
                    for button in save_buttons:
                        if button.is_displayed() and button.is_enabled():
                            # Prefer "Save & Continue" over "Save & Exit"
                            if "Continue" in button.text:
                                save_button = button
                                break
                            elif not save_button:
                                save_button = button
                    
                    if save_button:
                        # Try regular click first
                        try:
                            save_button.click()
                        except ElementClickInterceptedException:
                            # Use JavaScript click if intercepted
                            logger.debug("Save button click intercepted, using JavaScript click")
                            self.driver.execute_script("arguments[0].click();", save_button)
                        
                        logger.info(f"Clicked {save_button.text} button")
                        time.sleep(3)  # Wait for save to complete
                    else:
                        logger.warning("No save button found")
                        
                except Exception as e:
                    logger.warning(f"Could not click save button: {e}")
                
                return True
                
            except TimeoutException:
                logger.error("Note form did not appear")
                return False
                
        except Exception as e:
            logger.error(f"Error adding invoice note: {e}")
            return False
    
    def save_and_approve_bill(self) -> bool:
        """
        Save and approve the bill
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Check for any open modals and close them first
            try:
                modals = self.driver.find_elements(By.CSS_SELECTOR, 
                    "div.modal.fade.in, div[role='dialog']")
                if modals:
                    logger.debug(f"Found {len(modals)} open modal(s), attempting to close")
                    # Try to find and click OK/Save button in modal
                    modal_buttons = self.driver.find_elements(By.CSS_SELECTOR, 
                        "div.modal.fade.in button, div[role='dialog'] button")
                    for button in modal_buttons:
                        if any(text in button.text.lower() for text in ['ok', 'save', 'done']):
                            try:
                                button.click()
                                time.sleep(1)
                                logger.debug("Closed modal by clicking OK/Save")
                                break
                            except:
                                self.driver.execute_script("arguments[0].click();", button)
                                time.sleep(1)
                                break
            except:
                pass
            
            # Wait for any modals to disappear
            try:
                self.wait.until(EC.invisibility_of_element_located(
                    (By.CSS_SELECTOR, "div.modal.fade.in, div[role='dialog']")))
            except:
                pass
            
            # First save the bill
            try:
                # Look for Save & Continue or Save & Exit buttons
                save_buttons = self.driver.find_elements(By.XPATH, 
                    "//button[contains(text(), 'Save')]")
                
                save_button = None
                for button in save_buttons:
                    if button.is_displayed() and button.is_enabled():
                        # Prefer "Save & Continue" over "Save & Exit"
                        if "Continue" in button.text:
                            save_button = button
                            break
                        elif not save_button:
                            save_button = button
                
                if save_button:
                    # Try regular click first
                    try:
                        save_button.click()
                    except ElementClickInterceptedException:
                        # Use JavaScript click if intercepted
                        logger.debug("Save button click intercepted, using JavaScript click")
                        self.driver.execute_script("arguments[0].click();", save_button)
                    
                    logger.info(f"Clicked {save_button.text} button")
                    time.sleep(3)  # Wait for save to complete
                else:
                    logger.warning("No save button found")
                    
            except Exception as e:
                logger.warning(f"Could not click save button: {e}")
            
            # Then approve it
            try:
                approve_button = self.wait.until(
                    EC.element_to_be_clickable((By.XPATH, 
                        "//button[contains(text(), 'Approve')]"))
                )
                
                # Try regular click first
                try:
                    approve_button.click()
                except ElementClickInterceptedException:
                    # Use JavaScript click if intercepted
                    logger.debug("Approve button click intercepted, using JavaScript click")
                    self.driver.execute_script("arguments[0].click();", approve_button)
                
                logger.success("Bill approved successfully")
                time.sleep(2)
                
                # After approving, click Copy Bill to go back to job
                try:
                    copy_bill_button = self.driver.find_element(By.XPATH, 
                        "//button[contains(text(), 'Copy Bill')]")
                    copy_bill_button.click()
                    logger.info("Clicked Copy Bill to return to job")
                    time.sleep(2)
                except:
                    logger.debug("Copy Bill button not found or not needed")
                
                # After approving, navigate back to job page via breadcrumb
                try:
                    self.navigate_to_job_page()
                    logger.info("Navigated back to job page")
                except:
                    logger.debug("Could not navigate back to job page via breadcrumb")
                
                return True
                
            except TimeoutException:
                logger.warning("Approve button not found or not clickable, bill may be saved but not approved")
                return True  # Still return True if saved
            except Exception as e:
                logger.warning(f"Could not approve bill: {e}")
                return True  # Still return True if saved
                
        except Exception as e:
            logger.error(f"Error saving/approving bill: {e}")
            return False
    
    def process_invoice_for_job(self, job_number: str, invoice_data: InvoiceData, pdf_file_path: str = None) -> bool:
        """
        Complete workflow to add an invoice to a job
        
        Args:
            job_number: Job number to add invoice to
            invoice_data: Parsed invoice data
            pdf_file_path: Optional path to the invoice PDF file for attachment
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Navigate to jobs page
            self.navigate_to_jobs_page()
            
            # Search for the job
            if not self.search_for_job(job_number):
                logger.error(f"Job {job_number} not found")
                return False
            
            # Click on the job
            if not self.click_job(job_number):
                return False
            
            # Navigate to Bills tab
            if not self.navigate_to_bills_tab():
                return False
            
            # Click New Bill
            if not self.click_new_bill():
                return False
            
            # Fill bill information
            if not self.fill_bill_information(invoice_data):
                return False
            
            # Add line items
            if not self.add_line_items(invoice_data):
                return False
            
            # Save and approve (this will also navigate back to job page after approval)
            if not self.save_and_approve_bill():
                return False
            
            # Navigate to Notes tab
            if self.navigate_to_notes_tab():
                # Add a note with invoice information and attachment
                if pdf_file_path:
                    self.add_invoice_note(invoice_data, pdf_file_path)
                else:
                    logger.info("No PDF file path provided, skipping note attachment")
            else:
                logger.warning("Could not navigate to Notes tab, skipping note creation")
            
            logger.success(f"Successfully added invoice to job {job_number}")
            return True
            
        except Exception as e:
            logger.error(f"Error processing invoice for job {job_number}: {e}")
            return False
    
    def save_screenshot(self, filename="tradify_page.png"):
        """Save a screenshot of the current page"""
        try:
            self.driver.save_screenshot(filename)
            logger.info(f"Screenshot saved as {filename}")
        except Exception as e:
            logger.error(f"Error saving screenshot: {e}")
            
    def close(self):
        """Close the browser"""
        if self.driver:
            self.driver.quit()
            logger.info("Browser closed")


def main():
    """Main function to run the automation"""
    import sys
    import argparse
    from pathlib import Path
    from invoice_parser import InvoiceParser
    
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Tradify Selenium Automation')
    parser.add_argument('--job', type=str, help='Job number to search for (e.g., JB00103)')
    parser.add_argument('--invoice', type=str, help='Path to invoice PDF to process')
    parser.add_argument('--no-profile', action='store_true', 
                       help='Run without Chrome profile (no persistent login)')
    parser.add_argument('--headless', action='store_true',
                       help='Run in headless mode')
    parser.add_argument('--profile-name', default='tradify_profile',
                       help='Chrome profile name (default: tradify_profile)')
    parser.add_argument('--test', action='store_true',
                       help='Test mode - just navigate and take screenshots')
    
    args = parser.parse_args()
    
    automation = None
    try:
        # Initialize automation with options
        use_profile = not args.no_profile
        
        logger.info("="*70)
        logger.info("TRADIFY SELENIUM AUTOMATION")
        logger.info("="*70)
        logger.info(f"Profile Mode: {'Enabled' if use_profile else 'Disabled'}")
        logger.info(f"Headless: {'Yes' if args.headless else 'No'}")
        if args.job:
            logger.info(f"Target Job: {args.job}")
        if args.invoice:
            logger.info(f"Invoice File: {args.invoice}")
        logger.info("="*70)
        
        # Initialize automation
        automation = TradifyAutomation(
            headless=args.headless,
            use_profile=use_profile,
            profile_name=args.profile_name
        )
        
        if args.test:
            # Test mode - just navigate and take screenshots
            automation.navigate_to_jobs_page()
            automation.save_screenshot("test_jobs_page.png")
            
            if args.job:
                if automation.search_for_job(args.job):
                    automation.save_screenshot(f"test_search_{args.job}.png")
                    if automation.click_job(args.job):
                        automation.save_screenshot(f"test_job_{args.job}.png")
                        if automation.navigate_to_bills_tab():
                            automation.save_screenshot(f"test_bills_{args.job}.png")
        
        elif args.job and args.invoice:
            # Process invoice for job
            invoice_path = Path(args.invoice)
            if not invoice_path.exists():
                logger.error(f"Invoice file not found: {args.invoice}")
                sys.exit(1)
            
            # Parse the invoice
            logger.info("Parsing invoice...")
            parser = InvoiceParser()
            invoice_data = parser.parse_invoice(invoice_path)
            logger.success(f"Invoice parsed: {invoice_data.supplier} - ${invoice_data.total_amount}")
            
            # Process the invoice
            success = automation.process_invoice_for_job(args.job, invoice_data, invoice_path)
            
            if success:
                logger.success("Invoice processing completed successfully!")
            else:
                logger.error("Invoice processing failed")
                sys.exit(1)
        
        elif args.job:
            # Just search for and open the job
            automation.navigate_to_jobs_page()
            if automation.search_for_job(args.job):
                automation.save_screenshot(f"search_result_{args.job}.png")
                if automation.click_job(args.job):
                    automation.save_screenshot(f"job_page_{args.job}.png")
                    if automation.navigate_to_bills_tab():
                        automation.save_screenshot(f"bills_tab_{args.job}.png")
        
        else:
            # Default - just navigate to jobs page
            automation.navigate_to_jobs_page()
            automation.save_screenshot("tradify_jobs_page.png")
            
        # Keep browser open for manual inspection (optional)
        if not args.headless and not args.test:
            input("\nPress Enter to close the browser...")
        
    except KeyboardInterrupt:
        logger.info("Script interrupted by user")
    except Exception as e:
        logger.error(f"Error in main: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if automation:
            automation.close()


if __name__ == "__main__":
    main()