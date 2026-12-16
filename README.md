WEATHER AGENT
AI-Powered Weather Agent with Smart Travel Guidance

A console-based Python application that retrieves real-time weather data for exact geographical coordinates, generates data-grounded travel recommendations using the Groq LLM API, and delivers high-contrast HTML email reports via Gmail SMTP on demand or on a daily schedule.

Features

- Exact Location Detection: Supports location-name search via the Open-Meteo Geocoding API as well as direct Latitude and Longitude input with coordinate validation.
- Real-Time Weather & Forecast: Retrieves current conditions, temperature, feels-like temperature, humidity, precipitation probability, wind speed, sunrise/sunset times, and a 3-day forecast from Open-Meteo.
- AI Travel Guidance: Sends validated weather data to the Groq API to generate practical recommendations covering outdoor suitability, rain gear, transport mode, precautions, and optimal travel windows.
- Professional Email Notifications: Builds a clean, high-contrast, table-based HTML email (no emojis) and sends it via Gmail SMTP (STARTTLS) to one or more recipients.
- Duplicate-Safe Daily Scheduling: Supports automated daily weather fetching and email delivery at a configured HH:MM time with built-in duplicate-send prevention.
- Interactive Confirmation Workflow: Displays email previews and requires explicit user confirmation before sending emails or activating the scheduler.

Tech Stack

- Language: Python 3.9+
- Weather & Geocoding: Open-Meteo APIs (requests)
- LLM Inference: Groq API (groq)
- Scheduling: schedule
- Configuration: python-dotenv
- Email Delivery: smtplib and email.mime (Gmail SMTP)

Installation

1. Clone the repository:
   git clone https://github.com/sArMiTha-Mn/weather_agent.git
   cd weather_agent

2. Create and activate a virtual environment (recommended):
   python -m venv venv
   .\venv\Scripts\Activate.ps1

3. Install dependencies:
   pip install -r requirements.txt

Configuration

Create a .env file in the project root with your credentials and optional default location:

# AI-Powered Weather Agent with Smart Travel Guidance

A console-based Python application that retrieves real-time weather data for exact geographical coordinates, generates data-grounded travel recommendations using the Groq LLM API, and delivers high-contrast HTML email reports via Gmail SMTP on demand or on a daily schedule.

## Features

- **Exact Location Detection**: Supports location-name search via the Open-Meteo Geocoding API as well as direct Latitude and Longitude input with coordinate validation.
- **Real-Time Weather & Forecast**: Retrieves current conditions, temperature, feels-like temperature, humidity, precipitation probability, wind speed, sunrise/sunset times, and a 3-day forecast from Open-Meteo.
- **AI Travel Guidance**: Sends validated weather data to the Groq API to generate practical recommendations covering outdoor suitability, rain gear, transport mode, precautions, and optimal travel windows.
- **Professional Email Notifications**: Builds a clean, high-contrast, table-based HTML email (no emojis) and sends it via Gmail SMTP (`STARTTLS`) to one or more recipients.
- **Duplicate-Safe Daily Scheduling**: Supports automated daily weather fetching and email delivery at a configured `HH:MM` time with built-in duplicate-send prevention.
- **Interactive Confirmation Workflow**: Displays email previews and requires explicit user confirmation before sending emails or activating the scheduler.

## Tech Stack

- **Language**: Python 3.9+
- **Weather & Geocoding**: Open-Meteo APIs (`requests`)
- **LLM Inference**: Groq API (`groq`)
- **Scheduling**: `schedule`
- **Configuration**: `python-dotenv`
- **Email Delivery**: `smtplib` and `email.mime` (Gmail SMTP)

## Installation

1. Clone the repository:
   ```powershell
   git clone https://github.com/sArMiTha-Mn/weather_agent.git
   cd weather_agent
   ```

2. Create and activate a virtual environment (recommended):
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

## Configuration

Create a `.env` file in the project root with your credentials and optional default location:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b

GMAIL_SENDER_EMAIL=your_email@gmail.com
GMAIL_APP_PASSWORD=your_16_char_gmail_app_password
GMAIL_RECEIVER_EMAILS=recipient1@example.com,recipient2@example.com

DEFAULT_LOCATION_NAME=
DEFAULT_LATITUDE=
DEFAULT_LONGITUDE=
<<<<<<< HEAD

Note: Use a Google App Password (requires 2-Step Verification) rather than your regular Gmail password. Never commit .env to version control.

Usage

Run the application:
python weather_agent.py
=======
```

Note: Use a Google App Password (requires 2-Step Verification) rather than your regular Gmail password. Never commit `.env` to version control.

## Usage

Run the application:
```powershell
python weather_agent.py
```
>>>>>>> 98ea34a (Update README)

Follow the interactive console menu:
1. View Project Description
2. Configure Location (Search or Coordinates)
3. Fetch & Display Weather Information
4. Generate & Display AI Travel Recommendations
5. Configure Sender Email (Gmail & App Password)
6. Configure Receiver Email(s)
7. Preview Email
8. Send Email Now
9. Schedule Daily Email Notifications
10. Exit
