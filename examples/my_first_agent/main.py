import os
from dotenv import load_dotenv
from antilogix.core import AntilogixApp

# 1. FORCE LOAD the .env file immediately
# This ensures keys are available before any Framework code runs.
load_dotenv()

# --- DEBUG CHECK (Optional: You can remove these 3 lines later) ---
mem0_key = os.getenv("MEM0_API_KEY")
print(f"🔍 DEBUG: Loaded MEM0 Key? {'✅ YES' if mem0_key else '❌ NO'}")
# ------------------------------------------------------------------

# 2. Initialize the framework
# Now AntilogixApp will definitely see the keys.
app = AntilogixApp(config_file="antilogix.yaml")

if __name__ == "__main__":
    app.boot()