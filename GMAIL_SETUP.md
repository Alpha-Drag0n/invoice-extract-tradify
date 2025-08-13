# Gmail Monitor Setup Guide

## Overview
This Gmail monitor watches your inbox for emails with subjects starting with "JB" followed by numbers (e.g., JB00201, JB00233) and automatically:
1. Prints "HELLO" when a matching email arrives
2. Downloads any PDF attachments

## Prerequisites
- Python 3.7+
- Gmail account
- Google Cloud Console access

## Setup Instructions

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Enable Gmail API
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select an existing one
3. Navigate to "APIs & Services" > "Library"
4. Search for "Gmail API"
5. Click on "Gmail API" and press "Enable"

### Step 3: Create OAuth2 Credentials
1. In Google Cloud Console, go to "APIs & Services" > "Credentials"
2. Click "Create Credentials" > "OAuth client ID"
3. If prompted, configure the OAuth consent screen:
   - Choose "External" user type (or "Internal" for workspace accounts)
   - Fill in the required fields (app name, user support email, etc.)
   - Add your email to test users
4. For Application type, select "Desktop app"
5. Give it a name (e.g., "Gmail Monitor")
6. Click "Create"
7. Download the credentials JSON file
8. Rename it to `credentials.json` and place it in the project root directory

### Step 4: Configure OAuth Consent Screen (Important!)
1. Go to "APIs & Services" > "OAuth consent screen"
2. Add the following scope: `https://www.googleapis.com/auth/gmail.modify`
   - This scope allows reading emails AND marking them as read
   - Note: If you only need read access without marking as read, use `gmail.readonly` instead
3. Add your Gmail address to "Test users" if in testing mode

## Usage

### Quick Test
Run the email monitor directly:
```bash
python email_monitor.py
```

You'll see a menu:
1. **Test mode** - Check for existing emails with JB pattern
2. **Monitor mode** - Continuously monitor for new emails
3. **Exit**

### First-Time Authentication
On first run, the script will:
1. Open a browser window for Google authentication
2. Ask you to log in and grant permissions
3. Save the authentication token locally (token.pickle)

### Using in Your Code

```python
from email_monitor import GmailMonitor

# Initialize the monitor
monitor = GmailMonitor(credentials_file='credentials.json')

# Option 1: Use default behavior (print hello & download)
monitor.monitor_continuously(interval=30)

# Option 2: Custom callback function
def my_custom_action(email_data):
    print(f"New email for job: {email_data['job_number']}")
    print(f"Subject: {email_data['subject']}")
    
    # Download attachments
    saved_files = monitor.save_attachments(email_data)
    print(f"Downloaded {len(saved_files)} files")
    
    # Your custom logic here...
    
    return True  # Return True if processed successfully

# Start monitoring with custom callback
monitor.monitor_continuously(callback=my_custom_action, interval=60)

# Option 3: One-time check for emails
emails = monitor.fetch_unprocessed_emails(days_back=7)
for email in emails:
    print(f"Found: {email['subject']}")
    # Process email...
```

## Features

### Pattern Matching
The monitor looks for subjects containing "JB" followed by any number of digits:
- ✅ JB00201
- ✅ JB00233
- ✅ JB123
- ✅ JB9999999
- ✅ "Invoice for JB00201 - Project Name"
- ❌ JB (no numbers)
- ❌ ABC123 (wrong prefix)

### Attachment Handling
- Automatically detects PDF attachments
- Downloads with unique filenames: `{job_number}_{timestamp}_{original_name}.pdf`
- Default save location: `temp/` directory
- Custom download directory can be specified

### Email Processing
- Only processes unread emails
- Marks emails as read after processing
- Tracks processed emails to avoid duplicates
- Configurable check interval (default: 30 seconds)

## File Structure
```
project/
├── email_monitor.py      # Main monitor script
├── credentials.json      # Google OAuth2 credentials (you create this)
├── token.pickle         # Saved authentication token (auto-generated)
├── processed_gmail_emails.txt  # Track processed emails
└── temp/               # Default download directory for attachments
```

## Troubleshooting

### "Credentials file not found"
- Ensure `credentials.json` exists in the project directory
- Follow Step 3 to download from Google Cloud Console

### "Access blocked" error
- Make sure Gmail API is enabled in Google Cloud Console
- Check that your email is added to test users in OAuth consent screen
- For production use, submit your app for verification

### "Token expired" error
- Delete `token.pickle` file
- Run the script again to re-authenticate

### No emails detected
- Check that emails have "JB" followed by numbers in the subject
- Ensure emails are unread
- Try increasing `days_back` parameter to search older emails

## Security Notes
- `credentials.json` contains your OAuth2 client secrets - keep it secure
- `token.pickle` contains your access token - don't share it
- The app requests `gmail.modify` scope to read emails and mark them as read
- No emails are deleted or have their content modified
- Only the "unread" label is removed after processing

## Advanced Configuration

### Custom Job Pattern
Modify the regex pattern in `email_monitor.py`:
```python
# Default pattern: JB followed by digits
self.job_pattern = re.compile(r'JB\d+')

# Example: JB with exactly 5 digits
self.job_pattern = re.compile(r'JB\d{5}')

# Example: JB or WO followed by digits
self.job_pattern = re.compile(r'(JB|WO)\d+')
```

### Multiple Gmail Accounts
Create separate token files for each account:
```python
monitor1 = GmailMonitor(token_file='token_account1.pickle')
monitor2 = GmailMonitor(token_file='token_account2.pickle')
```

## Support
For issues or questions, check the error messages in the console output. The monitor includes detailed logging to help diagnose problems.
