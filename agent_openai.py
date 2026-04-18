# ===============================
# 📦 IMPORTS
# ===============================
import os, re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from dateutil import parser
from openai import OpenAI

from google.oauth2 import service_account
from googleapiclient.discovery import build

# ===============================
# 🔧 ENV
# ===============================
load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

LOCAL_TZ = ZoneInfo("America/New_York")
SERVICE_ACCOUNT_FILE = "credentials/service-account.json"

# ===============================
# 📅 DATE HANDLING (FIXED)
# ===============================
def normalize_datetime(text):
    text = text.lower()
    now = datetime.now()

    if "today" in text:
        text = text.replace("today", now.strftime("%B %d %Y"))

    if "tomorrow" in text:
        text = text.replace("tomorrow", (now + timedelta(days=1)).strftime("%B %d %Y"))

    weekdays = {
        "monday":0,"tuesday":1,"wednesday":2,
        "thursday":3,"friday":4,"saturday":5,"sunday":6
    }

    for day, idx in weekdays.items():
        if f"next {day}" in text:
            days = (idx - now.weekday() + 7) % 7 or 7
            text = text.replace(f"next {day}", (now + timedelta(days=days)).strftime("%B %d %Y"))
        elif day in text:
            days = (idx - now.weekday()) % 7 or 7
            text = text.replace(day, (now + timedelta(days=days)).strftime("%B %d %Y"))

    return text


def parse_datetime(text):
    clean = normalize_datetime(text)

    # 🔥 remove timezone words
    clean = re.sub(r"\b(est|edt|pst|cst)\b", "", clean, flags=re.IGNORECASE)

    # 🔥 add year if missing
    if not re.search(r"\b\d{4}\b", clean):
        clean += f" {datetime.now().year}"

    dt = parser.parse(clean, fuzzy=True)
    return dt.replace(tzinfo=LOCAL_TZ)

# ===============================
# 📍 ADDRESS / PHONE
# ===============================
def extract_address(text):
    if any(word in text.lower() for word in [
        "ct","st","rd","dr","lane","ln","ave","road","drive"
    ]) and any(c.isdigit() for c in text):
        return text.strip()
    return None

def extract_phone(text):
    match = re.search(r"\b\d{10}\b", text)
    return match.group() if match else None

# ===============================
# 📅 CALENDAR
# ===============================
def get_calendar():
    creds = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE,
        scopes=["https://www.googleapis.com/auth/calendar"]
    )
    return build("calendar", "v3", credentials=creds)


def check_availability(dt):
    service = get_calendar()

    events = service.events().list(
        calendarId="desitcs@gmail.com",
        timeMin=dt.isoformat(),
        timeMax=(dt + timedelta(hours=1)).isoformat(),
        singleEvents=True
    ).execute()

    return len(events.get("items", [])) == 0


def suggest_next_available(dt):
    for i in range(1, 6):
        new_dt = dt + timedelta(hours=i)
        if check_availability(new_dt):
            return new_dt
    return None


def create_event(data):
    dt = parse_datetime(data["datetime"])
    service = get_calendar()

    event = {
        "summary": f"{data['name']} - Flooring Consultation",
        "start": {"dateTime": dt.isoformat(), "timeZone": "America/New_York"},
        "end": {"dateTime": dt.isoformat(), "timeZone": "America/New_York"},
        "description": f"{data['address']} | {data['phone']} | {data['flooring_type']}"
    }

    return service.events().insert(
        calendarId="desitcs@gmail.com",
        body=event
    ).execute()

# ===============================
# 🤖 AGENT
# ===============================
class FlooringAgent:

    def __init__(self):
        self.data = {}
        self.started = False

    def handle(self, user_input):

        text = user_input.strip()

        # 🔹 START
        if not self.started:
            if any(w in text.lower() for w in ["help","suggest","recommend"]):
                return "I’d be happy to help! What type of flooring are you considering?\n\n🏡 I can also schedule an in-home flooring consultation."

            self.started = True
            return """Great! I’d love to help schedule your flooring consultation.

I’ll need:
• Name
• Address
• Phone number
• Flooring type
• Preferred date & time

Let’s start with your name 🙂"""

        # 🔹 NAME
        if "name" not in self.data:
            self.data["name"] = text
            return f"Got it {text}! What is the project address?"

        # 🔹 ADDRESS
        addr = extract_address(text)
        if "address" not in self.data and addr:
            self.data["address"] = addr
            return "What is the best contact number?"

        if "address" not in self.data:
            return f"Got it {self.data['name']}! What is the project address?"

        # 🔹 PHONE
        phone = extract_phone(text)
        if "phone" not in self.data and phone:
            self.data["phone"] = phone
            return "What flooring type are you interested in?"

        if "phone" not in self.data:
            return "What is the best contact number?"

        # 🔹 FLOORING
        if "flooring_type" not in self.data:
            self.data["flooring_type"] = text
            return "What day and time works best?"

        # 🔹 DATETIME
        if "datetime" not in self.data:
            try:
                parse_datetime(text)
                self.data["datetime"] = text
            except:
                return "Please provide a valid date and time (e.g., April 16 at 3PM)."

        try:
            dt_obj = parse_datetime(self.data["datetime"])
        except:
            del self.data["datetime"]
            return "I couldn't understand that date/time. Please try again."

        # 🔹 AVAILABILITY
        if not check_availability(dt_obj):
            suggestion = suggest_next_available(dt_obj)
            if suggestion:
                pretty = suggestion.strftime("%A, %B %d at %I:%M %p")
                return f"That time is not available.\n\nNext available:\n📅 {pretty}\n\nWould you like this instead?"
            return "That time is not available. Please choose another."

        # 🔹 CONFIRM
        if "confirm" not in self.data:
            self.data["confirm"] = False
            pretty = dt_obj.strftime("%A, %B %d at %I:%M %p")

            return f"""Perfect! Here are your appointment details:

📅 {pretty}
📍 {self.data['address']}

Confirm this appointment? (yes/no)"""

        user = text.lower()

        if not self.data["confirm"]:
            if user in ["yes","y","ok","yeah"]:
                self.data["confirm"] = True
            elif user in ["no","n"]:
                del self.data["datetime"]
                return "No problem — what time works better?"
            else:
                return "Please confirm with yes or no."

        # 🔹 BOOK
        event = create_event(self.data)

        pretty = dt_obj.strftime("%A, %B %d at %I:%M %p")

        response = f"""✅ You're all set, {self.data['name']}!

📅 {pretty}
📍 {self.data['address']}

🔗 {event.get('htmlLink')}"""

        self.__init__()
        return response


# ===============================
# ▶️ MAIN
# ===============================
if __name__ == "__main__":
    agent = FlooringAgent()

    print("""Aphia: Hi! I'm Aphia, your flooring specialist from AfterFiveFloors.

I can help you explore flooring options and also schedule an in-home consultation at your convenience.

How can I assist you today?""")

    while True:
        user_input = input("You: ")
        print("Aphia:", agent.handle(user_input))