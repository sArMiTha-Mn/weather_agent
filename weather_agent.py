"""
AI-Powered Weather Agent with Smart Travel Guidance & Automated Email Notifications.

A console-based Python application that:
- Detects exact user location via coordinates or Open-Meteo Geocoding.
- Fetches real-time weather and forecast data from Open-Meteo.
- Generates personalized travel recommendations using the Groq LLM API.
- Builds high-contrast, table-based HTML emails (no emojis) and sends them via Gmail SMTP.
- Supports duplicate-safe scheduled daily email notifications.
"""

import getpass
import logging
import os
import re
import smtplib
import time
from dataclasses import dataclass, field
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional, Tuple

import requests
import schedule
from dotenv import load_dotenv
from groq import Groq

# ---------------------------------------------------------------------------
# Logging Configuration (never log sensitive credentials)
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("weather_agent.log", encoding="utf-8")],
)
logger = logging.getLogger("weather_agent")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
GMAIL_SMTP_SERVER = "smtp.gmail.com"
GMAIL_SMTP_PORT = 587
REQUEST_TIMEOUT = 15

WMO_WEATHER_CODES: Dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


# ---------------------------------------------------------------------------
# Application State
# ---------------------------------------------------------------------------
@dataclass
class AgentState:
    location_name: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    weather_data: Optional[Dict[str, Any]] = None
    ai_recommendations: Optional[str] = None
    sender_email: Optional[str] = None
    app_password: Optional[str] = None
    receiver_emails: List[str] = field(default_factory=list)
    groq_api_key: Optional[str] = None
    groq_model: str = "llama-3.3-70b-versatile"
    schedule_time: Optional[str] = None
    last_sent_date: Optional[str] = None


def load_initial_state() -> AgentState:
    """Load non-sensitive defaults and environment variables from .env."""
    load_dotenv()
    state = AgentState()
    state.groq_api_key = os.getenv("GROQ_API_KEY") or None
    state.groq_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    state.sender_email = os.getenv("GMAIL_SENDER_EMAIL") or None
    state.app_password = os.getenv("GMAIL_APP_PASSWORD") or None

    raw_receivers = os.getenv("GMAIL_RECEIVER_EMAILS", "")
    if raw_receivers:
        state.receiver_emails = [
            e.strip() for e in raw_receivers.split(",") if EMAIL_REGEX.match(e.strip())
        ]

    lat_str = os.getenv("DEFAULT_LATITUDE", "").strip()
    lon_str = os.getenv("DEFAULT_LONGITUDE", "").strip()
    loc_name = os.getenv("DEFAULT_LOCATION_NAME", "").strip()
    if lat_str and lon_str:
        try:
            lat, lon = float(lat_str), float(lon_str)
            if validate_coordinates(lat, lon):
                state.latitude = lat
                state.longitude = lon
                state.location_name = loc_name or f"Coordinates ({lat:.4f}, {lon:.4f})"
        except ValueError:
            logger.warning("Invalid DEFAULT_LATITUDE or DEFAULT_LONGITUDE in .env")

    return state


# ---------------------------------------------------------------------------
# Validation Helpers
# ---------------------------------------------------------------------------
def validate_coordinates(lat: float, lon: float) -> bool:
    """Return True if latitude is in [-90, 90] and longitude is in [-180, 180]."""
    return -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0


def validate_email(email: str) -> bool:
    """Return True if email matches a standard email format."""
    return bool(EMAIL_REGEX.match(email.strip()))


def ask_confirmation(prompt: str) -> bool:
    """Prompt user for explicit yes/no confirmation."""
    while True:
        choice = input(f"\n{prompt} (yes/no): ").strip().lower()
        if choice in ("yes", "y"):
            return True
        if choice in ("no", "n"):
            return False
        print("Please enter 'yes' or 'no'.")


