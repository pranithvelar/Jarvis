"""
Automation Brain for VELAR Voice Assistant.
LLM-powered intent classification with rule-based fallback.
"""

import sys
import os
import re
import threading
from time import sleep
import time

# ============================================================================
# FIX: Reconfigure stdout/stderr to UTF-8 with error replacement.
# Prevents cp1252 UnicodeEncodeError when printing GitHub results, emojis, etc.
# Uses reconfigure() to modify in-place (avoids closing the underlying buffer).
# ============================================================================
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    try:
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# Add parent directory for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import pyautogui as gui
except ImportError:
    gui = None

# Existing automation imports
from Tools.Simple_Automations.App_open import open_App
from Tools.Simple_Automations.Web_open import open_web
from Tools.Simple_Automations.Play_Music_spotify import play_music_on_spotify
from Tools.Simple_Automations.Play_Music_YT import play_music_on_youtube
from Tools.Simple_Automations.battery import check_percentage
from TextToSpeech.Fast_DF_TTS import speak
from DATA.web_data import websites
from DATA.app_data import multi_word_apps
from Tools.Simple_Automations.tab_automation import handle_browser_commands
from Tools.Simple_Automations.active_window import is_browser_active, get_active_window_info
from Tools.Simple_Automations.youtube_automations import handle_video_commands
from Agents.WhatsApp_Agent.whatsapp_skill import is_whatsapp_command, handle_whatsapp_command
from Tools.weather import get_weather_by_address
from Tools.MCP.mcp_manager import search_github_sync
from Tools.MCP.mcp_client import search_web_sync, search_obsidian_sync

# JARVIS UI integration
from shared_state import ui_velar_message, ui_tool_message, set_velar_state


def _safe_print(msg: str):
    """Print safely — replaces unencodable characters instead of crashing."""
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode('ascii', errors='replace').decode('ascii'))


# LLM Intent Engine imports - lazy loaded
LLM_AVAILABLE = False
LLM_INITIALIZED = False
USE_LLM_MODE = True  # Set to False to use rule-based only

_intent_engine = None
_process_command = None


def _load_llm_modules():
    """Lazy load LLM modules to avoid import-time issues."""
    global LLM_AVAILABLE, _intent_engine, _process_command
    
    if LLM_AVAILABLE:
        return True
    
    try:
        from Brain.intent_router import process_command as pc
        from Brain.intent_engine import get_engine
        
        _process_command = pc
        _intent_engine = get_engine
        LLM_AVAILABLE = True
        print("[Brain] [OK] LLM modules loaded")
        return True
    except ImportError as e:
        print(f"[Brain] [X] LLM modules import failed: {e}")
        LLM_AVAILABLE = False
        return False


def init_llm():
    """Initialize and check LLM availability."""
    global LLM_INITIALIZED
    
    if not USE_LLM_MODE:
        print("[Brain] LLM mode disabled")
        return False
    
    # Load modules first
    if not _load_llm_modules():
        return False
    
    try:
        engine = _intent_engine()
        
        # Reset connection state to force a fresh check
        engine._connection_tested = False
        engine._connection_ok = False
        
        if engine.is_available():
            print("[Brain] [OK] LLM Engine ready (Ollama qwen3:4b)")
            LLM_INITIALIZED = True
            return True
        else:
            print("[Brain] [X] Ollama not responding")
            return False
    except Exception as e:
        print(f"[Brain] [X] LLM init error: {e}")
        return False


# ============================================================================
# LLM-POWERED INTENT PROCESSING
# ============================================================================

