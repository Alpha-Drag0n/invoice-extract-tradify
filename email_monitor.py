"""
Email Monitor Module
Monitors email inbox for messages with job numbers and PDF attachments
Supports Gmail with App Password authentication via IMAP
"""
import re
import time
import os
import imaplib
import email
from email.header import decode_header
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from loguru import logger
import hashlib

from config import settings


class GmailMonitor:
    """Monitor Gmail inbox for job-related emails with PDF attachments using IMAP and App Password"""
    
    def __init__(self, email_address: str = None, app_password: str = None):
        """
        Initialize Gmail monitor with App Password authentication
        
        Args:
            email_address: Gmail email address
            app_password: Gmail App Password (16-character password from Google Account settings)
        """
        # Get credentials from environment or parameters
        self.email_address = email_address or settings.gmail_address
        self.app_password = app_password or settings.gmail_app_password
        
        if not self.email_address or not self.app_password:
            raise ValueError(
                "Gmail credentials required. Provide email_address and app_password or "
                "set GMAIL_ADDRESS and GMAIL_APP_PASSWORD environment variables."
            )
        
        self.processed_emails_file = Path('processed_gmail_emails.txt')
        self.processed_emails = self._load_processed_emails()
        self.temp_dir = Path('temp')
        self.temp_dir.mkdir(exist_ok=True)
        
        # Compile job number pattern (JB followed by numbers)
        self.job_pattern = re.compile(r'JB\d+')
        
        # IMAP connection
        self.imap = None
        self._connect_imap()
        
        logger.info(f"Gmail monitor initialized for {self.email_address}")
    
    def _connect_imap(self):
        """Connect to Gmail via IMAP"""
        try:
            # Connect to Gmail IMAP server
            logger.info("Connecting to Gmail IMAP server...")
            self.imap = imaplib.IMAP4_SSL('imap.gmail.com', 993)
            
            # Login with app password
            self.imap.login(self.email_address, self.app_password)
            logger.success("Successfully connected to Gmail via IMAP")
            
            # Select inbox
            self.imap.select('INBOX')
            
        except imaplib.IMAP4.error as e:
            logger.error(f"IMAP authentication failed: {e}")
            logger.error("Make sure you're using an App Password, not your regular Gmail password")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to Gmail: {e}")
            raise
    
    def _reconnect_if_needed(self):
        """Reconnect to IMAP if connection is lost"""
        try:
            # Try a simple NOOP command to check connection
            self.imap.noop()
        except:
            logger.warning("IMAP connection lost, reconnecting...")
            self._connect_imap()
    
    def _load_processed_emails(self) -> set:
        """Load set of already processed email IDs"""
        if self.processed_emails_file.exists():
            with open(self.processed_emails_file, 'r') as f:
                return set(line.strip() for line in f if line.strip())
        return set()
    
    def _save_processed_email(self, email_id: str) -> None:
        """Mark an email as processed"""
        self.processed_emails.add(email_id)
        with open(self.processed_emails_file, 'a') as f:
            f.write(f"{email_id}\n")
    
    def _extract_job_number(self, subject: str) -> Optional[str]:
        """
        Extract job number from email subject (JB followed by numbers)
        
        Args:
            subject: Email subject line
            
        Returns:
            Job number if found, None otherwise
        """
        if not subject:
            return None
        
        # Search for job number pattern (JB followed by digits)
        match = self.job_pattern.search(subject)
        if match:
            job_number = match.group(0)
            logger.info(f"Found job number in subject: {job_number}")
            return job_number
        
        return None
    
    def _generate_email_id(self, msg_id: str, subject: str = "") -> str:
        """Generate unique ID for an email"""
        # Use combination of message ID and subject
        unique_string = f"{msg_id}_{subject}"
        return hashlib.md5(unique_string.encode()).hexdigest()
    
    def _decode_mime_header(self, header_value: str) -> str:
        """Decode MIME encoded header values"""
        if not header_value:
            return ""
        
        decoded_parts = []
        for part, encoding in decode_header(header_value):
            if isinstance(part, bytes):
                if encoding:
                    decoded_parts.append(part.decode(encoding, errors='ignore'))
                else:
                    decoded_parts.append(part.decode('utf-8', errors='ignore'))
            else:
                decoded_parts.append(str(part))
        
        return ' '.join(decoded_parts)
    
    def _extract_attachments(self, msg: email.message.Message) -> List[Dict]:
        """Extract PDF attachments from email message"""
        attachments = []
        
        for part in msg.walk():
            # Skip non-attachment parts
            if part.get_content_disposition() != 'attachment':
                continue
            
            filename = part.get_filename()
            if not filename:
                continue
            
            # Decode filename if needed
            filename = self._decode_mime_header(filename)
            
            # Check if it's a PDF
            if filename.lower().endswith('.pdf'):
                try:
                    # Get attachment content
                    content = part.get_payload(decode=True)
                    if content:
                        attachments.append({
                            'filename': filename,
                            'content': content
                        })
                        logger.info(f"Found PDF attachment: {filename}")
                except Exception as e:
                    logger.error(f"Error extracting attachment {filename}: {e}")
        
        return attachments
    
    def _extract_body_text(self, msg: email.message.Message) -> str:
        """Extract plain text body from email message"""
        body_text = ""
        
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition", ""))
            
            # Skip attachments
            if "attachment" in content_disposition:
                continue
            
            # Get plain text parts
            if content_type == "text/plain":
                try:
                    charset = part.get_content_charset() or 'utf-8'
                    body = part.get_payload(decode=True)
                    if body:
                        body_text += body.decode(charset, errors='ignore')
                except Exception as e:
                    logger.warning(f"Error decoding email body: {e}")
        
        return body_text
    
    def fetch_unprocessed_emails(self, days_back: int = 7, max_results: int = 100) -> List[Dict]:
        """
        Fetch unprocessed emails with job numbers starting with JB
        
        Args:
            days_back: Number of days to look back for emails
            max_results: Maximum number of results to return
            
        Returns:
            List of email data dictionaries
        """
        logger.info(f"Fetching Gmail emails from the last {days_back} days...")
        
        # Reconnect if needed
        self._reconnect_if_needed()
        
        emails = []
        
        try:
            # Build search criteria
            since_date = (datetime.now() - timedelta(days=days_back)).strftime("%d-%b-%Y")
            
            # Search for unread emails with attachments
            # Note: IMAP doesn't support direct subject pattern search like "JB*"
            # We'll filter by subject after fetching
            search_criteria = f'(UNSEEN SINCE {since_date})'
            
            logger.debug(f"IMAP search criteria: {search_criteria}")
            
            # Search for emails
            result, data = self.imap.search(None, search_criteria)
            
            if result != 'OK':
                logger.error(f"Email search failed: {result}")
                return []
            
            email_ids = data[0].split()
            logger.info(f"Found {len(email_ids)} unread emails")
            
            # Limit results
            email_ids = email_ids[:max_results]
            
            for email_id in email_ids:
                try:
                    # Fetch email data
                    result, msg_data = self.imap.fetch(email_id, '(RFC822)')
                    
                    if result != 'OK':
                        logger.warning(f"Failed to fetch email {email_id}")
                        continue
                    
                    # Parse email
                    raw_email = msg_data[0][1]
                    msg = email.message_from_bytes(raw_email)
                    
                    # Extract headers
                    subject = self._decode_mime_header(msg.get('Subject', ''))
                    from_email = self._decode_mime_header(msg.get('From', ''))
                    date_str = msg.get('Date', '')
                    message_id = msg.get('Message-ID', '')
                    
                    # Generate unique email ID
                    unique_id = self._generate_email_id(message_id, subject)
                    
                    # Skip if already processed
                    if unique_id in self.processed_emails:
                        logger.debug(f"Skipping already processed email: {subject}")
                        continue
                    
                    # Extract job number from subject
                    job_number = self._extract_job_number(subject)
                    if not job_number:
                        logger.debug(f"No JB pattern found in subject: {subject}")
                        continue
                    
                    # Extract attachments
                    pdf_attachments = self._extract_attachments(msg)
                    
                    if not pdf_attachments:
                        logger.debug(f"No PDF attachments in email: {subject}")
                        continue
                    
                    # Extract body text
                    body_text = self._extract_body_text(msg)
                    
                    # Add email to list
                    email_data = {
                        'id': unique_id,
                        'imap_id': email_id.decode('utf-8'),
                        'subject': subject,
                        'from': from_email,
                        'date': date_str,
                        'job_number': job_number,
                        'attachments': pdf_attachments,
                        'body': body_text
                    }
                    
                    emails.append(email_data)
                    logger.success(f"Found email for job {job_number} with {len(pdf_attachments)} PDF(s)")
                    
                except Exception as e:
                    logger.error(f"Error processing email {email_id}: {e}")
                    continue
            
            logger.info(f"Found {len(emails)} unprocessed emails with JB job numbers and PDFs")
            return emails
            
        except Exception as e:
            logger.error(f"Error fetching emails: {e}")
            return []
    
    def save_attachments(self, email_data: Dict, download_dir: Path = None) -> List[Path]:
        """
        Save email attachments to directory
        
        Args:
            email_data: Email data dictionary with attachments
            download_dir: Directory to save files (defaults to temp_dir)
            
        Returns:
            List of paths to saved PDF files
        """
        saved_files = []
        job_number = email_data['job_number']
        save_dir = download_dir or self.temp_dir
        save_dir.mkdir(exist_ok=True)
        
        for att in email_data['attachments']:
            try:
                # Create unique filename
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"{job_number}_{timestamp}_{att['filename']}"
                filepath = save_dir / filename
                
                # Save file
                with open(filepath, 'wb') as f:
                    f.write(att['content'])
                
                saved_files.append(filepath)
                logger.success(f"✓ Downloaded attachment: {filepath.name}")
                
            except Exception as e:
                logger.error(f"Error saving attachment {att['filename']}: {e}")
        
        return saved_files
    
    def mark_as_read(self, imap_id: str) -> bool:
        """
        Mark an email as read in Gmail
        
        Args:
            imap_id: IMAP email ID
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Reconnect if needed
            self._reconnect_if_needed()
            
            # Mark email as seen
            self.imap.store(imap_id.encode(), '+FLAGS', '\\Seen')
            logger.info(f"Marked email {imap_id} as read")
            return True
        except Exception as e:
            logger.error(f"Error marking email as read: {e}")
            return False
    
    def cleanup_temp_files(self, files: List[Path]) -> None:
        """
        Clean up temporary files
        
        Args:
            files: List of file paths to delete
        """
        for filepath in files:
            try:
                if filepath.exists():
                    filepath.unlink()
                    logger.debug(f"Deleted temp file: {filepath.name}")
            except Exception as e:
                logger.warning(f"Could not delete temp file {filepath}: {e}")
    
    def mark_email_processed(self, email_id: str) -> None:
        """
        Mark an email as processed
        
        Args:
            email_id: Unique email identifier
        """
        self._save_processed_email(email_id)
        logger.info(f"Marked email as processed: {email_id}")
    
    def monitor_continuously(self, callback=None, interval: int = 30, download_dir: Path = None) -> None:
        """
        Monitor Gmail continuously for new emails with JB pattern
        
        Args:
            callback: Optional function to call for each new email (receives email_data dict)
                     If None, will print "hello" and download attachments
            interval: Seconds between checks (default 30)
            download_dir: Directory to save attachments (defaults to temp_dir)
        """
        logger.info(f"Starting continuous Gmail monitoring (checking every {interval} seconds)")
        logger.info("Looking for emails with subjects starting with 'JB' followed by numbers...")
        
        # Default callback: print hello and download attachments
        def default_callback(email_data: Dict) -> bool:
            """Default action: print hello and download attached files"""
            print("\n" + "="*60)
            print(f"🔔 HELLO! New email arrived for job {email_data['job_number']}")
            print(f"📧 Subject: {email_data['subject']}")
            print(f"👤 From: {email_data['from']}")
            print(f"📅 Date: {email_data['date']}")
            print(f"📎 Attachments: {len(email_data['attachments'])} PDF file(s)")
            print("="*60)
            
            # Download attachments
            saved_files = self.save_attachments(email_data, download_dir)
            if saved_files:
                print(f"\n✅ Successfully downloaded {len(saved_files)} file(s):")
                for file_path in saved_files:
                    print(f"   📄 {file_path}")
            
            # Mark as read in Gmail
            if 'imap_id' in email_data:
                self.mark_as_read(email_data['imap_id'])
            
            return True
        
        # Use provided callback or default
        process_email = callback or default_callback
        
        while True:
            try:
                # Fetch unprocessed emails
                emails = self.fetch_unprocessed_emails()
                
                # Process each email
                for email_data in emails:
                    try:
                        logger.info(f"Processing email for job {email_data['job_number']}")
                        
                        # Call callback function
                        success = process_email(email_data)
                        
                        if success:
                            # Mark as processed
                            self.mark_email_processed(email_data['id'])
                        
                    except Exception as e:
                        logger.error(f"Error processing email {email_data['id']}: {e}")
                
                # Wait before next check
                if not emails:
                    logger.debug(f"No new emails. Waiting {interval} seconds before next check...")
                else:
                    logger.debug(f"Processed {len(emails)} email(s). Waiting {interval} seconds...")
                
                time.sleep(interval)
                
            except KeyboardInterrupt:
                logger.info("\n📛 Gmail monitoring stopped by user")
                break
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
                logger.info(f"Retrying in {interval} seconds...")
                time.sleep(interval)
    
    def close(self):
        """Close IMAP connection"""
        try:
            if self.imap:
                self.imap.logout()
                logger.info("IMAP connection closed")
        except:
            pass
    
    def __del__(self):
        """Cleanup on deletion"""
        self.close()


# Example usage and testing
if __name__ == "__main__":
    import sys
    from getpass import getpass
    
    print("\n🚀 Gmail Monitor with JB Pattern Detection (App Password)")
    print("="*60)
    print("This monitor will:")
    print("1. Watch for emails with subjects starting with 'JB' + numbers")
    print("2. Print 'HELLO' when a matching email arrives")
    print("3. Download any PDF attachments automatically")
    print("="*60)
    
    # Check for environment variables or ask for credentials
    email_address = settings.gmail_address
    app_password = settings.gmail_app_password
    
    if not email_address or not app_password:
        print("\n📧 Gmail App Password Setup")
        print("-" * 40)
        print("To use Gmail App Passwords:")
        print("1. Enable 2-Factor Authentication on your Google Account")
        print("2. Go to https://myaccount.google.com/apppasswords")
        print("3. Generate a new app password for 'Mail'")
        print("4. Copy the 16-character password (without spaces)")
        print("-" * 40)
        
        email_address = input("\nEnter your Gmail address: ").strip()
        if not email_address:
            print("❌ Email address is required")
            sys.exit(1)
        
        app_password = getpass("Enter your Gmail App Password (16 characters): ").strip()
        if not app_password:
            print("❌ App password is required")
            sys.exit(1)
        
        # Option to save to .env file
        save_env = input("\nSave credentials to .env file? (y/n): ").strip().lower()
        if save_env == 'y':
            with open('.env', 'a') as f:
                f.write(f"\n# Gmail App Password Configuration\n")
                f.write(f"GMAIL_ADDRESS={email_address}\n")
                f.write(f"GMAIL_APP_PASSWORD={app_password}\n")
            print("✅ Credentials saved to .env file")
    
    try:
        # Initialize Gmail monitor
        print("\n📧 Initializing Gmail monitor...")
        monitor = GmailMonitor(email_address=email_address, app_password=app_password)
        
        # Test mode or continuous monitoring
        print("\n📋 Options:")
        print("1. Test mode - Check for existing emails")
        print("2. Monitor mode - Continuously monitor for new emails")
        print("3. Exit")
        
        choice = input("\nSelect option (1/2/3): ").strip()
        
        if choice == '1':
            # Test mode - fetch recent emails
            print("\n🔍 Checking for recent emails with JB pattern...")
            emails = monitor.fetch_unprocessed_emails(days_back=30, max_results=10)
            
            if not emails:
                print("\n❌ No emails found with JB pattern in subject")
            else:
                for email_data in emails:
                    print(f"\n📧 Email found:")
                    print(f"  Subject: {email_data['subject']}")
                    print(f"  Job Number: {email_data['job_number']}")
                    print(f"  From: {email_data['from']}")
                    print(f"  Date: {email_data['date']}")
                    print(f"  Attachments: {len(email_data['attachments'])} PDF(s)")
                    
                    # Ask if user wants to download
                    download = input("\n  Download attachments? (y/n): ").strip().lower()
                    if download == 'y':
                        pdf_files = monitor.save_attachments(email_data)
                        print(f"  ✅ Saved {len(pdf_files)} files")
                        
                        # Mark as processed
                        monitor.mark_email_processed(email_data['id'])
                        if 'imap_id' in email_data:
                            monitor.mark_as_read(email_data['imap_id'])
        
        elif choice == '2':
            # Continuous monitoring mode
            print("\n🔄 Starting continuous monitoring...")
            print("Press Ctrl+C to stop\n")
            
            # Ask for download directory
            download_choice = input("Download directory (press Enter for 'temp/', or specify path): ").strip()
            download_dir = Path(download_choice) if download_choice else None
            
            # Start monitoring
            monitor.monitor_continuously(download_dir=download_dir, interval=30)
        
        else:
            print("\n👋 Exiting...")
        
        # Close connection
        monitor.close()
            
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        print(f"\n❌ {e}")
    except imaplib.IMAP4.error as e:
        logger.error(f"IMAP error: {e}")
        print(f"\n❌ Gmail authentication failed: {e}")
        print("\nMake sure you're using an App Password, not your regular Gmail password")
        print("Visit: https://myaccount.google.com/apppasswords")
    except KeyboardInterrupt:
        print("\n\n👋 Monitoring stopped by user")
    except Exception as e:
        logger.error(f"Error: {e}")
        print(f"\n❌ An error occurred: {e}")