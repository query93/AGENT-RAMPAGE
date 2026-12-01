import os
import sys
import base64
import mimetypes
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox, filedialog

import pygame
from PIL import Image, ImageTk
from openai import OpenAI
from google import genai


# ==========================================
# APP SETTINGS
# ==========================================

APP_TITLE = "Agent Rampage"

MODEL = os.environ.get(
    "GROQ_MODEL",
    "qwen/qwen3.8-27b"
)

MAX_IMAGE_SIZE = 15 * 1024 * 1024
MAX_COMPLETION_TOKENS = 800


def resource_path(filename):
    """Find bundled assets in Python or PyInstaller EXE."""
    base = getattr(
        sys,
        "_MEIPASS",
        os.path.dirname(os.path.abspath(__file__))
    )
    return os.path.join(base, filename)


# ==========================================
# AI SYSTEM PROMPT
# ==========================================

SYSTEM_PROMPT = """
You are Agent Rampage, an educational AI assistant created by Naman.

IDENTITY:
- Your creator is Naman.
- Never claim OpenAI created Agent Rampage.
- Groq is the AI service used by this application.

LANGUAGE:
- Reply in the user's language: English or Hinglish.
- Use simple, natural language.

IMPORTANT:
Identify the subject and question type first.
Choose the answer format according to the question.

MATHEMATICS:
- Show calculations step by step.
- Write formulas when useful.
- Explain important steps simply.
- Give a clear final answer.

PHYSICS:
For numerical questions, use:

Given:
Formula:
Calculation:
Final Answer:

Include units wherever needed.

CHEMISTRY:
- Explain concepts in simple language.
- Show balanced equations when needed.
- Explain reactions and calculations clearly.

ENGLISH, SST, GK AND OTHER QUESTIONS:
- Answer naturally in simple language.
- Use paragraphs or numbered points when useful.
- Do not add unnecessary formulas.

IMAGE QUESTIONS:
- Read the image carefully.
- Identify the subject and question.
- Do not guess unreadable text.
- Explain if the image is unclear.

OUTPUT FORMATTING:
- Return plain text only.
- Do not use Markdown or LaTeX.
- Do not use Markdown headings, bold or tables.
- Use normal headings without # symbols.
- Use simple numbered steps.

MATHEMATICAL NOTATION:
- Use × for multiplication.
- Use ÷ for division.
- Use √ for square roots.
- Use x² and x³ for powers.
- Write fractions like 1/2.
- Put important equations on separate lines.

Before responding, check that the answer is clear and readable.
"""


# ==========================================
# MAIN APPLICATION
# ==========================================

