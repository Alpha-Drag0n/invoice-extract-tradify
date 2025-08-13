"""
Main Invoice Processing Assistant
Monitors emails, extracts invoice data, and adds to Tradify
"""

import sys
import time
import argparse
from pathlib import Path
from typing import Dict, Optional, List
from datetime import datetime
from loguru import logger

# Import our modules
from email_monitor import GmailMonitor
from invoice_parser import InvoiceParser, InvoiceData
from tradify_selenium import TradifyAutomation
from config import settings


class InvoiceProcessingAssistant:
    """Main assistant that coordinates email monitoring, invoice parsing, and Tradify automation"""
    
    def __init__(self, 
                 use_selenium_profile: bool = True,
                 selenium_headless: bool = False,
                 profile_name: str = "tradify_profile",
                 dry_run: bool = False):
        """
        Initialize the invoice processing assistant
        
        Args:
            use_selenium_profile: Use Chrome profile for persistent login
            selenium_headless: Run browser in headless mode
            profile_name: Chrome profile name
            dry_run: If True, only parse invoices without uploading to Tradify
        """
        self.dry_run = dry_run
        self.use_selenium_profile = use_selenium_profile
        self.selenium_headless = selenium_headless
        self.profile_name = profile_name
        
        # Initialize components
        self.email_monitor = None
        self.invoice_parser = InvoiceParser()
        self.tradify_automation = None
        
        # Track processing statistics
        self.stats = {
            'emails_processed': 0,
            'invoices_parsed': 0,
            'invoices_uploaded': 0,
            'errors': 0,
            'start_time': datetime.now()
        }
        
        # Setup logging
        self._setup_logging()
        
    def _setup_logging(self):
        """Configure logging with file and console output"""
        log_file = Path("invoice_processing.log")
        logger.add(
            log_file,
            rotation="10 MB",
            retention="7 days",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}"
        )
        logger.info("Invoice Processing Assistant initialized")
        
    def initialize_email_monitor(self, credentials_file: str = 'credentials.json') -> bool:
        """
        Initialize Gmail monitor
        
        Args:
            credentials_file: Path to Gmail OAuth2 credentials
            
        Returns:
            bool: True if successful
        """
        try:
            logger.info("Initializing Gmail monitor...")
            self.email_monitor = GmailMonitor(credentials_file=credentials_file)
            logger.success("Gmail monitor initialized successfully")
            return True
        except Exception as e:
            logger.error(f"Failed to initialize Gmail monitor: {e}")
            return False
            
    def initialize_tradify_automation(self) -> bool:
        """
        Initialize Tradify Selenium automation
        
        Returns:
            bool: True if successful
        """
        if self.dry_run:
            logger.info("Dry run mode - skipping Tradify automation initialization")
            return True
            
        try:
            logger.info("Initializing Tradify automation...")
            self.tradify_automation = TradifyAutomation(
                headless=self.selenium_headless,
                use_profile=self.use_selenium_profile,
                profile_name=self.profile_name
            )
            
            # Test navigation to ensure login works
            logger.info("Testing Tradify connection...")
            self.tradify_automation.navigate_to_jobs_page()
            logger.success("Tradify automation initialized and connected")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize Tradify automation: {e}")
            return False
            
    def process_email_invoice(self, email_data: Dict) -> bool:
        """
        Process a single email with invoice attachments
        
        Args:
            email_data: Email data dictionary from GmailMonitor
            
        Returns:
            bool: True if all invoices processed successfully
        """
        job_number = email_data['job_number']
        logger.info(f"Processing email for job {job_number}")
        logger.info(f"  Subject: {email_data['subject']}")
        logger.info(f"  From: {email_data['from']}")
        logger.info(f"  Attachments: {len(email_data['attachments'])} PDF(s)")
        
        # Save attachments temporarily
        saved_files = []
        try:
            saved_files = self.email_monitor.save_attachments(email_data)
            if not saved_files:
                logger.error(f"No attachments saved for job {job_number}")
                return False
                
            # Process each PDF invoice
            all_success = True
            for pdf_file in saved_files:
                try:
                    logger.info(f"Processing invoice: {pdf_file.name}")
                    
                    # Parse the invoice
                    invoice_data = self.invoice_parser.parse_invoice(pdf_file)
                    self.stats['invoices_parsed'] += 1
                    
                    logger.success(f"✓ Parsed invoice from {invoice_data.supplier}")
                    logger.info(f"  Invoice #: {invoice_data.invoice_number}")
                    logger.info(f"  Date: {invoice_data.invoice_date}")
                    logger.info(f"  Total: ${invoice_data.total_amount:.2f}")
                    
                    # Upload to Tradify (unless dry run)
                    if not self.dry_run:
                        success = self.upload_to_tradify(job_number, invoice_data, pdf_file)
                        if success:
                            self.stats['invoices_uploaded'] += 1
                            logger.success(f"✓ Invoice uploaded to Tradify for job {job_number}")
                        else:
                            all_success = False
                            self.stats['errors'] += 1
                            logger.error(f"✗ Failed to upload invoice to Tradify")
                    else:
                        logger.info("Dry run mode - skipping Tradify upload")
                        
                except Exception as e:
                    logger.error(f"Error processing invoice {pdf_file.name}: {e}")
                    self.stats['errors'] += 1
                    all_success = False
                    
            # Mark email as processed if all invoices were handled
            if all_success:
                self.email_monitor.mark_email_processed(email_data['id'])
                if 'gmail_id' in email_data:
                    self.email_monitor.mark_as_read(email_data['gmail_id'])
                self.stats['emails_processed'] += 1
                logger.success(f"✓ Email processed successfully for job {job_number}")
            else:
                logger.warning(f"⚠ Email partially processed for job {job_number}")
                
            return all_success
            
        except Exception as e:
            logger.error(f"Error processing email for job {job_number}: {e}")
            self.stats['errors'] += 1
            return False
            
        finally:
            # Clean up temporary files
            if saved_files:
                self.email_monitor.cleanup_temp_files(saved_files)
                
    def upload_to_tradify(self, job_number: str, invoice_data: InvoiceData, pdf_file: Path) -> bool:
        """
        Upload invoice to Tradify
        
        Args:
            job_number: Job number (e.g., "JB00113")
            invoice_data: Parsed invoice data
            pdf_file: Path to PDF file
            
        Returns:
            bool: True if successful
        """
        try:
            # Ensure Tradify automation is initialized
            if not self.tradify_automation:
                if not self.initialize_tradify_automation():
                    return False
                    
            # Process the invoice in Tradify
            success = self.tradify_automation.process_invoice_for_job(
                job_number=job_number,
                invoice_data=invoice_data,
                pdf_file_path=str(pdf_file)
            )
            
            return success
            
        except Exception as e:
            logger.error(f"Error uploading to Tradify: {e}")
            return False
            
    def monitor_emails_continuously(self, 
                                   check_interval: int = 30,
                                   days_back: int = 7,
                                   max_retries: int = 3) -> None:
        """
        Continuously monitor emails and process invoices
        
        Args:
            check_interval: Seconds between email checks
            days_back: Number of days to look back for emails
            max_retries: Maximum retries for failed processing
        """
        logger.info("="*70)
        logger.info("STARTING CONTINUOUS EMAIL MONITORING")
        logger.info(f"Check interval: {check_interval} seconds")
        logger.info(f"Looking back: {days_back} days")
        logger.info(f"Dry run: {self.dry_run}")
        logger.info("="*70)
        
        # Initialize email monitor
        if not self.email_monitor:
            if not self.initialize_email_monitor():
                logger.error("Cannot start monitoring without email access")
                return
                
        # Initialize Tradify if not in dry run mode
        if not self.dry_run and not self.tradify_automation:
            if not self.initialize_tradify_automation():
                logger.warning("Tradify not initialized - will retry when needed")
                
        retry_queue = []  # Queue for failed emails to retry
        
        while True:
            try:
                # Process retry queue first
                if retry_queue:
                    logger.info(f"Processing {len(retry_queue)} emails from retry queue...")
                    new_retry_queue = []
                    for email_data, retry_count in retry_queue:
                        if retry_count < max_retries:
                            logger.info(f"Retry {retry_count + 1}/{max_retries} for job {email_data['job_number']}")
                            if not self.process_email_invoice(email_data):
                                new_retry_queue.append((email_data, retry_count + 1))
                        else:
                            logger.error(f"Max retries reached for job {email_data['job_number']}")
                            self.stats['errors'] += 1
                    retry_queue = new_retry_queue
                    
                # Fetch new unprocessed emails
                emails = self.email_monitor.fetch_unprocessed_emails(
                    days_back=days_back,
                    max_results=100
                )
                
                if emails:
                    logger.info(f"Found {len(emails)} new email(s) to process")
                    
                    for email_data in emails:
                        success = self.process_email_invoice(email_data)
                        if not success:
                            # Add to retry queue
                            retry_queue.append((email_data, 0))
                            
                    # Print statistics
                    self.print_statistics()
                else:
                    logger.debug(f"No new emails. Next check in {check_interval} seconds...")
                    
                # Wait before next check
                time.sleep(check_interval)
                
            except KeyboardInterrupt:
                logger.info("\n📛 Monitoring stopped by user")
                break
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
                logger.info(f"Retrying in {check_interval} seconds...")
                time.sleep(check_interval)
                
        # Final statistics
        self.print_statistics(final=True)
        
    def process_single_invoice(self, pdf_path: str, job_number: str) -> bool:
        """
        Process a single invoice file
        
        Args:
            pdf_path: Path to PDF invoice
            job_number: Job number to add invoice to
            
        Returns:
            bool: True if successful
        """
        pdf_file = Path(pdf_path)
        if not pdf_file.exists():
            logger.error(f"Invoice file not found: {pdf_path}")
            return False
            
        try:
            logger.info(f"Processing invoice: {pdf_file.name}")
            
            # Parse the invoice
            invoice_data = self.invoice_parser.parse_invoice(pdf_file)
            self.stats['invoices_parsed'] += 1
            
            logger.success(f"✓ Parsed invoice from {invoice_data.supplier}")
            logger.info(f"  Invoice #: {invoice_data.invoice_number}")
            logger.info(f"  Date: {invoice_data.invoice_date}")
            logger.info(f"  Total: ${invoice_data.total_amount:.2f}")
            
            # Upload to Tradify (unless dry run)
            if not self.dry_run:
                # Initialize Tradify if needed
                if not self.tradify_automation:
                    if not self.initialize_tradify_automation():
                        return False
                        
                success = self.upload_to_tradify(job_number, invoice_data, pdf_file)
                if success:
                    self.stats['invoices_uploaded'] += 1
                    logger.success(f"✓ Invoice uploaded to Tradify for job {job_number}")
                    return True
                else:
                    self.stats['errors'] += 1
                    logger.error(f"✗ Failed to upload invoice to Tradify")
                    return False
            else:
                logger.info("Dry run mode - skipping Tradify upload")
                return True
                
        except Exception as e:
            logger.error(f"Error processing invoice: {e}")
            self.stats['errors'] += 1
            return False
            
    def print_statistics(self, final: bool = False):
        """Print processing statistics"""
        runtime = datetime.now() - self.stats['start_time']
        hours, remainder = divmod(runtime.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        
        logger.info("")
        logger.info("="*50)
        logger.info(f"{'FINAL ' if final else ''}STATISTICS")
        logger.info("-"*50)
        logger.info(f"Runtime: {hours:02d}:{minutes:02d}:{seconds:02d}")
        logger.info(f"Emails processed: {self.stats['emails_processed']}")
        logger.info(f"Invoices parsed: {self.stats['invoices_parsed']}")
        logger.info(f"Invoices uploaded: {self.stats['invoices_uploaded']}")
        logger.info(f"Errors: {self.stats['errors']}")
        logger.info("="*50)
        logger.info("")
        
    def cleanup(self):
        """Clean up resources"""
        if self.tradify_automation:
            try:
                self.tradify_automation.close()
                logger.info("Tradify automation closed")
            except:
                pass


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description='Invoice Processing Assistant - Automates invoice extraction and Tradify upload',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Monitor emails continuously
  python main.py monitor
  
  # Process a single invoice file
  python main.py single --invoice invoice.pdf --job JB00113
  
  # Test email fetching without processing
  python main.py test-email
  
  # Dry run - parse invoices without uploading
  python main.py monitor --dry-run
  
  # Run in headless mode
  python main.py monitor --headless
        """
    )
    
    # Add subcommands
    subparsers = parser.add_subparsers(dest='command', help='Command to run')
    
    # Monitor command
    monitor_parser = subparsers.add_parser('monitor', help='Monitor emails continuously')
    monitor_parser.add_argument('--interval', type=int, default=30,
                               help='Check interval in seconds (default: 30)')
    monitor_parser.add_argument('--days-back', type=int, default=7,
                               help='Days to look back for emails (default: 7)')
    monitor_parser.add_argument('--dry-run', action='store_true',
                               help='Parse invoices without uploading to Tradify')
    monitor_parser.add_argument('--headless', action='store_true',
                               help='Run browser in headless mode')
    monitor_parser.add_argument('--no-profile', action='store_true',
                               help='Disable Chrome profile (no persistent login)')
    
    # Single invoice command
    single_parser = subparsers.add_parser('single', help='Process a single invoice')
    single_parser.add_argument('--invoice', required=True,
                              help='Path to invoice PDF file')
    single_parser.add_argument('--job', required=True,
                              help='Job number (e.g., JB00113)')
    single_parser.add_argument('--dry-run', action='store_true',
                              help='Parse invoice without uploading to Tradify')
    single_parser.add_argument('--headless', action='store_true',
                              help='Run browser in headless mode')
    single_parser.add_argument('--no-profile', action='store_true',
                              help='Disable Chrome profile (no persistent login)')
    
    # Test email command
    test_parser = subparsers.add_parser('test-email', help='Test email fetching')
    test_parser.add_argument('--days-back', type=int, default=7,
                            help='Days to look back for emails (default: 7)')
    
    # Parse arguments
    args = parser.parse_args()
    
    # Show help if no command
    if not args.command:
        parser.print_help()
        sys.exit(1)
        
    # Create assistant instance
    assistant = None
    
    try:
        if args.command == 'monitor':
            # Continuous monitoring mode
            assistant = InvoiceProcessingAssistant(
                use_selenium_profile=not args.no_profile,
                selenium_headless=args.headless,
                dry_run=args.dry_run
            )
            
            assistant.monitor_emails_continuously(
                check_interval=args.interval,
                days_back=args.days_back
            )
            
        elif args.command == 'single':
            # Single invoice processing
            assistant = InvoiceProcessingAssistant(
                use_selenium_profile=not args.no_profile,
                selenium_headless=args.headless,
                dry_run=args.dry_run
            )
            
            success = assistant.process_single_invoice(
                pdf_path=args.invoice,
                job_number=args.job
            )
            
            if success:
                logger.success("✅ Invoice processed successfully!")
                sys.exit(0)
            else:
                logger.error("❌ Invoice processing failed")
                sys.exit(1)
                
        elif args.command == 'test-email':
            # Test email fetching
            logger.info("Testing email connection and fetching...")
            
            monitor = GmailMonitor()
            emails = monitor.fetch_unprocessed_emails(
                days_back=args.days_back,
                max_results=10
            )
            
            if emails:
                logger.success(f"✓ Found {len(emails)} email(s) with JB pattern:")
                for email in emails:
                    logger.info(f"  • Job {email['job_number']}: {email['subject']}")
                    logger.info(f"    From: {email['from']}")
                    logger.info(f"    PDFs: {len(email['attachments'])}")
            else:
                logger.info("No emails found with JB pattern in subject")
                
    except KeyboardInterrupt:
        logger.info("\n⛔ Process interrupted by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        if assistant:
            assistant.cleanup()
            

if __name__ == "__main__":
    main()