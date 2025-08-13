# 📊 Invoice Processing Assistant for Tradify

An intelligent automation system that monitors Gmail for job-related invoices, extracts data using AI, and automatically uploads them to Tradify HQ - streamlining your accounts payable workflow.

## 🌟 Overview

This system eliminates manual invoice data entry by:
1. **Monitoring Gmail** for emails containing job numbers (JB pattern)
2. **Extracting invoice data** from PDF attachments using AI (LlamaIndex + OpenAI)
3. **Automatically uploading** bills to the correct jobs in Tradify HQ
4. **Attaching PDF copies** as notes for record keeping

## ✨ Key Features

### 📧 **Email Monitoring**
- OAuth2 Gmail integration for secure access
- Monitors for emails with job numbers (JB00201, JB00233, etc.)
- Processes multiple PDF attachments per email
- Marks emails as read after processing
- Tracks processed emails to avoid duplicates

### 📄 **Intelligent Invoice Parsing**
- AI-powered extraction using LlamaIndex and OpenAI GPT-4
- Automatically detects supplier (CNW, TLE Electrical Wholesalers, L&H)
- Extracts invoice numbers, dates, amounts, and line items
- Handles various invoice formats and layouts
- Validates and normalizes extracted data

### 🔄 **Tradify Integration**
- Selenium-based automation for reliable interaction
- Persistent Chrome profiles for 2FA session management
- Creates bills with proper supplier association
- Adds line items with correct account codes (5-1021 - Materials)
- Approves bills and attaches PDF copies as notes
- Comprehensive error handling and retry logic

## 🚀 Quick Start

### Prerequisites

1. **Python 3.8+** installed
2. **Google Chrome** browser
3. **Gmail API credentials** (see [Gmail Setup Guide](GMAIL_SETUP.md))
4. **Tradify account** with login credentials
5. **OpenAI API key** for invoice parsing

### Installation

1. Clone the repository:
```bash
git clone https://github.com/chai-dev682/invoice-extract-tradify.git
cd invoice-extract-tradify
```

2. Create virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Set up environment variables:
```bash
cp env.example .env
# Edit .env with your credentials:
# - OPENAI_API_KEY
# - TRADIFY_USERNAME
# - TRADIFY_PASSWORD
```

5. Set up Gmail OAuth2:
```bash
# Download credentials.json from Google Cloud Console
# Place in project root
# Run test to authenticate:
python main.py test-email
```

## 📖 Usage

### Continuous Email Monitoring

Start the automated monitoring system:
```bash
python main.py monitor
```

With custom settings:
```bash
# Check every 60 seconds, look back 14 days
python main.py monitor --interval 60 --days-back 14

# Dry run mode (parse without uploading)
python main.py monitor --dry-run

# Headless mode for server deployment
python main.py monitor --headless --interval 120
```

### Process Single Invoice

Manually process a specific invoice:
```bash
python main.py single --invoice path/to/invoice.pdf --job JB00113
```

### Test Email Connection

Verify Gmail integration:
```bash
python main.py test-email --days-back 30
```

## 🔧 Configuration

### Environment Variables (.env)

```env
# OpenAI Configuration
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=gpt-4-turbo-preview  # or gpt-3.5-turbo

# Tradify Credentials
TRADIFY_USERNAME=your_email@example.com
TRADIFY_PASSWORD=your_password

# Optional Settings
LOG_LEVEL=INFO
TEMP_DIR=temp
```

### Command Line Options

| Option | Description | Default |
|--------|-------------|---------|
| `--interval` | Email check frequency (seconds) | 30 |
| `--days-back` | Days to look back for emails | 7 |
| `--dry-run` | Parse without uploading to Tradify | False |
| `--headless` | Run browser in background | False |
| `--no-profile` | Disable Chrome profile persistence | False |
| `--max-retries` | Max retry attempts for failed processing | 3 |

## 📊 Processing Workflow

```mermaid
graph TD
    A[Gmail Monitor] -->|Fetch Emails| B[Filter JB Pattern]
    B -->|Download PDFs| C[Save Attachments]
    C -->|Parse Invoice| D[LlamaIndex + GPT-4]
    D -->|Extract Data| E[Invoice Data Object]
    E -->|Upload| F[Tradify Automation]
    F -->|Search Job| G[Navigate to Job]
    G -->|Create Bill| H[Fill Invoice Details]
    H -->|Add Items| I[Save & Approve]
    I -->|Attach PDF| J[Add Note with File]
    J -->|Complete| K[Mark Email Processed]
    K -->|Cleanup| L[Delete Temp Files]
```

## 🗂️ Project Structure

