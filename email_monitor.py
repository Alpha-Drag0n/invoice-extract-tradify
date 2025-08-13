"""
Email Monitor Module
Monitors email inbox for messages with job numbers and PDF attachments
Supports Gmail OAuth2 authentication
"""
import re
import time
import os
import pickle
import base64
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from loguru import logger
import hashlib

# Gmail OAuth2 imports
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import settings


# Gmail OAuth2 scopes
GMAIL_SCOPES = ['https://www.googleapis.com/auth/gmail.modify']


class GmailMonitor:
    """Monitor Gmail inbox for job-related emails with PDF attachments using OAuth2"""
    
    def __init__(self, credentials_file: str = 'credentials.json', token_file: str = 'token.pickle'):
        """
        Initialize Gmail monitor with OAuth2 authentication
        
        Args:
            credentials_file: Path to the OAuth2 credentials JSON file from Google Cloud Console
            token_file: Path to store the authentication token
        """
        self.credentials_file = credentials_file
        self.token_file = token_file
        self.processed_emails_file = Path('processed_gmail_emails.txt')
        self.processed_emails = self._load_processed_emails()
        self.temp_dir = Path('temp')
        self.temp_dir.mkdir(exist_ok=True)
        
        # Compile job number pattern (JB followed by numbers)
        self.job_pattern = re.compile(r'JB\d+')
        
        # Authenticate and build Gmail service
        self.service = self._authenticate_gmail()
        
        logger.info("Gmail monitor initialized with OAuth2")
    
    def _authenticate_gmail(self):
        """Authenticate with Gmail using OAuth2"""
        creds = None
        
        # Load existing token
        if os.path.exists(self.token_file):
            with open(self.token_file, 'rb') as token:
                creds = pickle.load(token)
        
        # If there are no (valid) credentials available, let the user log in
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                logger.info("Refreshing expired token...")
                creds.refresh(Request())
            else:
                if not os.path.exists(self.credentials_file):
                    raise FileNotFoundError(
                        f"Credentials file '{self.credentials_file}' not found. "
                        "Please download it from Google Cloud Console."
                    )
                
                logger.info("Starting OAuth2 authentication flow...")
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_file, GMAIL_SCOPES
                )
                creds = flow.run_local_server(port=0)
            
            # Save the credentials for the next run
            with open(self.token_file, 'wb') as token:
                pickle.dump(creds, token)
            logger.success("Authentication successful, token saved")
        
        # Build the Gmail service
        try:
            service = build('gmail', 'v1', credentials=creds)
            logger.success("Gmail service built successfully")
            return service
        except Exception as e:
            logger.error(f"Failed to build Gmail service: {e}")
            raise
    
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
    
    def _get_message_details(self, msg_id: str) -> Optional[Dict]:
        """
        Get full message details from Gmail API
        
        Args:
            msg_id: Gmail message ID
            
        Returns:
            Message details dictionary or None if error
        """
        try:
            message = self.service.users().messages().get(
                userId='me',
                id=msg_id
            ).execute()
            return message
        except HttpError as error:
            logger.error(f"An error occurred fetching message {msg_id}: {error}")
            return None
    
    def _extract_message_parts(self, payload: Dict, parts_list: List = None) -> List:
        """
        Recursively extract all parts from a message payload
        
        Args:
            payload: Message payload dictionary
            parts_list: List to accumulate parts
            
        Returns:
            List of message parts
        """
        if parts_list is None:
            parts_list = []
        
        if 'parts' in payload:
            for part in payload['parts']:
                self._extract_message_parts(part, parts_list)
        else:
            parts_list.append(payload)
        
        return parts_list
    
    def _download_attachment(self, msg_id: str, att_id: str) -> bytes:
        """
        Download an attachment from Gmail
        
        Args:
            msg_id: Message ID
            att_id: Attachment ID
            
        Returns:
            Attachment data as bytes
        """
        try:
            attachment = self.service.users().messages().attachments().get(
                userId='me',
                messageId=msg_id,
                id=att_id
            ).execute()
            
            data = attachment['data']
            file_data = base64.urlsafe_b64decode(data.encode('UTF-8'))
            return file_data
        except HttpError as error:
            logger.error(f"An error occurred downloading attachment: {error}")
            return b''
    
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
        
        emails = []
        
        try:
            # Build query for Gmail API
            # Search for emails with subject containing JB pattern
            query_parts = [
                'is:unread',  # Only unread emails
                'has:attachment',  # Has attachments
                # 'subject:JB'  # Subject contains JB
            ]
            
            # Add date filter
            date_filter = (datetime.now() - timedelta(days=days_back)).strftime('%Y/%m/%d')
            query_parts.append(f'after:{date_filter}')
            
            query = ' '.join(query_parts)
            logger.debug(f"Gmail search query: {query}")
            
            # Search for messages
            results = self.service.users().messages().list(
                userId='me',
                q=query,
                maxResults=max_results
            ).execute()
            
            messages = results.get('messages', [])
            logger.info(f"Found {len(messages)} potential emails")
            
            for msg_ref in messages:
                try:
                    msg_id = msg_ref['id']
                    
                    # Get full message details
                    message = self._get_message_details(msg_id)
                    if not message:
                        continue
                    
                    # Extract headers
                    headers = {h['name']: h['value'] for h in message['payload'].get('headers', [])}
                    subject = headers.get('Subject', '')
                    from_email = headers.get('From', '')
                    date_str = headers.get('Date', '')
                    
                    # Generate unique email ID
                    email_id = self._generate_email_id(msg_id, subject)
                    
                    # Skip if already processed
                    if email_id in self.processed_emails:
                        logger.debug(f"Skipping already processed email: {subject}")
                        continue
                    
                    # Extract job number from subject
                    job_number = self._extract_job_number(subject)
                    if not job_number:
                        logger.debug(f"No JB pattern found in subject: {subject}")
                        continue
                    
                    # Extract all parts from the message
                    parts = self._extract_message_parts(message['payload'])
                    
                    # Find PDF attachments
                    pdf_attachments = []
                    body_text = ""
                    
                    for part in parts:
                        mime_type = part.get('mimeType', '')
                        filename = part.get('filename', '')
                        
                        # Extract body text
                        if mime_type == 'text/plain' and not filename:
                            data = part.get('body', {}).get('data', '')
                            if data:
                                body_text = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                        
                        # Check for PDF attachments
                        if filename and filename.lower().endswith('.pdf'):
                            att_id = part.get('body', {}).get('attachmentId')
                            if att_id:
                                # Download the attachment
                                file_data = self._download_attachment(msg_id, att_id)
                                if file_data:
                                    pdf_attachments.append({
                                        'filename': filename,
                                        'content': file_data
                                    })
                                    logger.info(f"Found PDF attachment: {filename}")
                    
                    if not pdf_attachments:
                        logger.debug(f"No PDF attachments in email: {subject}")
                        continue
                    
                    # Add email to list
                    email_data = {
                        'id': email_id,
                        'gmail_id': msg_id,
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
                    logger.error(f"Error processing message {msg_ref.get('id', 'unknown')}: {e}")
                    continue
            
            logger.info(f"Found {len(emails)} unprocessed emails with JB job numbers and PDFs")
            return emails
            
        except HttpError as error:
            logger.error(f"Gmail API error: {error}")
            return []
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
    
    def mark_as_read(self, gmail_id: str) -> bool:
        """
        Mark an email as read in Gmail
        
        Args:
            gmail_id: Gmail message ID
            
        Returns:
            True if successful, False otherwise
        """
        try:
            self.service.users().messages().modify(
                userId='me',
                id=gmail_id,
                body={'removeLabelIds': ['UNREAD']}
            ).execute()
            logger.info(f"Marked email {gmail_id} as read")
            return True
        except HttpError as error:
            logger.error(f"Error marking email as read: {error}")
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
            if 'gmail_id' in email_data:
                self.mark_as_read(email_data['gmail_id'])
            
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


# Example usage and testing
if __name__ == "__main__":
    import sys
    
    print("\n🚀 Gmail Monitor with JB Pattern Detection")
    print("="*60)
    print("This monitor will:")
    print("1. Watch for emails with subjects starting with 'JB' + numbers")
    print("2. Print 'HELLO' when a matching email arrives")
    print("3. Download any PDF attachments automatically")
    print("="*60)
    
    # Check for credentials file
    credentials_file = 'credentials.json'
    if not os.path.exists(credentials_file):
        print("\n⚠️  WARNING: credentials.json not found!")
        print("\nTo use Gmail OAuth2 authentication:")
        print("1. Go to https://console.cloud.google.com/")
        print("2. Create a new project or select existing one")
        print("3. Enable Gmail API")
        print("4. Create OAuth 2.0 credentials")
        print("5. Download the credentials as 'credentials.json'")
        print("6. Place it in the current directory")
        print("\nPress Enter to exit...")
        input()
        sys.exit(1)
    
    try:
        # Initialize Gmail monitor
        print("\n📧 Initializing Gmail monitor...")
        monitor = GmailMonitor(credentials_file=credentials_file)
        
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
                for email in emails:
                    print(f"\n📧 Email found:")
                    print(f"  Subject: {email['subject']}")
                    print(f"  Job Number: {email['job_number']}")
                    print(f"  From: {email['from']}")
                    print(f"  Date: {email['date']}")
                    print(f"  Attachments: {len(email['attachments'])} PDF(s)")
                    
                    # Ask if user wants to download
                    download = input("\n  Download attachments? (y/n): ").strip().lower()
                    if download == 'y':
                        pdf_files = monitor.save_attachments(email)
                        print(f"  ✅ Saved {len(pdf_files)} files")
                        
                        # Mark as processed
                        monitor.mark_email_processed(email['id'])
                        if 'gmail_id' in email:
                            monitor.mark_as_read(email['gmail_id'])
        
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
            
    except FileNotFoundError as e:
        logger.error(f"Credentials file error: {e}")
        print("\n❌ Please ensure credentials.json exists in the current directory")
    except KeyboardInterrupt:
        print("\n\n👋 Monitoring stopped by user")
    except Exception as e:
        logger.error(f"Error: {e}")
        print(f"\n❌ An error occurred: {e}")
