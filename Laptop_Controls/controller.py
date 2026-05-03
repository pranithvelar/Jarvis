"""
Laptop Controller for VELAR
System-level controls: brightness, volume, WiFi, Bluetooth, sleep, shutdown, etc.

Usage:
    from Laptop_Controls.controller import LaptopController
    lc = LaptopController()
    lc.execute("brightness", level=80)
    lc.execute("volume", action="mute")
    lc.execute("shutdown")
"""

import sys
import os
import subprocess
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class LaptopController:
    """
    System-level laptop controls.
    Connected to both Primary and Secondary Brain via ToolsProvider.
    IntentRouter routes laptop-related intents here.
    """

    def execute(self, action: str, **kwargs) -> dict:
        """
        Execute a laptop control action.
        
        Args:
            action: The control action (brightness, volume, wifi, bluetooth,
                    sleep, shutdown, restart, screenshot, lock)
            **kwargs: Action-specific parameters
            
        Returns:
            Dict with success status and message
        """
        action = action.lower().strip()
        
        handler = {
            "brightness": self._brightness,
            "volume": self._volume,
            "wifi": self._wifi,
            "bluetooth": self._bluetooth,
            "sleep": self._sleep,
            "shutdown": self._shutdown,
            "restart": self._restart,
            "screenshot": self._screenshot,
            "lock": self._lock,
        }.get(action)
        
        if handler:
            return handler(**kwargs)
        
        return {"success": False, "message": f"Unknown action: {action}"}

    def _brightness(self, level: int = None, action: str = None, **_) -> dict:
        """Set screen brightness (0-100)."""
        try:
            import screen_brightness_control as sbc
            
            if action == "up":
                current = sbc.get_brightness()[0]
                level = min(100, current + 20)
            elif action == "down":
                current = sbc.get_brightness()[0]
                level = max(0, current - 20)
            
            if level is not None:
                sbc.set_brightness(level)
                return {"success": True, "message": f"Brightness set to {level}%"}
            
            current = sbc.get_brightness()[0]
            return {"success": True, "message": f"Current brightness: {current}%"}
        except ImportError:
            return {"success": False, "message": "screen_brightness_control not installed"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _volume(self, action: str = "up", level: int = None, **_) -> dict:
        """Control system volume."""
        import pyautogui as gui
        
        if action == "mute" or action == "unmute":
            gui.press("volumemute")
            return {"success": True, "message": f"Volume {action}d"}
        elif action == "up":
            for _ in range(level or 5):
                gui.press("volumeup")
            return {"success": True, "message": "Volume increased"}
        elif action == "down":
            for _ in range(level or 5):
                gui.press("volumedown")
            return {"success": True, "message": "Volume decreased"}
        
        return {"success": False, "message": f"Unknown volume action: {action}"}

    def _wifi(self, action: str = "status", **_) -> dict:
        """Toggle WiFi on/off."""
        try:
            if action == "off":
                subprocess.run(["netsh", "interface", "set", "interface", "Wi-Fi", "admin=disabled"], check=True)
                return {"success": True, "message": "WiFi disabled"}
            elif action == "on":
                subprocess.run(["netsh", "interface", "set", "interface", "Wi-Fi", "admin=enabled"], check=True)
                return {"success": True, "message": "WiFi enabled"}
            else:
                result = subprocess.run(["netsh", "interface", "show", "interface", "Wi-Fi"], capture_output=True, text=True)
                return {"success": True, "message": result.stdout.strip()}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _bluetooth(self, action: str = "status", **_) -> dict:
        """Toggle Bluetooth (requires pybluez or system commands)."""
        return {"success": False, "message": "Bluetooth control not yet implemented"}

    def _sleep(self, **_) -> dict:
        """Put laptop to sleep."""
        try:
            subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
            return {"success": True, "message": "Going to sleep"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _shutdown(self, timer: int = 0, **_) -> dict:
        """Shutdown the laptop."""
        try:
            subprocess.run(["shutdown", "/s", "/t", str(timer)])
            return {"success": True, "message": f"Shutting down in {timer} seconds"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _restart(self, **_) -> dict:
        """Restart the laptop."""
        try:
            subprocess.run(["shutdown", "/r", "/t", "5"])
            return {"success": True, "message": "Restarting in 5 seconds"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _screenshot(self, **_) -> dict:
        """Take a screenshot."""
        import pyautogui as gui
        gui.press("printscreen")
        return {"success": True, "message": "Screenshot taken"}

    def _lock(self, **_) -> dict:
        """Lock the screen."""
        try:
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"])
            return {"success": True, "message": "Screen locked"}
        except Exception as e:
            return {"success": False, "message": str(e)}


# ============================================================================
# GLOBAL INSTANCE
# ============================================================================
_controller = None


def get_laptop_controller() -> LaptopController:
    """Get the global LaptopController instance."""
    global _controller
    if _controller is None:
        _controller = LaptopController()
    return _controller
