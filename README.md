# Gmail-Notion Job Application Tracker

A Python script that automatically tracks job applications by syncing Gmail emails with a Notion database. The script identifies sent job applications, acknowledgments, and replies to update your job application status in Notion.

## Features

- **Automatic Application Detection**: Scans sent emails for job applications
- **Status Tracking**: Updates application status based on email content (Applied, Interviewing, Rejected, etc.)
- **Company Detection**: Automatically extracts company names from email addresses and content
- **Notion Integration**: Creates and updates pages in your Notion job tracking database
- **State Management**: Tracks processed emails to avoid duplicates

## Setup

### Prerequisites

1. **Python 3.7+**
2. **Gmail API Access**: You'll need to set up Gmail API credentials
3. **Notion Integration**: Create a Notion integration and database
4. **Git** (for version control)

### Installation

1. **Clone or download this repository**
2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Set up Gmail API**:
   - Go to [Google Cloud Console](https://console.cloud.google.com/)
   - Create a new project or select existing one
   - Enable Gmail API
   - Create credentials (OAuth 2.0 Client ID)
   - Download the credentials file as `credentials.json`
   - Place it in the same directory as the script

4. **Set up Notion**:
   - Go to [Notion Integrations](https://www.notion.so/my-integrations)
   - Create a new integration
   - Copy the integration token
   - Create a database in Notion with the following properties:
     - Job Title (Title)
     - Company (Rich Text)
     - Status (Select: Applied, Interviewing, Assessment, Offer, Rejected)
     - Date Applied (Date)
     - Email Thread (URL)
     - Thread ID (Rich Text)
     - Subject (Rich Text)
     - Source (Select: Email, LinkedIn, etc.)

5. **Environment Variables**:
   Create a `.env` file with:
   ```
   NOTION_TOKEN=your_notion_integration_token
   NOTION_DATABASE_ID=your_database_id
   LOOKBACK_DAYS=14
   ENV_FILE=path/to/your/.env
   ```

### Usage

Run the script:
```bash
python notion_gmail_job_tracker_ackplus.py
```

The script will:
1. Scan your sent emails for job applications
2. Look for acknowledgments and replies
3. Create or update Notion pages accordingly
4. Update application status based on email content

## Configuration

### Email Queries

The script uses predefined queries to find relevant emails:

- **Sent Applications**: `in:sent newer_than:{days}d ("apply" OR "application" OR "applied" OR "position" OR "resume" OR "cv" OR "submitted")`
- **Replies**: `in:inbox newer_than:{days}d -from:me`
- **Acknowledgments**: `in:inbox newer_than:40d -from:me ("thank you for your application" OR "we received your application" OR "application received"...)`

### Status Rules

The script automatically updates status based on email content:

- **Rejected**: Keywords like "reject", "unfortunately", "decided to move"
- **Interviewing**: Keywords like "interview", "schedule", "meeting"
- **Assessment**: Keywords like "assessment", "take-home", "homework"
- **Offer**: Keywords like "offer", "compensation", "accepted"

## File Structure

```
├── notion_gmail_job_tracker_ackplus.py  # Main script
├── requirements.txt                     # Python dependencies
├── .env                                 # Environment variables (not tracked)
├── credentials.json                     # Gmail API credentials (not tracked)
├── token.json                          # Gmail OAuth token (not tracked)
├── processed_threads.json              # State file (not tracked)
└── README.md                           # This file
```

## Security Notes

- Never commit sensitive files (`.env`, `credentials.json`, `token.json`)
- The `.gitignore` file is configured to exclude these files
- Keep your Notion token and database ID secure

## Troubleshooting

1. **Gmail API Issues**: Ensure credentials.json is in the correct location and has proper permissions
2. **Notion API Issues**: Verify your integration token and database ID
3. **Permission Errors**: Make sure your Notion integration has access to the database

## Contributing

Feel free to submit issues and enhancement requests!

## License

This project is open source and available under the MIT License.

