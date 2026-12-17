# WeatherAgent – Automated Weather & News Briefing

An automated Python-based Weather and News Agent that fetches real-time weather conditions, air quality information, and the latest international and Indian news. It generates a structured daily briefing and delivers it directly through Gmail.

The project is designed for scheduled execution using GitHub Actions, eliminating the need for manual execution.

## Features

### 1. Real-Time Weather Information
- Current temperature
- Feels-like temperature
- Humidity
- Weather conditions
- Wind speed and direction
- Rainfall and cloud coverage
- Atmospheric pressure
- Sunrise and sunset timings

### 2. Weather Forecast
- Daily maximum and minimum temperature
- Next 12-hour weather forecast
- Rain probability
- Precipitation information
- Wind speed forecast
- Visibility information
- UV index

### 3. Air Quality Monitoring
- US Air Quality Index (AQI)
- PM2.5 concentration
- PM10 concentration
- Air quality classification

### 4. International News
Fetches the top 2 latest international news articles from RSS feeds.

Supported sources:
- BBC News
- The Hindu
- The Times of India
- The Indian Express

### 5. Indian News
Fetches the top 2 latest Indian news articles from RSS feeds.

Supported sources:
- The Hindu
- The Times of India
- BBC News
- The Indian Express

Each news article includes:
- Headline
- Short summary
- Publisher name
- Publication date
- Original article link

### 6. Automated Email Briefing
- Generates HTML and plain-text email reports.
- Organizes weather and news information into structured sections.
- Sends daily reports using Gmail SMTP.
- Supports STARTTLS and SSL connections.
- Saves an `.eml` preview if email delivery fails because of network restrictions.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.11+ | Core programming language |
| Open-Meteo API | Weather information |
| Open-Meteo Air Quality API | Air quality monitoring |
| RSS Feeds | International and Indian news |
| Gmail SMTP | Email delivery |
| GitHub Actions | Scheduled automation |
| XML ElementTree | RSS parsing |
| urllib | HTTP requests |
| HTML Parser | News content extraction |

## APIs and Data Sources

### Weather API
Open-Meteo Weather API

https://open-meteo.com/

### Air Quality API
Open-Meteo Air Quality API

https://air-quality-api.open-meteo.com/

### News Sources
News is collected directly from publisher RSS feeds.

No separate paid News API subscription is required.

### Email Service
Gmail SMTP

SMTP Server: `smtp.gmail.com`

Supported ports:
- 587 – STARTTLS
- 465 – SSL

## Project Structure

```text
WeatherAgent/
│
├── app.py
├── requirements.txt
├── .env
├── .env.example
├── weather_news_briefing_preview.eml
│
└── .github/
    └── workflows/
        └── weather-news.yml
```

Note: Some optional files may need to be created depending on your project configuration.

## Installation

### Step 1: Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/WeatherAgent.git
```

### Step 2: Navigate to Project

```bash
cd WeatherAgent
```

### Step 3: Create Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```bash
venv\Scripts\activate
```

### Step 4: Install Dependencies

The current implementation primarily uses Python standard-library modules.

```bash
pip install -r requirements.txt
```

### Step 5: Configure Environment Variables

Create a `.env` file in the project root.

```env
SENDER_EMAIL=your_email@gmail.com
GMAIL_APP_PASSWORD=your_16_character_app_password
RECEIVER_EMAIL=receiver@gmail.com
```

Replace the values with your actual Gmail credentials.

**Important:** Never upload your `.env` file or Gmail App Password to GitHub.

## Gmail App Password Setup

1. Enable 2-Step Verification in your Google Account.
2. Open Google Account Security settings.
3. Generate an App Password.
4. Copy the generated 16-character password.
5. Add it to your `.env` file.

## Running the Project

Execute the application:

```bash
python app.py
```

The application automatically:

1. Loads environment variables.
2. Fetches current weather information.
3. Fetches air quality information.
4. Collects the top 2 international news articles.
5. Collects the top 2 Indian news articles.
6. Generates an HTML and plain-text briefing.
7. Sends the report through Gmail.

## GitHub Actions Automation

The project can be automated using GitHub Actions.

Workflow file:

```text
.github/workflows/weather-news.yml
```

Example daily schedule:

```yaml
name: Weather and News Automation

on:
  schedule:
    - cron: '30 1 * * *'
  workflow_dispatch:

permissions:
  contents: read

jobs:
  weather-news:
    runs-on: ubuntu-latest

    steps:
      - name: Checkout Repository
        uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install Dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt

      - name: Run WeatherAgent
        env:
          SENDER_EMAIL: ${{ secrets.SENDER_EMAIL }}
          GMAIL_APP_PASSWORD: ${{ secrets.GMAIL_APP_PASSWORD }}
          RECEIVER_EMAIL: ${{ secrets.RECEIVER_EMAIL }}
        run: python app.py
```

### Automation Schedule

The cron expression:

```text
30 1 * * *
```

Executes daily at 7:00 AM Indian Standard Time (IST).

GitHub Actions uses UTC time.

### Required GitHub Secrets

Navigate to:

Repository → Settings → Secrets and variables → Actions

Add these secrets:

| Secret | Description |
|---|---|
| SENDER_EMAIL | Sender Gmail address |
| GMAIL_APP_PASSWORD | Gmail App Password |
| RECEIVER_EMAIL | Recipient email address |

You can also manually trigger the workflow using `workflow_dispatch`.

## Error Handling

The application includes:
- HTTP request exception handling
- RSS feed failure handling
- Duplicate news filtering
- Missing environment variable validation
- Gmail authentication error handling
- SMTP connection fallback
- Local email preview generation

## Security

- API credentials are stored in environment variables.
- Gmail App Password is not hardcoded.
- GitHub Actions uses encrypted repository secrets.
- Sensitive credentials should never be committed to GitHub.

## Future Enhancements

- Multi-city weather monitoring
- Weather alerts and notifications
- More international news sources
- Interactive weather dashboard
- Historical weather analysis
- Telegram notification integration
- Advanced news categorization

## License

This project is developed for educational and personal automation purposes.

---

**WeatherAgent – Your Daily Weather and News Briefing, Automatically Delivered.**