def process_with_llm(text: str) -> bool:
    """
    Process command using LLM intent classification.
    
    Args:
        text: User command text
        
    Returns:
        True if command was handled SUCCESSFULLY, False to fall back to rule-based
    """
    global LLM_INITIALIZED
    
    # Ensure LLM is initialized
    if not LLM_INITIALIZED:
        if not init_llm():
            return False
    
    if _process_command is None:
        return False
    
    try:
        result = _process_command(text)
        
        status = result.get("status")
        intent = result.get("intent")
        
        print(f"[Brain] LLM Result: {status} - {intent}")
        
        # ONLY return True if LLM actually succeeded in executing a tool
        if status == "success":
            return True
        
        # IMPORTANT: If LLM is confused or returned clarification, 
        # DO NOT accept it - let rule-based handle the command instead!
        elif status == "clarification_needed":
            print(f"[Brain] LLM returned clarification - falling back to rule-based")
            return False  # Changed from True - let rule-based try!
        
        elif status == "error":
            print(f"[Brain] LLM Error: {result.get('error')}")
            return False  # Let rule-based try
        
        # Any other status = fallback
        return False
        
    except Exception as e:
        print(f"[Brain] LLM processing error: {e}")
        return False



# ============================================================================
# RULE-BASED FALLBACK (Original Implementation)
# ============================================================================

def is_youtube_active():
    """Check if the user is currently viewing YouTube in a browser"""
    info = get_active_window_info()
    return info["is_browser"] and info["url_hint"] == "youtube"


def search_on_page(search_text, site=None):
    """Search on the current page."""
    print("Waiting for browser/site to load...")
    start_time = time.time()
    browser_ready = False
    
    while time.time() - start_time < 8:
        info = get_active_window_info()
        
        if site == "youtube":
            if info["is_browser"] and "youtube" in info.get("url_hint", ""):
                browser_ready = True
                sleep(0.5)
                break
        elif info["is_browser"]:
            if info.get("title"):
                browser_ready = True
                sleep(0.5)
                break
        
        sleep(0.2)
        
    if not browser_ready:
        print("Browser detection timed out, proceeding...")
    
    if site == "youtube":
        gui.press("/")
        sleep(0.2)
        gui.write(search_text, interval=0.03)
        sleep(0.1)
        gui.press("enter")
    else:
        gui.hotkey("ctrl", "l")
        sleep(0.2)
        gui.write(search_text, interval=0.03)
        gui.press("enter")


def close():
    """Close the current active window using Alt+F4"""
    gui.hotkey("alt", "F4")
    print("Closing current window...")


def open_single_item(name):
    """Open a single app/website by name."""
    name = name.lower().strip()
    
    if name in websites:
        print(f"Opening '{name}' as website...")
        open_web(name)
    else:
        print(f"Opening '{name}' as app...")
        open_App(name)


def extract_song_name(text, for_youtube=False):
    """Extract song name from play command"""
    text = text.lower().strip()
    
    prefixes_to_remove = ["play", "song", "music"]
    
    if for_youtube:
        text = text.replace("on youtube", "").replace("in youtube", "")
        text = text.replace("youtube", "")
    
    for prefix in prefixes_to_remove:
        text = text.replace(prefix, "")
    
    return text.strip()


def parse_commands(text):
    """Parse a complex command into individual actions."""
    text = text.lower().strip()
    commands = []
    
    parts = re.split(r'\s+and\s+', text)
    last_opened_site = None
    
    for part in parts:
        part = part.strip()
        
        if part.startswith("type"):
            text_to_type = part.replace("type", "", 1).strip()
            text_to_type = text_to_type.strip('"').strip("'").strip()
            if text_to_type:
                commands.append(("type", text_to_type))
        
        elif part.startswith("search"):
            search_text = part.replace("search", "", 1).strip()
            search_text = search_text.strip('"').strip("'").strip()
            if search_text:
                commands.append(("search", (search_text, last_opened_site)))
        
        elif part.startswith("play"):
            if "youtube" in part or "on yt" in part or "in yt" in part:
                song = extract_song_name(part, for_youtube=True)
                if song:
                    commands.append(("play_youtube", song))
            else:
                song = extract_song_name(part, for_youtube=False)
                if song:
                    commands.append(("play_spotify", song))
        
        elif part.startswith("open"):
            item_names = part.replace("open", "", 1).strip()
            if item_names:
                items = item_names.split()
                
                i = 0
                while i < len(items):
                    matched = False
                    
                    if i + 2 < len(items):
                        three_word = f"{items[i]} {items[i+1]} {items[i+2]}"
                        if three_word in websites or three_word in multi_word_apps:
                            commands.append(("open", three_word))
                            last_opened_site = three_word
                            i += 3
                            matched = True
                            continue
                    
                    if not matched and i + 1 < len(items):
                        two_word = f"{items[i]} {items[i+1]}"
                        if two_word in websites or two_word in multi_word_apps:
                            commands.append(("open", two_word))
                            last_opened_site = two_word
                            i += 2
                            matched = True
                            continue
                    
                    if not matched:
                        commands.append(("open", items[i]))
                        last_opened_site = items[i]
                        i += 1
        
        elif "close" in part:
            commands.append(("close", None))
    
    return commands


