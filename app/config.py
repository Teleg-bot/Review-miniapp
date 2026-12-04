import os
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./app.db")
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
ALLOWED_ORIGINS = [o for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o]
REVIEW_WINDOW_HOURS = int(os.getenv("REVIEW_WINDOW_HOURS", "72"))
AUTO_APPROVE = os.getenv("AUTO_APPROVE", "false").lower() == "true"
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
# معیارهای امتیازدهی برای هر نوع خدمت؛ برای تاکسی و ... فقط یک کلید جدید اضافه کنید
CRITERIA = {
    "bus": ["driver_behavior", "traffic_rules", "cleanliness", "seats",
            "climate", "punctuality", "safety", "value"],
}
PUBLIC_URL = os.getenv("PUBLIC_URL", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")