# ---------------------------------------------------------------------------
# Location & Geocoding
# ---------------------------------------------------------------------------
def search_location_geocoding(query: str) -> List[Dict[str, Any]]:
    """Search for a location name using Open-Meteo Geocoding API."""
    params = {"name": query, "count": 5, "language": "en", "format": "json"}
    response = requests.get(
        OPEN_METEO_GEOCODING_URL, params=params, timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()
    data = response.json()
    return data.get("results", [])


def configure_location(state: AgentState) -> None:
    """Interactive location configuration via coordinates or geocoding."""
    print("\n--- Location Configuration ---")
    print("1. Search by location name (city, town, landmark)")
    print("2. Enter exact Latitude and Longitude")
    print("3. Cancel")
    choice = input("Select an option (1-3): ").strip()

    if choice == "1":
        query = input("Enter location name to search: ").strip()
        if not query:
            print("Error: Location name cannot be empty.")
            return
        try:
            results = search_location_geocoding(query)
        except requests.RequestException as exc:
            logger.error("Geocoding request failed: %s", exc)
            print(f"Network error while searching location: {exc}")
            return

        if not results:
            print(f"No locations found matching '{query}'. Please try another name.")
            return

        print("\nMatching locations:")
        for idx, item in enumerate(results, start=1):
            name = item.get("name", "Unknown")
            admin1 = item.get("admin1", "")
            country = item.get("country", "")
            lat = item.get("latitude")
            lon = item.get("longitude")
            region = ", ".join(p for p in [admin1, country] if p)
            print(f"  {idx}. {name} ({region}) - Lat: {lat}, Lon: {lon}")

        sel = input(f"Select a location (1-{len(results)}): ").strip()
        if not sel.isdigit() or not (1 <= int(sel) <= len(results)):
            print("Invalid selection. Location unchanged.")
            return

        chosen = results[int(sel) - 1]
        lat = float(chosen["latitude"])
        lon = float(chosen["longitude"])
        region = ", ".join(
            p for p in [chosen.get("admin1", ""), chosen.get("country", "")] if p
        )
        full_name = f"{chosen.get('name', 'Unknown')}, {region}" if region else chosen.get("name", "Unknown")

        state.latitude = lat
        state.longitude = lon
        state.location_name = full_name
        state.weather_data = None
        state.ai_recommendations = None
        print(f"\nLocation set to: {state.location_name} ({lat:.4f}, {lon:.4f})")

    elif choice == "2":
        try:
            lat = float(input("Enter Latitude (-90 to 90): ").strip())
            lon = float(input("Enter Longitude (-180 to 180): ").strip())
        except ValueError:
            print("Error: Latitude and Longitude must be valid numbers.")
            return

        if not validate_coordinates(lat, lon):
            print("Error: Coordinates out of range. Latitude must be [-90, 90] and Longitude [-180, 180].")
            return

        custom_name = input("Enter a label for this location (optional): ").strip()
        state.latitude = lat
        state.longitude = lon
        state.location_name = custom_name or f"Coordinates ({lat:.4f}, {lon:.4f})"
        state.weather_data = None
        state.ai_recommendations = None
        print(f"\nLocation set to: {state.location_name} ({lat:.4f}, {lon:.4f})")

    elif choice == "3":
        return
    else:
        print("Invalid option.")


# ---------------------------------------------------------------------------
# Weather Service (Open-Meteo)
# ---------------------------------------------------------------------------
def fetch_weather_data(lat: float, lon: float) -> Dict[str, Any]:
    """Fetch current weather and daily forecast from Open-Meteo."""
    if not validate_coordinates(lat, lon):
        raise ValueError("Invalid coordinates provided.")

    params = {
        "latitude": lat,
        "longitude": lon,
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "precipitation_probability,weather_code,wind_speed_10m"
        ),
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "sunrise,sunset,precipitation_probability_max"
        ),
        "timezone": "auto",
        "forecast_days": 3,
    }
    response = requests.get(
        OPEN_METEO_FORECAST_URL, params=params, timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()
    data = response.json()

    if "current" not in data or "daily" not in data:
        raise ValueError("Incomplete weather response received from Open-Meteo.")

    current = data["current"]
    daily = data["daily"]
    weather_code = current.get("weather_code")
    condition_text = WMO_WEATHER_CODES.get(weather_code, "Unknown")

    sunrise_list = daily.get("sunrise", [])
    sunset_list = daily.get("sunset", [])

    forecast_days = []
    dates = daily.get("time", [])
    for i, day_date in enumerate(dates):
        d_code = daily.get("weather_code", [None])[i] if i < len(daily.get("weather_code", [])) else None
        forecast_days.append(
            {
                "date": day_date,
                "condition": WMO_WEATHER_CODES.get(d_code, "Unknown"),
                "temp_max": daily.get("temperature_2m_max", [None])[i] if i < len(daily.get("temperature_2m_max", [])) else None,
                "temp_min": daily.get("temperature_2m_min", [None])[i] if i < len(daily.get("temperature_2m_min", [])) else None,
                "rain_prob_max": daily.get("precipitation_probability_max", [None])[i] if i < len(daily.get("precipitation_probability_max", [])) else None,
            }
        )

    return {
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "timezone": data.get("timezone", "Local"),
        "temperature_c": current.get("temperature_2m"),
        "feels_like_c": current.get("apparent_temperature"),
        "humidity_pct": current.get("relative_humidity_2m"),
        "rain_probability_pct": current.get("precipitation_probability"),
        "wind_speed_kmh": current.get("wind_speed_10m"),
        "condition": condition_text,
        "sunrise": sunrise_list[0].split("T")[-1] if sunrise_list else "N/A",
        "sunset": sunset_list[0].split("T")[-1] if sunset_list else "N/A",
        "forecast": forecast_days,
    }


def display_weather_info(state: AgentState) -> None:
    """Fetch (if needed) and display weather information in the console."""
    if state.latitude is None or state.longitude is None:
        print("\nLocation is not configured yet. Please configure your location first.")
        return

    print(f"\nFetching live weather for {state.location_name} ({state.latitude:.4f}, {state.longitude:.4f})...")
    try:
        state.weather_data = fetch_weather_data(state.latitude, state.longitude)
    except (requests.RequestException, ValueError) as exc:
        logger.error("Weather fetch failed: %s", exc)
        print(f"Error retrieving weather data: {exc}")
        return

    w = state.weather_data
    print("\n" + "=" * 60)
    print(f"WEATHER REPORT: {state.location_name}")
    print(f"Coordinates   : {state.latitude:.4f}, {state.longitude:.4f}")
    print(f"Report Time   : {w['fetched_at']} ({w['timezone']})")
    print("=" * 60)
    print(f"Condition     : {w['condition']}")
    print(f"Temperature   : {w['temperature_c']} °C")
    print(f"Feels Like    : {w['feels_like_c']} °C")
    print(f"Humidity      : {w['humidity_pct']}%")
    print(f"Rain Prob.    : {w['rain_probability_pct']}%")
    print(f"Wind Speed    : {w['wind_speed_kmh']} km/h")
    print(f"Sunrise       : {w['sunrise']}")
    print(f"Sunset        : {w['sunset']}")
    print("-" * 60)
    print("3-Day Forecast:")
    for day in w["forecast"]:
        print(
            f"  {day['date']}: {day['condition']} | "
            f"Min {day['temp_min']}°C / Max {day['temp_max']}°C | "
            f"Max Rain Prob: {day['rain_prob_max']}%"
        )
    print("=" * 60)


# ---------------------------------------------------------------------------
# Groq LLM Integration
# ---------------------------------------------------------------------------
def build_weather_prompt(location_name: str, w: Dict[str, Any]) -> str:
    """Create a structured prompt containing only verified weather data."""
    forecast_lines = "\n".join(
        f"- {d['date']}: {d['condition']}, Min {d['temp_min']}°C, Max {d['temp_max']}°C, Max Rain Prob {d['rain_prob_max']}%"
        for d in w.get("forecast", [])
    )
    return (
        f"You are an expert travel and weather advisor. Based ONLY on the verified "
        f"weather data below for {location_name}, provide concise, practical travel guidance.\n"
        f"Do NOT invent or assume any weather conditions not listed here.\n\n"
        f"Current Weather ({w['fetched_at']}):\n"
        f"- Condition: {w['condition']}\n"
        f"- Temperature: {w['temperature_c']} °C (Feels like: {w['feels_like_c']} °C)\n"
        f"- Humidity: {w['humidity_pct']}%\n"
        f"- Rain Probability: {w['rain_probability_pct']}%\n"
        f"- Wind Speed: {w['wind_speed_kmh']} km/h\n"
        f"- Sunrise: {w['sunrise']}, Sunset: {w['sunset']}\n\n"
        f"Forecast:\n{forecast_lines}\n\n"
        f"Address each of the following clearly with short bullet points (no emojis):\n"
        f"1. Should I go outside today?\n"
        f"2. Should I carry an umbrella or rain gear?\n"
        f"3. Is it better to travel by car or bike?\n"
        f"4. Is it suitable for outdoor activities, or should outdoor plans be postponed?\n"
        f"5. Key precautions to take (hydration, sun protection, wind, visibility, etc.)\n"
        f"6. Best time window to travel today."
    )


def generate_ai_recommendations(state: AgentState) -> Optional[str]:
    """Send validated weather data to Groq LLM and return recommendations."""
    if not state.groq_api_key:
        key = getpass.getpass("Enter your GROQ_API_KEY (input hidden): ").strip()
        if not key:
            print("Error: GROQ_API_KEY is required to generate AI recommendations.")
            return None
        state.groq_api_key = key

    if not state.weather_data:
        if state.latitude is None or state.longitude is None:
            print("Error: Location must be configured first.")
            return None
        display_weather_info(state)
        if not state.weather_data:
            return None

    prompt = build_weather_prompt(state.location_name or "Selected Location", state.weather_data)
    print("\nGenerating AI travel recommendations via Groq...")
    try:
        client = Groq(api_key=state.groq_api_key)
        completion = client.chat.completions.create(
            model=state.groq_model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a precise, practical weather travel advisor. Use only provided data. Never use emojis.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=600,
        )
        recommendations = completion.choices[0].message.content.strip()
        state.ai_recommendations = recommendations
        return recommendations
    except Exception as exc:
        logger.error("Groq API error: %s", exc)
        print(f"Error communicating with Groq API: {exc}")
        return None


def display_ai_recommendations(state: AgentState) -> None:
    """Generate and display AI travel recommendations."""
    recs = generate_ai_recommendations(state)
    if recs:
        print("\n" + "=" * 60)
        print("AI TRAVEL RECOMMENDATIONS")
        print("=" * 60)
        print(recs)
        print("=" * 60)


# ---------------------------------------------------------------------------
# Email Configuration, HTML Builder & Gmail SMTP
# ---------------------------------------------------------------------------
def configure_sender_email(state: AgentState) -> None:
    """Configure Gmail sender address and App Password."""
    print("\n--- Sender Email Configuration (Gmail SMTP) ---")
    current_sender = state.sender_email or "Not set"
    print(f"Current Sender Email: {current_sender}")
    email = input("Enter Gmail sender address (leave blank to keep current): ").strip()
    if email:
        if not validate_email(email):
            print("Error: Invalid email format.")
            return
        state.sender_email = email

    pw_status = "Configured" if state.app_password else "Not set"
    print(f"Gmail App Password: {pw_status}")
    pw = getpass.getpass("Enter Gmail App Password (leave blank to keep current, input hidden): ").strip()
    if pw:
        state.app_password = pw

    if state.sender_email and state.app_password:
        print("Sender email configuration updated.")
    else:
        print("Warning: Both sender email and App Password are required before sending.")


def configure_receiver_emails(state: AgentState) -> None:
    """Configure one or more receiver email addresses."""
    print("\n--- Receiver Email Configuration ---")
    if state.receiver_emails:
        print("Current Receivers:", ", ".join(state.receiver_emails))
    else:
        print("Current Receivers: None")

    raw = input("Enter receiver email(s) separated by commas: ").strip()
    if not raw:
        print("No changes made.")
        return

    candidates = [e.strip() for e in raw.split(",") if e.strip()]
    valid = [e for e in candidates if validate_email(e)]
    invalid = [e for e in candidates if not validate_email(e)]

    if invalid:
        print(f"Skipped invalid email(s): {', '.join(invalid)}")
    if valid:
        state.receiver_emails = valid
        print(f"Receivers updated: {', '.join(state.receiver_emails)}")
    else:
        print("Error: No valid receiver emails provided.")


def build_email_html(state: AgentState) -> str:
    """Build a professional, high-contrast, table-based HTML email (no emojis)."""
    w = state.weather_data or {}
    recs_html = (state.ai_recommendations or "No recommendations generated.").replace("\n", "<br>")
    forecast_rows = ""
    for day in w.get("forecast", []):
        forecast_rows += (
            f"<tr>"
            f"<td style='padding:8px 12px;border-bottom:1px solid #d1d5db;'>{day['date']}</td>"
            f"<td style='padding:8px 12px;border-bottom:1px solid #d1d5db;'>{day['condition']}</td>"
            f"<td style='padding:8px 12px;border-bottom:1px solid #d1d5db;'>{day['temp_min']} °C / {day['temp_max']} °C</td>"
            f"<td style='padding:8px 12px;border-bottom:1px solid #d1d5db;'>{day['rain_prob_max']}%</td>"
            f"</tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Weather &amp; Travel Advisory</title></head>
<body style="margin:0;padding:0;background-color:#f3f4f6;font-family:Arial,Helvetica,sans-serif;color:#111827;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#f3f4f6;padding:24px 0;">
    <tr>
      <td align="center">
        <table role="presentation" width="640" cellpadding="0" cellspacing="0" style="background-color:#ffffff;border:1px solid #d1d5db;">
          <tr>
            <td style="background-color:#1e3a8a;color:#ffffff;padding:20px 24px;">
              <h1 style="margin:0;font-size:20px;font-weight:bold;">Weather &amp; Travel Advisory Report</h1>
              <p style="margin:6px 0 0 0;font-size:13px;color:#dbeafe;">Generated: {w.get('fetched_at', 'N/A')} ({w.get('timezone', 'Local')})</p>
            </td>
          </tr>
          <tr>
            <td style="padding:20px 24px;">
              <h2 style="margin:0 0 10px 0;font-size:16px;color:#1e3a8a;border-bottom:2px solid #1e3a8a;padding-bottom:4px;">Location Information</h2>
              <p style="margin:0;font-size:14px;line-height:1.5;">
                <strong>Location:</strong> {state.location_name or 'N/A'}<br>
                <strong>Coordinates:</strong> {state.latitude:.4f}, {state.longitude:.4f}
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding:0 24px 20px 24px;">
              <h2 style="margin:0 0 10px 0;font-size:16px;color:#1e3a8a;border-bottom:2px solid #1e3a8a;padding-bottom:4px;">Current Weather Summary</h2>
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:14px;">
                <tr>
                  <td style="padding:8px 12px;background-color:#f9fafb;border:1px solid #d1d5db;width:40%;"><strong>Condition</strong></td>
                  <td style="padding:8px 12px;border:1px solid #d1d5db;">{w.get('condition', 'N/A')}</td>
                </tr>
                <tr>
                  <td style="padding:8px 12px;background-color:#f9fafb;border:1px solid #d1d5db;"><strong>Temperature</strong></td>
                  <td style="padding:8px 12px;border:1px solid #d1d5db;">{w.get('temperature_c', 'N/A')} °C (Feels like {w.get('feels_like_c', 'N/A')} °C)</td>
                </tr>
                <tr>
                  <td style="padding:8px 12px;background-color:#f9fafb;border:1px solid #d1d5db;"><strong>Humidity</strong></td>
                  <td style="padding:8px 12px;border:1px solid #d1d5db;">{w.get('humidity_pct', 'N/A')}%</td>
                </tr>
                <tr>
                  <td style="padding:8px 12px;background-color:#f9fafb;border:1px solid #d1d5db;"><strong>Rain Probability</strong></td>
                  <td style="padding:8px 12px;border:1px solid #d1d5db;">{w.get('rain_probability_pct', 'N/A')}%</td>
                </tr>
                <tr>
                  <td style="padding:8px 12px;background-color:#f9fafb;border:1px solid #d1d5db;"><strong>Wind Speed</strong></td>
                  <td style="padding:8px 12px;border:1px solid #d1d5db;">{w.get('wind_speed_kmh', 'N/A')} km/h</td>
                </tr>
                <tr>
                  <td style="padding:8px 12px;background-color:#f9fafb;border:1px solid #d1d5db;"><strong>Sunrise / Sunset</strong></td>
                  <td style="padding:8px 12px;border:1px solid #d1d5db;">{w.get('sunrise', 'N/A')} / {w.get('sunset', 'N/A')}</td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:0 24px 20px 24px;">
              <h2 style="margin:0 0 10px 0;font-size:16px;color:#1e3a8a;border-bottom:2px solid #1e3a8a;padding-bottom:4px;">3-Day Forecast</h2>
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
                <tr style="background-color:#e5e7eb;text-align:left;">
                  <th style="padding:8px 12px;border-bottom:1px solid #9ca3af;">Date</th>
                  <th style="padding:8px 12px;border-bottom:1px solid #9ca3af;">Condition</th>
                  <th style="padding:8px 12px;border-bottom:1px solid #9ca3af;">Min / Max</th>
                  <th style="padding:8px 12px;border-bottom:1px solid #9ca3af;">Rain Prob.</th>
                </tr>
                {forecast_rows}
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:0 24px 24px 24px;">
              <h2 style="margin:0 0 10px 0;font-size:16px;color:#1e3a8a;border-bottom:2px solid #1e3a8a;padding-bottom:4px;">AI Travel Recommendations</h2>
              <div style="font-size:14px;line-height:1.6;color:#111827;background-color:#f9fafb;padding:14px;border:1px solid #d1d5db;">
                {recs_html}
              </div>
            </td>
          </tr>
          <tr>
            <td style="background-color:#e5e7eb;color:#374151;padding:12px 24px;font-size:12px;text-align:center;">
              Automated Weather Agent Notification | Data Source: Open-Meteo | Advisory: Groq LLM
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def preview_email(state: AgentState) -> bool:
    """Display a console preview of the email. Returns True if ready to send."""
    if not state.weather_data or not state.ai_recommendations:
        print("\nWeather data and AI recommendations are required before previewing the email.")
        return False

    print("\n" + "=" * 60)
    print("EMAIL PREVIEW")
    print("=" * 60)
    print(f"From   : {state.sender_email or '[Not configured]'}")
    print(f"To     : {', '.join(state.receiver_emails) if state.receiver_emails else '[Not configured]'}")
    print(f"Subject: Weather & Travel Advisory - {state.location_name}")
    print("-" * 60)
    w = state.weather_data
    print(f"Location : {state.location_name} ({state.latitude:.4f}, {state.longitude:.4f})")
    print(f"Time     : {w['fetched_at']} ({w['timezone']})")
    print(f"Weather  : {w['condition']}, {w['temperature_c']}°C (Feels like {w['feels_like_c']}°C)")
    print(f"Details  : Humidity {w['humidity_pct']}%, Rain Prob {w['rain_probability_pct']}%, Wind {w['wind_speed_kmh']} km/h")
    print("-" * 60)
    print("AI Travel Recommendations:")
    print(state.ai_recommendations)
    print("=" * 60)
    return True


def send_email_smtp(state: AgentState) -> bool:
    """Send the HTML weather report email via Gmail SMTP."""
    if not state.sender_email or not state.app_password:
        print("Error: Sender email and Gmail App Password must be configured.")
        return False
    if not state.receiver_emails:
        print("Error: At least one receiver email must be configured.")
        return False
    if not state.weather_data or not state.ai_recommendations:
        print("Error: Weather data and AI recommendations must be generated first.")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"Weather & Travel Advisory - {state.location_name}"
    msg["From"] = state.sender_email
    msg["To"] = ", ".join(state.receiver_emails)

    html_body = build_email_html(state)
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        with smtplib.SMTP(GMAIL_SMTP_SERVER, GMAIL_SMTP_PORT, timeout=REQUEST_TIMEOUT) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(state.sender_email, state.app_password)
            server.sendmail(state.sender_email, state.receiver_emails, msg.as_string())
        logger.info("Email sent successfully to %d recipient(s).", len(state.receiver_emails))
        print(f"\nEmail sent successfully to: {', '.join(state.receiver_emails)}")
        return True
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP authentication failed.")
        print("SMTP Authentication Error: Check your Gmail address and App Password.")
        return False
    except Exception as exc:
        logger.error("Failed to send email: %s", exc)
        print(f"Error sending email: {exc}")
        return False


def send_email_workflow(state: AgentState) -> None:
    """Preview email and ask for explicit confirmation before sending."""
    if not preview_email(state):
        return
    if not state.sender_email or not state.app_password or not state.receiver_emails:
        print("\nPlease complete sender and receiver email configuration first.")
        return
    if ask_confirmation("Do you want to send this email now?"):
        send_email_smtp(state)
    else:
        print("Email sending cancelled.")


# ---------------------------------------------------------------------------
# Scheduling System
# ---------------------------------------------------------------------------
def run_scheduled_job(state: AgentState) -> None:
    """Fetch fresh weather, generate AI guidance, and send email once per day."""
    today_str = datetime.now().strftime("%Y-%m-%d")
    if state.last_sent_date == today_str:
        logger.info("Duplicate send prevented for %s.", today_str)
        return

    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Running scheduled weather notification...")
    try:
        state.weather_data = fetch_weather_data(state.latitude, state.longitude)
        recs = generate_ai_recommendations(state)
        if recs and send_email_smtp(state):
            state.last_sent_date = today_str
    except Exception as exc:
        logger.error("Scheduled job failed: %s", exc)
        print(f"Scheduled job error: {exc}")


def configure_and_start_scheduler(state: AgentState) -> None:
    """Configure daily notification time, confirm, and run scheduler loop."""
    if state.latitude is None or state.longitude is None:
        print("\nError: Location must be configured before scheduling.")
        return
    if not state.sender_email or not state.app_password or not state.receiver_emails:
        print("\nError: Sender and receiver email settings must be configured before scheduling.")
        return
    if not state.groq_api_key:
        print("\nError: GROQ_API_KEY must be configured before scheduling.")
        return

    time_str = input("\nEnter daily notification time in 24-hour HH:MM format (e.g., 07:30): ").strip()
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", time_str):
        print("Error: Invalid time format. Please use HH:MM (00:00 to 23:59).")
        return

    state.schedule_time = time_str
    print(f"\nSchedule Summary:")
    print(f"  Location   : {state.location_name} ({state.latitude:.4f}, {state.longitude:.4f})")
    print(f"  Daily Time : {state.schedule_time}")
    print(f"  Recipients : {', '.join(state.receiver_emails)}")

    if not ask_confirmation("Activate scheduled daily notifications?"):
        print("Scheduling cancelled.")
        return

    schedule.clear()
    schedule.every().day.at(state.schedule_time).do(run_scheduled_job, state=state)
    print(f"\nScheduler active. Daily notifications set for {state.schedule_time}.")
    print("Press Ctrl+C to stop the scheduler and return to the menu.")

    try:
        while True:
            schedule.run_pending()
            time.sleep(15)
    except KeyboardInterrupt:
        schedule.clear()
        print("\nScheduler stopped. Returning to main menu.")


# ---------------------------------------------------------------------------
# Console UI
# ---------------------------------------------------------------------------
def print_welcome() -> None:
    """Display welcome screen and project description."""
    print("\n" + "=" * 60)
    print("   AI-POWERED WEATHER AGENT & SMART TRAVEL ADVISOR")
    print("=" * 60)
    print(
        "This application fetches real-time weather data from Open-Meteo\n"
        "for your exact coordinates, generates personalized travel guidance\n"
        "using the Groq LLM API, and sends professional HTML email reports\n"
        "via Gmail SMTP (on-demand or on a daily schedule)."
    )
    print("=" * 60)


def print_menu(state: AgentState) -> None:
    """Display main console menu with current status."""
    loc_status = (
        f"{state.location_name} ({state.latitude:.4f}, {state.longitude:.4f})"
        if state.latitude is not None
        else "Not set"
    )
    print(f"\n[Current Location: {loc_status}]")
    print("1. View Project Description")
    print("2. Configure Location (Search or Coordinates)")
    print("3. Fetch & Display Weather Information")
    print("4. Generate & Display AI Travel Recommendations")
    print("5. Configure Sender Email (Gmail & App Password)")
    print("6. Configure Receiver Email(s)")
    print("7. Preview Email")
    print("8. Send Email Now")
    print("9. Schedule Daily Email Notifications")
    print("10. Exit")


def main() -> None:
    """Main interactive console loop."""
    state = load_initial_state()
    print_welcome()

    while True:
        print_menu(state)
        choice = input("\nSelect an option (1-10): ").strip()

        if choice == "1":
            print_welcome()
        elif choice == "2":
            configure_location(state)
        elif choice == "3":
            display_weather_info(state)
        elif choice == "4":
            display_ai_recommendations(state)
        elif choice == "5":
            configure_sender_email(state)
        elif choice == "6":
            configure_receiver_emails(state)
        elif choice == "7":
            preview_email(state)
        elif choice == "8":
            send_email_workflow(state)
        elif choice == "9":
            configure_and_start_scheduler(state)
        elif choice == "10":
            print("Exiting Weather Agent. Goodbye.")
            break
        else:
            print("Invalid option. Please enter a number between 1 and 10.")


if __name__ == "__main__":
    main()