def execute_command(action, target):
    """Execute a single parsed command"""
    if action == "open":
        open_single_item(target)
    elif action == "type":
        print(f"Typing: '{target}'")
        sleep(1)
        gui.write(target, interval=0.03)
        gui.press("enter")
    elif action == "search":
        search_text, site = target
        print(f"Searching for: '{search_text}' on {site if site else 'current page'}...")
        search_on_page(search_text, site)
    elif action == "play_spotify":
        print(f"Playing '{target}' on Spotify...")
        speak_thread = threading.Thread(target=speak, args=("",))
        speak_thread.start()
        play_music_on_spotify(target)
    elif action == "play_youtube":
        print(f"Playing '{target}' on YouTube...")
        speak_thread = threading.Thread(target=speak, args=("",))
        speak_thread.start()
        play_music_on_youtube(target)
    elif action == "close":
        close()


def process_rule_based(text):
    """Process command using rule-based matching (fallback mode)."""
    text_lower = text.lower().strip()
    
    # Battery commands
    if "battery" in text_lower and any(word in text_lower for word in ["what", "check", "percentage", "percent", "level", "status"]):
        check_percentage()
        return True
        
    # Weather commands
    if "weather" in text_lower or "climate" in text_lower:
        print(f"[VELAR] Checking weather...")
        location = ""
        if "in" in text_lower:
            location = text_lower.split("in")[-1].strip()
        elif "at" in text_lower:
            location = text_lower.split("at")[-1].strip()
        elif "for" in text_lower:
            location = text_lower.split("for")[-1].strip()
            
        if not location:
            location = "Hyderabad, Telangana, India"
            
        report = get_weather_by_address(location)
        
        if report and "Error" not in report and "Could not" not in report:
            lines = report.split('\n')
            summary = f"{lines[0]}. {lines[1]}. {lines[2]}."
            print(f"[VELAR] Weather: {summary}")
            speak_thread = threading.Thread(target=speak, args=(summary,))
            speak_thread.start()
        else:
            speak("Sorry, I couldn't get the weather information.")
        return True
    
    # GitHub search commands
    github_keywords = ["github", "repo", "repository", "repositories"]
    search_keywords = ["find", "search", "look for", "show me", "get"]
    
    if any(keyword in text_lower for keyword in github_keywords) and \
       any(keyword in text_lower for keyword in search_keywords):
        # Extract search query
        query = text_lower
        for remove in ["find", "search", "look for", "show me", "get", "github", "repo", "repository", "repositories", "on", "in"]:
            query = query.replace(remove, "")
        query = query.strip()
        
        if query:
            print(f"[VELAR] Searching GitHub for: {query}")
            speak("Searching GitHub repositories. Please wait.")
            
            try:
                result = search_github_sync(query)
                print(result)
                
                # Extract just the summary for TTS
                lines = result.split('\n')
                if len(lines) > 0:
                    summary = lines[0]  # "Found X GitHub repositories for 'query'"
                    speak(summary + ". Check the terminal for details.")
            except Exception as e:
                print(f"[VELAR] GitHub search error: {e}")
                speak("Sorry, I encountered an error searching GitHub.")
            return True
    
    # Web search via DuckDuckGo MCP
    if any(word in text_lower for word in ["search", "find", "look up"]) and \
       any(word in text_lower for word in ["web", "online", "internet", "duckduckgo"]):
        query = text_lower
        for remove in ["search", "find", "look up", "on", "the", "web", "online", "internet", "duckduckgo", "for"]:
            query = query.replace(remove, "")
        query = query.strip()
        
        if query:
            print(f"[VELAR] Searching web for: {query}")
            speak("Searching the web.")
            
            try:
                result = search_web_sync(query)
                print(result)
                speak("Search complete. Check the terminal for results.")
            except Exception as e:
                print(f"[VELAR] Web search error: {e}")
                speak("Sorry, web search failed.")
            return True
    
    # Obsidian notes search
    if "obsidian" in text_lower and any(word in text_lower for word in ["search", "find", "notes", "note"]):
        query = text_lower
        for remove in ["search", "find", "obsidian", "notes", "note", "in", "my", "for"]:
            query = query.replace(remove, "")
        query = query.strip()
        
        if query:
            print(f"[VELAR] Searching Obsidian notes for: {query}")
            speak("Searching your Obsidian notes.")
            
            try:
                result = search_obsidian_sync(query)
                print(result)
                speak("Search complete. Check the terminal.")
            except Exception as e:
                print(f"[VELAR] Obsidian search error: {e}")
                speak("Sorry, couldn't search Obsidian notes.")
            return True
    
    # Search web and save to Obsidian (NEW WORKFLOW)
    if ("search" in text_lower or "find" in text_lower) and \
       ("save" in text_lower or "copy" in text_lower or "paste" in text_lower) and \
       ("obsidian" in text_lower or "note" in text_lower):
        # Extract query
        query = text_lower
        for remove in ["search", "find", "save", "copy", "paste", "to", "in", "obsidian", "notes", "note", "for", "and", "the", "web", "links", "top", "5"]:
            query = query.replace(remove, "")
        query = query.strip()
        
        if query:
            print(f"[VELAR] Searching web for '{query}' and saving to Obsidian")
            speak(f"Searching for {query} and saving to Obsidian.")
            
            try:
                from Tools.obsidian_integration import search_and_save_sync
                note_path = search_and_save_sync(query)
                print(f"[VELAR] [OK] Saved to: {note_path}")
                speak(f"Search complete. Results saved to Obsidian note.")
            except Exception as e:
                print(f"[VELAR] Error: {e}")
                speak("Sorry, couldn't save to Obsidian.")
            return True
    
    # WhatsApp commands
    if is_whatsapp_command(text_lower):
        print(f"[VELAR] Detected WhatsApp command: {text_lower}")
        result = handle_whatsapp_command(text)
        if result.get("success"):
            print(f"[VELAR] WhatsApp message drafted for: {result.get('contact', 'unknown')}")
        else:
            print(f"[VELAR] WhatsApp command failed: {result.get('error', 'unknown error')}")
        return True
    
    # YouTube video commands (when YouTube is active)
    if is_youtube_active():
        handle_video_commands(text_lower)
        youtube_keywords = ["play", "pause", "resume", "stop", "volume", "louder", "quieter",
                           "forward", "back", "rewind", "skip", "next video", "previous video",
                           "next frame", "previous frame", "next chapter", "previous chapter",
                           "speed up", "slow down", "faster", "slower", "beginning", "start", "end",
                           "search"]
        if any(keyword in text_lower for keyword in youtube_keywords):
            print(f"[VELAR] YouTube command executed: {text_lower}")
            return True
    
    # Browser commands (when browser is active)
    if is_browser_active():
        handle_browser_commands(text_lower)
        browser_keywords = ["new tab", "close tab", "zoom", "refresh", "reload", 
                           "next tab", "previous tab", "history", "bookmarks",
                           "go back", "go forward", "developer tools", "inspect",
                           "full screen", "fullscreen", "private window", "incognito",
                           "browser menu", "naya tab", "tab band", "peeche", "aage"]
        if any(keyword in text_lower for keyword in browser_keywords):
            print(f"[VELAR] Browser command executed: {text_lower}")
            return True
    
    # Parse and execute general commands
    commands = parse_commands(text_lower)
    
    if not commands:
        return False
    
    print(f"[VELAR] Parsed {len(commands)} command(s): {commands}")
    
    for i, (action, target) in enumerate(commands):
        if i > 0:
            sleep(1)
        execute_command(action, target)
    
    return True


