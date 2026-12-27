import threading
import asyncio
import socket
import platform
import json
import os
import traceback
import tkinter as tk
import customtkinter as ctk
from aiohttp import web
from pynput.mouse import Controller as MouseController, Button
from pynput.keyboard import Controller as KeyboardController, Key
from zeroconf import ServiceInfo, Zeroconf

mouse = MouseController()
keyboard = KeyboardController()
CONFIG_FILE = "remote_hub_config.json"


class WatermarkOverlay(tk.Toplevel):
    """Genomskinlig, klick-genomsläpplig vattenstämpel i nedre högra hörnet."""
    def __init__(self, master):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)

        system = platform.system()
        bg_color = "#010101"

        if system == "Windows":
            self.config(bg=bg_color)
            self.attributes("-transparentcolor", bg_color)
            self.attributes("-alpha", 0.65)
        elif system == "Darwin":
            self.config(bg="systemTransparent")
            self.attributes("-transparent", True)
            self.attributes("-alpha", 0.65)
            bg_color = "systemTransparent"

        label = tk.Label(
            self,
            text="Hosting PC - Remote Hub\nAnsluten via PhoneLink",
            font=("Segoe UI", 12),
            fg="#CCCCCC",
            bg=bg_color,
            justify="right"
        )
        label.pack(padx=10, pady=10)

        self.update_idletasks()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        win_w = self.winfo_reqwidth()
        win_h = self.winfo_reqheight()
        self.geometry(f"+{screen_w - win_w - 25}+{screen_h - win_h - 55}")

        if system == "Windows":
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20)


class RemoteHubApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Remote Hub")
        self.geometry("450x400")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.config_data = self.load_config()
        self.is_hosting = False
        self.watermark = None
        self.server_thread = None
        self.loop = None
        self.zeroconf = None
        self.service_info = None

        self.tabview = ctk.CTkTabview(self, width=410, height=360)
        self.tabview.pack(padx=20, pady=15, fill="both", expand=True)
        self.tab_home = self.tabview.add("Home")
        self.tab_settings = self.tabview.add("Settings")

        self.setup_home_tab()
        self.setup_settings_tab()
        self.update_watermark_lock_state()

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"pin": "", "show_watermark": True}

    def save_config(self):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.config_data, f)

    def setup_home_tab(self):
        ctk.CTkLabel(
            self.tab_home,
            text="Remote Hub",
            font=ctk.CTkFont(size=24, weight="bold")
        ).pack(pady=(20, 5))

        self.pc_name = socket.gethostname()
        self.local_ip = self.get_local_ip()

        ctk.CTkLabel(
            self.tab_home,
            text=f"Dator: {self.pc_name}\nLokal IP: {self.local_ip}",
            font=ctk.CTkFont(size=13),
            text_color="gray"
        ).pack(pady=5)

        self.security_badge = ctk.CTkLabel(self.tab_home, text="", font=ctk.CTkFont(size=12))
        self.security_badge.pack(pady=5)

        self.host_button = ctk.CTkButton(
            self.tab_home,
            text="Host PC",
            font=ctk.CTkFont(size=16, weight="bold"),
            height=45,
            width=200,
            command=self.toggle_hosting
        )
        self.host_button.pack(pady=15)

        self.status_label = ctk.CTkLabel(self.tab_home, text="Status: Redo att ansluta", text_color="#AAAAAA")
        self.status_label.pack(pady=5)
    def setup_settings_tab(self):
        ctk.CTkLabel(
            self.tab_settings,
            text="Säkerhet & Vattenstämpel",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(pady=(10, 5))

        ctk.CTkLabel(
            self.tab_settings,
            text="Ställ in en PIN-kod (4–6 siffror) för att skydda\ndatorn och låsa upp valet att dölja vattenstämpeln.",
            font=ctk.CTkFont(size=12),
            text_color="gray"
        ).pack(pady=(0, 10))

        pin_frame = ctk.CTkFrame(self.tab_settings, fg_color="transparent")
        pin_frame.pack(pady=5)

        self.pin_entry = ctk.CTkEntry(
            pin_frame,
            placeholder_text="4–6 siffror",
            width=140,
            show="*"
        )
        if self.config_data["pin"]:
            self.pin_entry.insert(0, self.config_data["pin"])
        self.pin_entry.pack(side="left", padx=5)

        ctk.CTkButton(
            pin_frame,
            text="Spara PIN",
            width=90,
            command=self.on_save_pin
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            pin_frame,
            text="Ta bort",
            width=70,
            fg_color="#555555",
            hover_color="#444444",
            command=self.on_clear_pin
        ).pack(side="left", padx=5)

        self.pin_feedback = ctk.CTkLabel(self.tab_settings, text="", font=ctk.CTkFont(size=12))
        self.pin_feedback.pack(pady=2)

        self.watermark_var = ctk.BooleanVar(value=self.config_data["show_watermark"])
        self.watermark_switch = ctk.CTkSwitch(
            self.tab_settings,
            text="Visa vattenstämpel (Hosting PC - Remote Hub)",
            variable=self.watermark_var,
            command=self.on_toggle_watermark
        )
        self.watermark_switch.pack(pady=(15, 5))

        self.lock_hint_label = ctk.CTkLabel(
            self.tab_settings,
            text="🔒 Kräver en aktiv PIN-kod (4–6 siffror) för att stängas av",
            font=ctk.CTkFont(size=11),
            text_color="#E0A800"
        )
        self.lock_hint_label.pack()

    def on_save_pin(self):
        pin = self.pin_entry.get().strip()
        if pin.isdigit() and 4 <= len(pin) <= 6:
            self.config_data["pin"] = pin
            self.save_config()
            self.pin_feedback.configure(text="✓ PIN-kod sparad!", text_color="#5CB85C")
            self.update_watermark_lock_state()
        else:
            self.pin_feedback.configure(text="✗ Måste vara 4–6 siffror", text_color="#D9534F")

    def on_clear_pin(self):
        self.pin_entry.delete(0, "end")
        self.config_data["pin"] = ""
        self.config_data["show_watermark"] = True
        self.watermark_var.set(True)
        self.save_config()
        self.pin_feedback.configure(text="PIN-kod borttagen", text_color="gray")
        self.update_watermark_lock_state()
        self.refresh_live_watermark()

    def on_toggle_watermark(self):
        self.config_data["show_watermark"] = self.watermark_var.get()
        self.save_config()
        self.refresh_live_watermark()

    def update_watermark_lock_state(self):
        has_valid_pin = len(self.config_data["pin"]) >= 4
        if has_valid_pin:
            self.watermark_switch.configure(state="normal")
            self.lock_hint_label.configure(text="🔓 Upplåst! Vattenstämpeln kan nu döljas.", text_color="#5CB85C")
            self.security_badge.configure(text="🔒 PIN-skydd aktivt", text_color="#5CB85C")
        else:
            self.watermark_var.set(True)
            self.config_data["show_watermark"] = True
            self.watermark_switch.configure(state="disabled")
            self.lock_hint_label.configure(text="🔒 Kräver en aktiv PIN-kod (4–6 siffror) för att stängas av", text_color="#E0A800")
            self.security_badge.configure(text="⚠️ Ingen PIN-kod inställd (Öppen anslutning)", text_color="#E0A800")

    def refresh_live_watermark(self):
        if self.is_hosting:
            if self.config_data["show_watermark"] and not self.watermark:
                self.watermark = WatermarkOverlay(self)
            elif not self.config_data["show_watermark"] and self.watermark:
                self.watermark.destroy()
                self.watermark = None
    def get_local_ip(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"

    def toggle_hosting(self):
        if not self.is_hosting:
            self.start_hosting()
        else:
            self.stop_hosting()

    def start_hosting(self):
        self.is_hosting = True
        self.host_button.configure(text="Stop Hosting", fg_color="#D9534F", hover_color="#C9302C")
        self.status_label.configure(text="Hosting aktiv på port 8765...", text_color="#5CB85C")
        self.refresh_live_watermark()

        self.server_thread = threading.Thread(target=self.run_server, daemon=True)
        self.server_thread.start()

    def stop_hosting(self):
        self.is_hosting = False
        self.host_button.configure(text="Host PC", fg_color=["#3B8ED0", "#1F6AA5"], hover_color=["#36719F", "#144870"])
        self.status_label.configure(text="Status: Stoppad", text_color="#AAAAAA")

        if self.watermark:
            self.watermark.destroy()
            self.watermark = None

        if self.zeroconf and self.service_info:
            try:
                self.zeroconf.unregister_service(self.service_info)
                self.zeroconf.close()
            except Exception:
                pass

        if self.loop:
            self.loop.call_soon_threadsafe(self.loop.stop)

    def register_mdns(self):
        try:
            self.zeroconf = Zeroconf()
            self.service_info = ServiceInfo(
                "_remotehub._tcp.local.",
                f"{self.pc_name}._remotehub._tcp.local.",
                addresses=[socket.inet_aton(self.local_ip)],
                port=8765,
                properties={
                    "pc_name": self.pc_name,
                    "os": platform.system(),
                    "pin_required": str(bool(self.config_data["pin"]))
                }
            )
            self.zeroconf.register_service(self.service_info)
        except Exception:
            pass

    async def websocket_handler(self, request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        required_pin = self.config_data["pin"]
        authenticated = (required_pin == "")

        await ws.send_json({
            "type": "hello",
            "pc_name": self.pc_name,
            "pin_required": not authenticated,
            "show_watermark": self.config_data["show_watermark"]
        })

        if authenticated:
            self.after(0, lambda: self.status_label.configure(text="Telefon ansluten!", text_color="#5BC0DE"))
        else:
            self.after(0, lambda: self.status_label.configure(text="Telefon väntar på PIN-kod...", text_color="#E0A800"))

        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                data = msg.json()

                if data.get("type") == "auth":
                    if data.get("pin") == required_pin:
                        authenticated = True
                        await ws.send_json({
                            "type": "auth_result",
                            "success": True,
                            "show_watermark": self.config_data["show_watermark"]
                        })
                        self.after(0, lambda: self.status_label.configure(text="Telefon ansluten (PIN godkänd)!", text_color="#5BC0DE"))
                    else:
                        await ws.send_json({"type": "auth_result", "success": False})
                    continue

                if not authenticated:
                    continue

                self.handle_command(data)

        self.after(0, lambda: self.status_label.configure(text="Hosting aktiv (väntar på telefon)...", text_color="#5CB85C"))
        return ws

    def handle_command(self, data):
        cmd_type = data.get("type")
        if cmd_type == "move":
            mouse.move(data.get("dx", 0), data.get("dy", 0))
        elif cmd_type == "click":
            btn = Button.right if data.get("button") == "right" else Button.left
            mouse.click(btn, 1)
        elif cmd_type == "text":
            keyboard.type(data.get("text", ""))
        elif cmd_type == "key":
            key_map = {
                "enter": Key.enter,
                "backspace": Key.backspace,
                "esc": Key.esc,
                "tab": Key.tab,
                "space": Key.space
            }
            key_obj = key_map.get(data.get("key"))
            if key_obj:
                keyboard.press(key_obj)
                keyboard.release(key_obj)

    def run_server(self):
        self.register_mdns()
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

        app = web.Application()
        app.router.add_get("/ws", self.websocket_handler)

        runner = web.AppRunner(app)
        self.loop.run_until_complete(runner.setup())
        site = web.TCPSite(runner, "0.0.0.0", 8765)
        self.loop.run_until_complete(site.start())
        self.loop.run_forever()


if __name__ == "__main__":
    try:
        app = RemoteHubApp()
        app.protocol("WM_DELETE_WINDOW", lambda: (app.stop_hosting(), app.destroy()))
        app.mainloop()
    except Exception:
        with open("crash_log.txt", "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