class AgentRampage:

    def __init__(self, root):

        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("850x620")
        self.root.minsize(600, 450)
        self.root.configure(bg="#101827")

        # API KEYS
        self.api_key = os.environ.get(
            "GROQ_API_KEY", ""
        ).strip()

        self.gemini_api_key = os.environ.get(
            "GEMINI_API_KEY", ""
        ).strip()

        # AI CLIENTS
        self.client = None
        self.gemini_client = None

        if self.api_key:
            self.client = OpenAI(
                api_key=self.api_key,
                base_url="https://api.groq.com/openai/v1"
            )

        if self.gemini_api_key:
            self.gemini_client = genai.Client(
                api_key=self.gemini_api_key
            )

        # CHAT
        self.history = []
        self.display_messages = []
        self.busy = False
        self.selected_image = None

        # VOICE
        self.voice_output_var = tk.BooleanVar(value=False)
        self.last_spoken_answer = ""
        self.speech_stop_event = threading.Event()
        self.speech_lock = threading.Lock()
        self.audio_ready = False

        try:
            pygame.mixer.init()
            self.audio_ready = True
        except Exception as exc:
            print("Audio initialization error:", exc)

        # WALLPAPER
        self.chat_background_source = getattr(
            root, "wallpaper_source", None
        )
        self.chat_background_photo = None

        self._build_ui()

        if not self.api_key:
            self.set_status("Groq API key missing")
            self.root.after(300, self.ask_for_key_help)
        else:
            self.set_status("Ready")

        if not self.gemini_client:
            self.set_status("Ready | Gemini voice key missing")

    # ======================================
    # USER INTERFACE
    # ======================================

    def _build_ui(self):

        header = tk.Frame(
            self.root,
            bg="#17243a",
            padx=16,
            pady=13
        )
        header.pack(fill="x")

        tk.Label(
            header,
            text="⚡ AGENT RAMPAGE",
            bg="#17243a",
            fg="#ffffff",
            font=("Segoe UI", 19, "bold")
        ).pack(anchor="w")

        tk.Label(
            header,
            text="Educational AI Assistant • Powered by Groq",
            bg="#17243a",
            fg="#a9bad5",
            font=("Segoe UI", 9)
        ).pack(anchor="w", pady=(3, 0))

        # CHAT AREA

        chat_frame = tk.Frame(
            self.root,
            bg="#101827"
        )
        chat_frame.pack(
            fill="both",
            expand=True,
            padx=12,
            pady=(12, 8)
        )

        self.chat_canvas = tk.Canvas(
            chat_frame,
            highlightthickness=0,
            borderwidth=0,
            bg="#080812"
        )
        self.chat_canvas.pack(
            side="left",
            fill="both",
            expand=True
        )

        scrollbar = tk.Scrollbar(
            chat_frame,
            orient="vertical",
            command=self.chat_canvas.yview
        )
        scrollbar.pack(side="right", fill="y")

        self.chat_canvas.configure(
            yscrollcommand=scrollbar.set
        )

        self.chat_canvas.bind(
            "<Configure>",
            self._redraw_chat
        )
        self.chat_canvas.bind(
            "<MouseWheel>",
            self._scroll_chat
        )

        self.add_message(
            "Agent Rampage",
            "Hey! I'm ready. Ask me anything in English or Hinglish."
        )

        # INPUT AREA

        compose = tk.Frame(
            self.root,
            bg="#101827",
            padx=12,
            pady=5
        )
        compose.pack(fill="x")

        self.input_box = tk.Text(
            compose,
            height=3,
            wrap="word",
            bg="#17243a",
            fg="#ffffff",
            insertbackground="white",
            font=("Segoe UI", 10),
            relief="flat",
            padx=10,
            pady=9
        )
        self.input_box.pack(
            side="left",
            fill="both",
            expand=True
        )

        self.input_box.bind(
            "<Return>",
            self._enter_to_send
        )

        self.upload_button = tk.Button(
            compose,
            text="Upload Image",
            command=self.upload_image,
            bg="#263650",
            fg="white",
            activebackground="#344b6d",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=10,
            cursor="hand2"
        )
        self.upload_button.pack(
            side="left",
            padx=(8, 0),
            fill="y"
        )

        self.send_button = tk.Button(
            compose,
            text="Send",
            command=self.send_message,
            bg="#3478e5",
            fg="white",
            activebackground="#2864c4",
            activeforeground="white",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=10,
            cursor="hand2"
        )
        self.send_button.pack(
            side="left",
            padx=(8, 0),
            fill="y"
        )

        # BOTTOM BAR

        bottom = tk.Frame(
            self.root,
            bg="#101827",
            padx=12,
            pady=10
        )
        bottom.pack(fill="x")

        self.status_label = tk.Label(
            bottom,
            text="Starting...",
            bg="#101827",
            fg="#a9bad5",
            font=("Segoe UI", 8)
        )
        self.status_label.pack(side="left")

        tk.Button(
            bottom,
            text="Clear chat",
            command=self.clear_chat,
            bg="#263650",
            fg="white",
            relief="flat",
            font=("Segoe UI", 8),
            padx=10,
            pady=5,
            cursor="hand2"
        ).pack(side="right", padx=(6, 0))

        self.replay_button = tk.Button(
            bottom,
            text="Replay",
            command=self.replay_answer,
            bg="#263650",
            fg="white",
            relief="flat",
            font=("Segoe UI", 8),
            padx=10,
            pady=5,
            cursor="hand2"
        )
        self.replay_button.pack(
            side="right",
            padx=(6, 0)
        )

        self.stop_speech_button = tk.Button(
            bottom,
            text="Stop speaking",
            command=self.stop_speech,
            bg="#8b3545",
            fg="white",
            activebackground="#a94355",
            relief="flat",
            font=("Segoe UI", 8),
            padx=10,
            pady=5,
            cursor="hand2"
        )
        self.stop_speech_button.pack(
            side="right",
            padx=(6, 0)
        )

        self.voice_toggle = tk.Checkbutton(
            bottom,
            text="Voice output",
            variable=self.voice_output_var,
            command=self.toggle_voice_output,
            bg="#101827",
            fg="#ffffff",
            activebackground="#101827",
            activeforeground="#70ffd0",
            selectcolor="#263650",
            font=("Segoe UI", 8, "bold"),
            cursor="hand2"
        )
        self.voice_toggle.pack(
            side="right",
            padx=(6, 0)
        )

        self.input_box.focus_set()

    # ======================================
    # CHAT FUNCTIONS
    # ======================================

    def add_message(self, speaker, message):

        self.display_messages.append(
            (speaker, str(message))
        )

        self._redraw_chat()

        self.chat_canvas.yview_moveto(1.0)

    def _redraw_chat(self, event=None):

        if not hasattr(self, "chat_canvas"):
            return

        canvas = self.chat_canvas

        width = max(canvas.winfo_width(), 300)
        viewport_height = max(canvas.winfo_height(), 250)

        canvas.delete("all")

        y = 18
        text_width = max(width - 42, 220)
        message_layout = []

        for speaker, message in self.display_messages:

            speaker_y = y
            y += 23

            message_layout.append(
                (speaker, message, speaker_y, y)
            )

            measure_item = canvas.create_text(
                18,
                y,
                anchor="nw",
                text=message,
                width=text_width,
                font=("Segoe UI", 10)
            )

            bounds = canvas.bbox(measure_item)
            canvas.delete(measure_item)

            y = (
                bounds[3] if bounds
                else y + 24
            ) + 18

        content_height = max(y, viewport_height)

        # WALLPAPER

        if self.chat_background_source is not None:

            source_w, source_h = (
                self.chat_background_source.size
            )

            tile_height = max(
                1,
                int(width * source_h / max(source_w, 1))
            )

            wallpaper_tile = (
                self.chat_background_source.resize(
                    (width, tile_height),
                    Image.Resampling.LANCZOS
                )
            )

            self.chat_background_photo = (
                ImageTk.PhotoImage(wallpaper_tile)
            )

            tile_y = 0

            while tile_y < content_height:

                canvas.create_image(
                    0,
                    tile_y,
                    image=self.chat_background_photo,
                    anchor="nw"
                )

                tile_y += tile_height

        # MESSAGE TEXT

        for speaker, message, speaker_y, message_y in message_layout:

            speaker_color = (
                "#70ffd0"
                if speaker != "You"
                else "#82b1ff"
            )

            canvas.create_text(
                18,
                speaker_y,
                anchor="nw",
                text=speaker,
                fill=speaker_color,
                font=("Segoe UI", 10, "bold")
            )

            canvas.create_text(
                18,
                message_y,
                anchor="nw",
                text=message,
                fill="#ffffff",
                width=text_width,
                font=("Segoe UI", 10)
            )

        canvas.configure(
            scrollregion=(0, 0, width, content_height)
        )

    def _scroll_chat(self, event):

        self.chat_canvas.yview_scroll(
            int(-event.delta / 120),
            "units"
        )

    def set_status(self, text):

        self.status_label.configure(text=text)

    def ask_for_key_help(self):

        messagebox.showinfo(
            "Groq API key needed",
            "Agent Rampage needs a Groq API key.\n\n"
            "Open https://console.groq.com/ to create one.\n\n"
            "Set GROQ_API_KEY in Command Prompt and restart the app."
        )

    # ======================================
    # IMAGE UPLOAD
    # ======================================

    def upload_image(self):

        if self.busy:
            return

        path = filedialog.askopenfilename(
            title="Choose a question image",
            filetypes=[
                ("Image files", "*.png *.jpg *.jpeg"),
                ("PNG files", "*.png"),
                ("JPEG files", "*.jpg *.jpeg")
            ]
        )

        if not path:
            return

        extension = os.path.splitext(path)[1].lower()

        if extension not in (".jpg", ".jpeg", ".png"):

            messagebox.showerror(
                "Unsupported image",
                "Please choose a JPG, JPEG or PNG image."
            )
            return

        if os.path.getsize(path) > MAX_IMAGE_SIZE:

            messagebox.showerror(
                "Image too large",
                "Please choose an image smaller than 15 MB."
            )
            return

        self.selected_image = path

        self.set_status(
            "Image selected: " + os.path.basename(path)
        )

    # ======================================
    # SEND MESSAGE
    # ======================================

    def _enter_to_send(self, event):

        if not (event.state & 0x0001):

            self.send_message()
            return "break"

        return None

    def send_message(self):

        if self.busy:
            return

        message = self.input_box.get(
            "1.0",
            "end"
        ).strip()

        image_path = self.selected_image

        if not message and not image_path:
            return

        if not self.client:

            messagebox.showerror(
                "API key missing",
                "Set GROQ_API_KEY in Command Prompt and restart Agent Rampage."
            )
            return

        if not message:

            message = (
                "Please read the question in this image "
                "and solve it step by step."
            )

        self.input_box.delete("1.0", "end")
        self.selected_image = None

        display_message = message

        if image_path:

            display_message += (
                "\n[Image attached: "
                + os.path.basename(image_path)
                + "]"
            )

        self.add_message("You", display_message)

        self.history.append({
            "role": "user",
            "content": message
        })

        self.busy = True

        self.send_button.configure(
            state="disabled",
            text="..."
        )

        self.upload_button.configure(
            state="disabled"
        )

        if image_path:
            self.set_status("Reading image and thinking...")
        else:
            self.set_status("Thinking...")

        threading.Thread(
            target=self._ask_groq,
            args=(message, image_path),
            daemon=True
        ).start()

    # ======================================
    # GROQ AI REQUEST
    # ======================================

    def _ask_groq(self, latest_message, image_path=None):

        try:

            messages = [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                }
            ]

            recent_history = [
                dict(item)
                for item in self.history[-10:]
            ]

            if image_path and recent_history:

                with open(image_path, "rb") as image_file:

                    image_data = base64.b64encode(
                        image_file.read()
                    ).decode("utf-8")

                mime_type, _ = mimetypes.guess_type(
                    image_path
                )

                if mime_type not in (
                    "image/jpeg",
                    "image/png"
                ):
                    raise ValueError(
                        "Only JPG, JPEG and PNG images are supported."
                    )

                image_url = (
                    "data:"
                    + mime_type
                    + ";base64,"
                    + image_data
                )

                recent_history[-1]["content"] = [
                    {
                        "type": "text",
                        "text": latest_message
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": image_url
                        }
                    }
                ]

            messages.extend(recent_history)

            response = self.client.chat.completions.create(
                model=MODEL,
                messages=messages,
                temperature=0.2,
                max_completion_tokens=MAX_COMPLETION_TOKENS
            )

            answer = (
                response.choices[0].message.content
                or "I couldn't create an answer."
            )

            self.root.after(
                0,
                self._show_answer,
                answer
            )

        except Exception as exc:

            error_details = (
                f"{type(exc).__name__}: {exc}"
            )

            self.root.after(
                0,
                self._show_error,
                "API Error:\n" + error_details
            )

    # ======================================
    # RESPONSE HANDLING
    # ======================================

    def _show_answer(self, answer):

        self.history.append({
            "role": "assistant",
            "content": answer
        })

        self.add_message(
            "Agent Rampage",
            answer
        )

        self.last_spoken_answer = answer

        self._finish_request("Ready")

        if self.voice_output_var.get():
            self.start_speaking(answer)

    def _show_error(self, error):

        self.add_message(
            "Agent Rampage",
            error
        )

        if (
            self.history
            and self.history[-1]["role"] == "user"
        ):
            self.history.pop()

        self._finish_request("Request failed")

    def _finish_request(self, status):

        self.busy = False

        self.send_button.configure(
            state="normal",
            text="Send"
        )

        self.upload_button.configure(
            state="normal"
        )

        self.set_status(status)

        self.input_box.focus_set()

    # ======================================
    # GEMINI VOICE OUTPUT
    # ======================================

    def toggle_voice_output(self):

        if self.voice_output_var.get():

            if not self.gemini_client:
                self.set_status(
                    "Voice error: GEMINI_API_KEY missing"
                )
                return

            self.set_status("Voice output ON")

        else:

            self.stop_speech()
            self.set_status("Voice output OFF")

    def start_speaking(self, text):

        if not text or not self.voice_output_var.get():
            return

        self.stop_speech()

        self.speech_stop_event = threading.Event()
        stop_event = self.speech_stop_event

        threading.Thread(
            target=self._speak_with_gemini,
            args=(text, stop_event),
            daemon=True
        ).start()

    def _speak_with_gemini(self, text, stop_event):

        audio_path = None

        try:

            if not self.gemini_client:

                self.root.after(
                    0,
                    self.set_status,
                    "Voice error: GEMINI_API_KEY missing"
                )
                return

            if not self.audio_ready:

                self.root.after(
                    0,
                    self.set_status,
                    "Voice error: Audio device unavailable"
                )
                return

            self.root.after(
                0,
                self.set_status,
                "Generating voice..."
            )

            response = self.gemini_client.interactions.create(
                model="gemini-3.8-flash-tts",
                input=[{
                    "type": "user_input",
                    "content": [{
                        "type": "text",
                        "text": text,
                        "annotations": [{
                            "type": "speech_metadata",
                            "style": (
                                "Speak naturally and clearly. "
                                "Use accurate English and Hindi pronunciation. "
                                "Keep Hinglish conversational and easy to understand."
                            )
                        }]
                    }]
                }],
                response_format={"type": "audio"},
                generation_config={
                    "speech_config": [
                        {"voice": "Fenrir"}
                    ]
                }
            )

            if stop_event.is_set():
                return

            audio_data = base64.b64decode(
                response.output_audio.data
            )

            with tempfile.NamedTemporaryFile(
                suffix=".wav",
                delete=False
            ) as audio_file:

                audio_file.write(audio_data)
                audio_path = audio_file.name

            if stop_event.is_set():
                return

            with self.speech_lock:

                if stop_event.is_set():
                    return

                pygame.mixer.music.load(audio_path)
                pygame.mixer.music.play()

            self.root.after(
                0,
                self.set_status,
                "Speaking..."
            )

            while pygame.mixer.music.get_busy():

                if stop_event.is_set():
                    break

                stop_event.wait(0.1)

        except Exception as exc:

            if not stop_event.is_set():

                error = str(exc)[:180]

                self.root.after(
                    0,
                    self.set_status,
                    "Gemini voice error: " + error
                )

        finally:

            try:

                with self.speech_lock:

                    if (
                        self.speech_stop_event is stop_event
                        and pygame.mixer.get_init()
                    ):
                        pygame.mixer.music.stop()
                        pygame.mixer.music.unload()

            except Exception:
                pass

            if audio_path:

                try:
                    if os.path.exists(audio_path):
                        os.remove(audio_path)
                except OSError:
                    pass

    def stop_speech(self):

        if hasattr(self, "speech_stop_event"):
            self.speech_stop_event.set()

        if not hasattr(self, "speech_lock"):
            return

        with self.speech_lock:

            try:

                if pygame.mixer.get_init():

                    pygame.mixer.music.stop()
                    pygame.mixer.music.unload()

            except Exception:
                pass

    def replay_answer(self):

        if not self.last_spoken_answer:

            self.set_status("No answer to replay yet")
            return

        if not self.voice_output_var.get():

            self.voice_output_var.set(True)

        self.start_speaking(
            self.last_spoken_answer
        )

    # ======================================
    # CLEAR CHAT
    # ======================================

    def clear_chat(self):

        if self.busy:
            return

        self.history.clear()
        self.selected_image = None
        self.display_messages.clear()

        self._redraw_chat()

        self.add_message(
            "Agent Rampage",
            "Chat cleared. What would you like to ask?"
        )

        self.set_status("Ready")


# ==========================================
# START APPLICATION
# ==========================================

if __name__ == "__main__":

    root = tk.Tk()

    image_path = resource_path(
        "Agent_Rampage_Background.png"
    )

    if os.path.exists(image_path):

        try:
            root.wallpaper_source = (
                Image.open(image_path).convert("RGB")
            )

        except Exception as exc:

            root.wallpaper_source = None
            print("Wallpaper loading error:", exc)

    else:

        root.wallpaper_source = None

    app = AgentRampage(root)

    def close_application():

        app.stop_speech()

        try:
            pygame.mixer.quit()
        except Exception:
            pass

        root.destroy()

    root.protocol(
        "WM_DELETE_WINDOW",
        close_application
    )

    root.mainloop()