# ============================================================================
# SINGLE TASK EXECUTOR (internal — called by queue for each sub-task)
# ============================================================================

def _execute_single_task(text: str) -> dict:
    """
    Execute a SINGLE task through the full pipeline.
    Returns a result dict. Used by the multi-task queue system.
    
    Pipeline: PrimaryBrain (which handles memory, LLM intent, rule-based fallback, and conversational response)
    """
    text = text.strip()
    
    if not text:
        return {"status": "error", "response": "Empty input."}
    
    _safe_print(f"\n[Brain] Executing single task: '{text[:120]}'")
    
    # Route completely to PrimaryBrain for integrated handling
    try:
        from Brain.primary_brain import get_primary_brain
        brain = get_primary_brain()
        result = brain.process(text)
        
        response = ""
        if isinstance(result, dict):
            response = result.get("response", result.get("message", ""))
            # For tool results (GitHub search, web search, etc.) that store
            # output in "result" key instead of "response"
            if not response and result.get("result"):
                response = str(result["result"])
        else:
            response = str(result)
            
        return {"status": "success", "handler": "primary_brain", "response": response}
    except Exception as e:
        safe_err = str(e).encode('ascii', errors='replace').decode()
        _safe_print(f"[Brain] PrimaryBrain error: {safe_err}")
    
    # Absolute last resort
    _safe_print(f"[Brain] Unknown command: {text[:120]}")
    speak("I'm not sure what you want me to do. Could you please rephrase?")
    return {"status": "error", "response": "Could not process this request."}