```
invoice-extract-tradify/
├── main.py                 # Main orchestrator and CLI
├── email_monitor.py        # Gmail integration and monitoring
├── invoice_parser.py       # AI-powered invoice extraction
├── tradify_selenium.py     # Tradify automation
├── config.py              # Configuration management
├── requirements.txt       # Python dependencies
├── .env.example          # Environment variables template
├── credentials.json      # Gmail OAuth2 credentials (user provided)
├── token.pickle          # Gmail auth token (auto-generated)
├── chrome_profiles/      # Persistent browser profiles
├── temp/                 # Temporary PDF storage
├── invoice_processing.log # Application logs
└── processed_gmail_emails.txt # Tracking file
```

## 🔐 Security Features

- **OAuth2 Authentication**: Secure Gmail access without password storage
- **Environment Variables**: Sensitive credentials kept in .env file
- **Chrome Profiles**: Persistent 2FA sessions reduce login frequency
- **Temporary File Cleanup**: PDFs deleted after processing
- **Error Logging**: Comprehensive logging without exposing credentials

## 📈 Monitoring & Statistics

The system provides real-time statistics:
- Emails processed
- Invoices parsed
- Successful uploads
- Error count
- Runtime duration

Example output:
```
==================================================
STATISTICS
--------------------------------------------------
Runtime: 02:45:30
Emails processed: 47
Invoices parsed: 52
Invoices uploaded: 51
Errors: 1
==================================================
```

## 🐛 Troubleshooting

### Common Issues

1. **Gmail Authentication Failed**
   - Ensure credentials.json is in project root
   - Delete token.pickle and re-authenticate
   - Check Gmail API is enabled in Google Cloud Console

2. **Tradify Login Issues**
   - Verify credentials in .env file
   - Delete chrome_profiles folder to reset session
   - Try manual login first with `--no-profile` flag

3. **Invoice Parsing Errors**
   - Check OpenAI API key is valid
   - Ensure PDF is readable (not scanned image)
   - Review invoice_processing.log for details

4. **Selenium Errors**
   - Update Chrome browser to latest version
   - Install/update ChromeDriver
   - Try running without headless mode first

### Debug Mode

Enable detailed logging:
```bash
LOG_LEVEL=DEBUG python main.py monitor
```

View logs:
```bash
tail -f invoice_processing.log
```

## 🤝 Supported Suppliers

Currently configured for:
- **CNW** - Electrical wholesaler
- **TLE Electrical Wholesalers**
- **L&H** - Electrical supplies

To add more suppliers, update the validation in `invoice_parser.py`.

## 📝 Requirements

### System Requirements
- Python 3.8 or higher
- Google Chrome browser
- 2GB RAM minimum
- Internet connection

### Python Dependencies
- `selenium>=4.0.0` - Browser automation
- `llama-index>=0.9.0` - AI document processing
- `openai>=1.0.0` - GPT integration
- `google-auth>=2.0.0` - Gmail OAuth2
- `google-auth-oauthlib>=1.0.0` - OAuth flow
- `google-auth-httplib2>=0.1.0` - HTTP auth
- `google-api-python-client>=2.0.0` - Gmail API
- `python-dotenv>=1.0.0` - Environment management
- `loguru>=0.7.0` - Advanced logging
- `pydantic>=2.0.0` - Data validation

## 🚦 Development Status

- ✅ Gmail monitoring with OAuth2
- ✅ AI-powered invoice parsing
- ✅ Tradify bill creation
- ✅ PDF attachment handling
- ✅ Error recovery and retries
- ✅ Chrome profile persistence
- ✅ Production logging
- 🔄 Multi-supplier support (expanding)
- 📋 Dashboard interface (planned)

## 📄 License

This project is proprietary software. All rights reserved.

## 🆘 Support

For issues or questions:
1. Check the troubleshooting section
2. Review logs in `invoice_processing.log`
3. Ensure all dependencies are up to date
4. Verify API keys and credentials

## 🎯 Best Practices

1. **Regular Monitoring**: Check logs periodically for errors
2. **Backup Credentials**: Keep secure copies of credentials.json and .env
3. **Update Dependencies**: Run `pip install -r requirements.txt --upgrade` monthly
4. **Test First**: Use `--dry-run` mode when testing changes
5. **Clean Profiles**: Delete chrome_profiles folder if login issues persist

## 🔄 Typical Workflow Example

```bash
# 1. Initial setup and test
python main.py test-email

# 2. Test with a single invoice
python main.py single --invoice sample.pdf --job JB00113 --dry-run

# 3. Start monitoring (with manual browser for first 2FA)
python main.py monitor --interval 60

# 4. Production deployment (headless)
python main.py monitor --headless --interval 120
```

---

**Built with ❤️ to automate invoice processing and save valuable time**