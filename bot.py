import discord
from discord.ext import tasks, commands
from discord import app_commands
from datetime import datetime, timedelta
import json, os

# --- Config ---
TOKEN = os.environ.get("DISCORD_TOKEN")
SOURCE_CHANNEL_ID = 123456789012345678  # Channel where boss deaths are announced
NOTIFY_CHANNEL_ID = 987654321098765432  # Channel to notify
SPAWN_FILE = "spawn_data.json"

intents = discord.Intents.default()
intents.messages = True
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

# Load persistent data
if os.path.exists(SPAWN_FILE):
    with open(SPAWN_FILE, "r") as f:
        spawn_data = json.load(f)
else:
    spawn_data = {"bosses": {}}

def save_data():
    with open(SPAWN_FILE, "w") as f:
        json.dump(spawn_data, f, indent=4)

# --- Slash Commands ---
@bot.tree.command(name="addboss", description="Add a new boss")
@app_commands.describe(name="Boss name", cooldown="Cooldown in seconds", role="Role ID to notify")
async def addboss(interaction: discord.Interaction, name: str, cooldown: int, role: str = None):
    spawn_data["bosses"][name.lower()] = {
        "cooldown": cooldown,
        "last_spawn": None,
        "weekly": None,
        "notify_role": int(role) if role else None
    }
    save_data()
    await interaction.response.send_message(f"✅ Boss **{name.title()}** added with cooldown {cooldown}s.")

@bot.tree.command(name="editboss", description="Edit boss cooldown or role")
@app_commands.describe(name="Boss name", cooldown="Cooldown in seconds", role="Role ID to notify")
async def editboss(interaction: discord.Interaction, name: str, cooldown: int = None, role: str = None):
    boss = spawn_data["bosses"].get(name.lower())
    if boss:
        if cooldown:
            boss["cooldown"] = cooldown
        if role:
            boss["notify_role"] = int(role)
        save_data()
        await interaction.response.send_message(f"✅ Boss **{name.title()}** updated.")
    else:
        await interaction.response.send_message(f"❌ Boss **{name.title()}** not found!")

@bot.tree.command(name="boss", description="Check boss spawn time")
@app_commands.describe(name="Boss name")
async def boss(interaction: discord.Interaction, name: str):
    boss = spawn_data["bosses"].get(name.lower())
    if boss and boss["last_spawn"]:
        last = datetime.fromisoformat(boss["last_spawn"])
        next_spawn = last + timedelta(seconds=boss["cooldown"])
        await interaction.response.send_message(
            f"Next spawn for **{name.title()}**: <t:{int(next_spawn.timestamp())}:R>"
        )
    else:
        await interaction.response.send_message(f"No spawn info for **{name.title()}**.")

@bot.tree.command(name="bossdied", description="Mark a boss as defeated and start respawn timer")
@app_commands.describe(name="Boss name")
async def bossdied(interaction: discord.Interaction, name: str):
    boss = spawn_data["bosses"].get(name.lower())
    if boss:
        now = datetime.utcnow()
        boss["last_spawn"] = now.isoformat()
        save_data()
        next_spawn = now + timedelta(seconds=boss["cooldown"])
        await interaction.response.send_message(
            f"✅ Boss **{name.title()}** defeated. Next spawn: <t:{int(next_spawn.timestamp())}:R>"
        )
    else:
        await interaction.response.send_message(f"❌ Boss **{name.title()}** not found!")

# --- Listen to Source Channel ---
@bot.event
async def on_message(message):
    if message.channel.id != SOURCE_CHANNEL_ID:
        return
    for name, boss in spawn_data["bosses"].items():
        if name.lower() in message.content.lower():
            boss["last_spawn"] = datetime.utcnow().isoformat()
            save_data()
            print(f"Updated spawn for {name}")

# --- Notify Task ---
@tasks.loop(minutes=1)
async def notify_upcoming():
    now = datetime.utcnow()
    notify_channel = bot.get_channel(NOTIFY_CHANNEL_ID)

    for name, boss in spawn_data["bosses"].items():
        if not boss.get("last_spawn"):
            continue

        last = datetime.fromisoformat(boss["last_spawn"])
        next_spawn = last + timedelta(seconds=boss["cooldown"])

        # Notify 1 hour 20 minutes before spawn
        notify_time = next_spawn - timedelta(hours=1, minutes=20)
        seconds_until_notify = (notify_time - now).total_seconds()

        # Only notify once
        if 0 <= seconds_until_notify <= 60:
            role_mention = f"<@&{boss.get('notify_role')}>" if boss.get("notify_role") else ""
            await notify_channel.send(
                f"⚠️ Boss **{name.title()}** spawning in 1 hour and 20 minutes! {role_mention}"
            )
            # Prevent duplicate notification by moving last_spawn slightly forward
            boss["last_spawn"] = (last + timedelta(seconds=boss["cooldown"] + 1)).isoformat()
            save_data()

# --- Ready Event ---
@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    try:
        await bot.tree.sync()
        notify_upcoming.start()
    except Exception as e:
        print(e)

bot.run(TOKEN)