# ============================================================================
# MAIN BRAIN ENTRY POINT (with multi-task queue support)
# ============================================================================

def Automation_Brain(text):
    """
    Main brain that handles voice commands.
    
    NEW: Supports multi-task requests!
    If the user gives a request with multiple tasks (e.g., 
    "search GitHub for opencv projects and I have a meeting tomorrow"),
    the system will:
    1. Decompose the request into separate tasks via LLM
    2. Queue all tasks
    3. Execute them concurrently (agent tasks run in parallel)
    4. Deliver a unified response after ALL tasks complete
    
    Single-task inputs flow through normally with zero overhead.
    """
    text = text.strip()
    
    if not text:
        return
    
    _safe_print(f"\n{'='*60}")
    _safe_print(f"[Brain] Input: '{text[:120]}'")
    _safe_print(f"{'='*60}")
    
    try:
        from Brain.task_queue import process_multi_task
        
        result = process_multi_task(text, _execute_single_task)
        
        # Log result summary
        if result.get("multi_task"):
            task_count = result.get("task_count", 0)
            successful = result.get("successful", 0)
            failed = result.get("failed", 0)
            total_time = result.get("total_time", 0)
            print(f"\n[Brain] Multi-task complete: {successful}/{task_count} succeeded ({total_time:.1f}s)")
            if failed:
                print(f"[Brain] {failed} task(s) failed")
        else:
            print(f"[Brain] [OK] Single task completed")
        
        return result
        
    except ImportError as e:
        # Fallback: if task_queue module fails to import, use direct execution
        print(f"[Brain] Task queue unavailable ({e}), using direct execution")
        return _execute_single_task(text)
    except Exception as e:
        print(f"[Brain] Multi-task processing error: {e}")
        # Fallback to direct single-task execution
        return _execute_single_task(text)

