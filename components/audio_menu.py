# components/audio_menu.py
from customtkinter import *
from CTkXYFrame.CTkXYFrame.ctk_xyframe import *
from components.utils import createButton, lockItem, unlockItem
from components.error_handler import global_error_handler, show_error_popup
from components.constants import LOCK_ICON, UNLOCK_ICON, CLEAR_ICON
from components.salt_utils import format_correction_for_convention_box
from components.processing import TranscriptionJob, formatMediaProgress
from audio import AudioManager
from grammar import GrammarChecker
from export import Exporter
import addConventions
import threading
import queue
import traceback
import re
import matplotlib
matplotlib.use('TkAgg')  # Make sure to set this before importing pyplot
import matplotlib.pyplot as plt
import os
import sys
import tkinter as tk
import customtkinter as ctk 
from PIL import Image, ImageDraw, ImageOps
from tkinter import filedialog, END
from tkinter import IntVar
from components.constants import (
    DEFAULT_FONT_SIZE,
    LARGE_FONT_SIZE,
    BUTTON_FONT_SIZE,
    LABEL_FONT_SIZE,
    TEXTBOX_FONT_SIZE,
    TEXTBOX_FONT_FAMILY,
)

SPEAKER_COLORS = {
    "Speaker 1": "#029CFF",  # Light Blue
    "Speaker 2": "#FF5733",  # Light Red
    "C": "#029CFF",
    "E": "#FF5733"
}


def createPlaybackIcon(name, light_color, dark_color):
    """Create a crisp, theme-aware media icon for the playback controls."""
    def draw(color):
        image = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        pen = ImageDraw.Draw(image)
        if name == "restart":
            pen.arc((17, 17, 79, 79), start=42, end=320, fill=color, width=8)
            pen.polygon(((70, 15), (84, 23), (69, 32)), fill=color)
        elif name == "rewind":
            pen.polygon(((47, 20), (47, 76), (18, 48)), fill=color)
            pen.polygon(((80, 20), (80, 76), (51, 48)), fill=color)
        elif name == "play":
            pen.polygon(((32, 20), (76, 48), (32, 76)), fill=color)
        elif name == "pause":
            pen.rounded_rectangle((27, 20, 43, 76), radius=4, fill=color)
            pen.rounded_rectangle((53, 20, 69, 76), radius=4, fill=color)
        elif name == "forward":
            pen.polygon(((16, 20), (16, 76), (45, 48)), fill=color)
            pen.polygon(((49, 20), (49, 76), (78, 48)), fill=color)
        return ImageOps.mirror(image) if name == "restart" else image

    return CTkImage(
        light_image=draw(light_color),
        dark_image=draw(dark_color),
        size=(26, 26),
    )


def plotAudio(time, signal):
    '''Plots the waveform of audio in a popup window without freezing the GUI.'''
    fig, ax = plt.subplots()
    ax.plot(time, signal)
    ax.set_title("Audio Wave")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Amplitude")
    fig.canvas.manager.set_window_title("Audio Waveform")
    plt.tight_layout()
    fig.show()  # Opens the plot in a new window non-blockingly

class audioMenu(CTkFrame):
    @global_error_handler
    def __init__(self, master):
        super().__init__(master)
        #making the columns expandable 
        for col in range(6):
            self.grid_columnconfigure(col, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=0)
        self.grid_rowconfigure(2, weight=0)
        self.grid_rowconfigure(3, weight=1) #should allow ttextbox to mamximize
        self.grid_rowconfigure(4, weight=0)
        self.grid_rowconfigure(5, weight=0)
        #self.configure(width=master.WIDTH * .8)
        #self.configure(height=master.HEIGHT)
        #commented out fro now to make sure it resizes cleanly 

        # Create a unique AudioManager instance for this session
        self.audio = AudioManager(master)
        self.grammar = GrammarChecker()
        self.exporter = Exporter()

        # Add attributes to store graph data for this session
        self.graph_time = None
        self.graph_signal = None

        # ROW 0: Frame for Audio Upload/Record buttons
        self.audioInputFrame = CTkFrame(self, height=80)
        self.audioInputFrame.grid(row=0, column=0, columnspan=2, padx=10, pady=10, sticky=N + E + W)

        # Textbox for File Name Display & Editing
        self.fileNameEntry = CTkEntry(self.audioInputFrame, placeholder_text="Enter file name here", font=("Arial", LABEL_FONT_SIZE))
        self.fileNameEntry.grid(row=0, column=0, columnspan=2, padx=10, pady=10, sticky=N + E + W)

        self.uploadButton = createButton(self.audioInputFrame, "Upload", 1, 0, self.uploadAudio, height=80,
                                      font=("Arial", BUTTON_FONT_SIZE), lock=False)
        self.recordButton = createButton(self.audioInputFrame, "Record", 1, 1, self.recordAudio, height=80,
                                      font=("Arial", BUTTON_FONT_SIZE), lock=False)

        # Configure audio input frame columns
        self.audioInputFrame.grid_columnconfigure(0, weight=1)
        self.audioInputFrame.grid_columnconfigure(1, weight=1)

        # ROW 1: Playback Controls in a Frame
        self.playbackFrame = CTkFrame(self, height=125, width=320)
        self.playbackFrame.grid(row=1, column=0, columnspan=2, padx=10, pady=10, sticky = "ew")
        self.playbackFrame.grid_propagate(False)  # Prevent frame from shrinking

        self._restart_icon = createPlaybackIcon("restart", "#344054", "#E5E7EB")
        self._rewind_icon = createPlaybackIcon("rewind", "#344054", "#E5E7EB")
        self._play_icon = createPlaybackIcon("play", "#FFFFFF", "#FFFFFF")
        self._pause_icon = createPlaybackIcon("pause", "#FFFFFF", "#FFFFFF")
        self._forward_icon = createPlaybackIcon("forward", "#344054", "#E5E7EB")
        self.backwardButton = createButton(self.playbackFrame, "", 0, 1, self.backwardAudio,
                                          height=52, width=52, padx=2)
        self.playPauseButton = createButton(self.playbackFrame, "", 0, 2, self.togglePlayPause,
                                           height=52, width=52, padx=2)
        self.forwardButton = createButton(self.playbackFrame, "", 0, 3, self.forwardAudio,
                                            height=52, width=52, padx=2)
        self.restartButton = createButton(self.playbackFrame, "", 0, 4, self.restartAudio,
                                          height=52, width=52, padx=2)
        # Keep icon controls at their requested size instead of stretching to fill
        # the playback grid cells. This also keeps Play/Pause visually centered.
        for button in (self.backwardButton, self.playPauseButton,
                       self.forwardButton, self.restartButton):
            button.grid_configure(sticky="")
        self.playPauseButton.grid_configure(row=0, column=2, columnspan=1, sticky="")
        for button, icon in (
            (self.restartButton, self._restart_icon),
            (self.backwardButton, self._rewind_icon),
            (self.forwardButton, self._forward_icon),
        ):
            button.configure(
                image=icon,
                fg_color="transparent",
                hover_color=("#E8EDF5", "#303A4B"),
                corner_radius=26,
                border_width=0,
            )
        self.playPauseButton.configure(
            image=self._play_icon,
            width=48,
            height=48,
            fg_color=("#2563EB", "#3B82F6"),
            hover_color=("#1D4ED8", "#2563EB"),
            corner_radius=24,
            border_width=0,
        )
        # Configure playback frame columns
        for column in range(5):
            self.playbackFrame.grid_columnconfigure(column, weight=1)

        # Timestamp Labels (Start Time, Current Time, End Time)
        time_font = ("Arial", max(LABEL_FONT_SIZE - 3, 12))
        self.currentTimeLabel = CTkLabel(self.playbackFrame, text="00:00", font=time_font)
        self.currentTimeLabel.grid(row=2, column=1, columnspan=3, padx=5)

        self.endTimeLabel = CTkLabel(self.playbackFrame, text="--:--", font=time_font)
        self.endTimeLabel.grid(row=2, column=4, padx=(5, 16), sticky="e")

        self.timelineSlider = CTkSlider(self.playbackFrame, from_=0, to=100, command=self.scrubAudio)
        self.timelineSlider.grid(row=1, column=0, columnspan=5, padx=10, pady=(5,0), sticky="ew")
        self.timelineSlider.configure(state="disabled")

        # ROW 2: Transcribe (and progress bar)
        self.transcribeButton = createButton(self, "Transcribe", 2, 0, self.toggleTranscription, 10, 10, 2, 2, 200, 125,
                                          font=("Arial", 44))

        # ROW 4: Labelling Transcription buttons
        self.labelSpeakersButton = createButton(self, "Label Speakers", 4, 0, self.labelSpeakers, lock=True)
        self.applyAliasesButton = createButton(self, "Apply Aliases", 4, 1, self.customizeSpeakerAliases)

        self.speaker_aliases = {"Speaker 1": "C", "Speaker 2": "E"}
        self.prev_alias_1 = ""
        self.prev_alias_2 = ""

        # ROW 5: Export, Grammar, and correction boxes.
        self.downloadAudioButton = createButton(self, "Download Audio", 5, 0, self.downloadRecordedAudio)
        self.exportButton = createButton(self, "Export to Word", 5, 1, self.exportToWord)

        self.grammarButton = createButton(self, "Grammar Check", 5, 2, self.toggleGrammarCheck)
        self.morphemesButton = createButton(self, "Add Morphemes", 5, 3, self.inflectionalMorphemes)
        self.submitGrammarButton = createButton(self, "Submit", 5, 5, self.applyCorrection)

        self.correctionEntryBox = CTkTextbox(
            self,
            height=60,
            font=(TEXTBOX_FONT_FAMILY, TEXTBOX_FONT_SIZE),
            wrap="word",
        )
        self.correctionEntryBox.grid(row=5, column=4, padx=10, sticky=E + W)
        lockItem(self.correctionEntryBox)

        # Transcription Box Control and Frame
        self.transcriptionBoxFrame = CTkFrame(self)
        self.transcriptionBoxFrame.grid(row=0, column=2, rowspan=5, columnspan=2, padx=10, pady=10, sticky=N+E+S+W)
        self.transcriptionBoxFrame.grid_rowconfigure(1, weight=1) 
        self.transcriptionBoxFrame.grid_columnconfigure(0, weight=1)
        self.transcriptionBoxLabel = CTkLabel(self.transcriptionBoxFrame, height=10, text="Transcription Box", font=("Arial", LARGE_FONT_SIZE))
        self.transcriptionBoxLabel.grid(row=0, column=0, padx=5)
        self.transcriptionBoxLockButton = createButton(master=self.transcriptionBoxFrame, text='', row=0, column=1, 
                                                     command=self.toggleTranscriptionBox, height=10, width=10, lock=False)
        self.transcriptionBoxLockButton.configure(image=LOCK_ICON, width=30, height=30)
        self.transcriptionBoxClearButton = createButton(master=self.transcriptionBoxFrame, text='Clear Box?', row=0, column=2, 
                                                      command=self.clearTranscriptionBox, height=10, width=10, lock=False)
        self.transcriptionBoxClearButton.configure(image=CLEAR_ICON, width=30, height=30)

        self.transcriptionBox = CTkTextbox(
            self.transcriptionBoxFrame,
            width=350,
            font=(TEXTBOX_FONT_FAMILY, TEXTBOX_FONT_SIZE),
            wrap="word",
        )
        self.transcriptionBox.grid(row=1, column=0, columnspan=3, padx=10, pady=10, sticky=N + E + S + W)
        self.transcriptionBox.insert("0.0", text="Text will generate here")
        self.transcriptionBox.bind("<Button-1>", self.on_transcription_click)
        lockItem(self.transcriptionBox)

        # Conventions Box Control and Frame
        self.conventionBoxFrame = CTkFrame(self)
        self.conventionBoxFrame.grid(row=0, column=4, rowspan=5, columnspan=2, padx=10, pady=10, sticky=N + E + S + W)
        self.conventionBoxFrame.grid_rowconfigure(1, weight=1)
        self.conventionBoxFrame.grid_columnconfigure(0, weight=1)
        self.conventionBoxLabel = CTkLabel(self.conventionBoxFrame, height=10, text="Convention Box", font=("Arial", LARGE_FONT_SIZE))
        self.conventionBoxLabel.grid(row=0, column=0, padx=5)

        self.conventionBoxLockButton = createButton(master=self.conventionBoxFrame, text='', row=0, column=1, 
                                                  command=self.toggleGrammarBox, height=10, width=10, lock=False)
        self.conventionBoxLockButton.configure(image=LOCK_ICON, width=30, height=30)
        self.conventionBoxClearButton = createButton(master=self.conventionBoxFrame, text='Clear Box?', row=0, column=2, 
                                                   command=self.clearGrammarBox, height=10, width=10, lock=False)
        self.conventionBoxClearButton.configure(image=CLEAR_ICON, width=30, height=30)
        self.conventionBox = CTkTextbox(
            self.conventionBoxFrame,
            width=350,
            font=(TEXTBOX_FONT_FAMILY, TEXTBOX_FONT_SIZE),
            wrap="word",
        )
        self.conventionBox.grid(row=1, column=0, columnspan=3, padx=10, pady=10, sticky=N + E + S + W)
        self.conventionBox.insert("0.0", text="Text will generate here")
        lockItem(self.conventionBox)

        # Progress bar and status text, shown under the Transcribe button while processing
        self.progressFrame = CTkFrame(self, fg_color="transparent")
        self.progressCanvas = tk.Canvas(self.progressFrame, width=225, height=20, bg="white", highlightthickness=0)
        self.progressCanvas.pack(pady=(0, 4))
        self.progressLabel = CTkLabel(self.progressFrame, text="", font=("Arial", max(LABEL_FONT_SIZE - 3, 12)))
        self.progressLabel.pack()
        self.mediaTimeLabel = CTkLabel(self.progressFrame, text="", font=self.progressLabel.cget("font"))
        self._hideProgressId = None
        self._animateId = None

        self.running = False  # Flag to control animation
        self.stripe_offset = 0  # Offset to move stripes
        self.progress = 0  # Current progress percentage

        self.grammarCheckPerformed = False
        self.current_position = 0
        self.playback_thread = None
        self.is_playing = False
        self.is_paused = False
        self.audio_length = 0
        self.last_scrub_time = 0
        self.lock = threading.Lock()
        self._playback_update_id = None

        self.labelSpeakersOpen = False
        self.applyAliasesOpen = False

        # Long-running work (transcription or grammar check). Only one runs at a time.
        self.processing = None
        self._processingMessages = None
        self._processingCancel = None
        self._transcriptionJob = None
        self._pollId = None
        self._lockedForProcessing = []
        self._grammarRun = None
        self._grammarContinuation = False
        # Normalizing can't be interrupted and rewrites the audio file, so a cancel waits for it
        self._prepareThread = None
        self._cancelling = False
        self._lockedForPreparation = []

    @global_error_handler
    def uploadAudio(self):
        '''Upload user's audio file'''
        filename = filedialog.askopenfilename()
        if not filename:
            return
        try:
            self.audio.upload(filename)
            self.fileNameEntry.delete(0, END)
            self.fileNameEntry.insert(0, os.path.basename(filename))
            self._setAudioLoaded(self.audio.duration)
            unlockItem(self.transcribeButton)
            unlockItem(self.downloadAudioButton)
            unlockItem(self.master.showGraphButton)
            lockItem(self.uploadButton)
            lockItem(self.recordButton)
        except Exception as exc:
            show_error_popup(self.master, f"Audio upload failed: {exc}")

    def _setAudioLoaded(self, duration):
        self.audioLength = float(duration)
        self.current_position = 0.0
        self.timelineSlider.configure(from_=0, to=max(self.audioLength, 0.1), state="normal")
        self.timelineSlider.set(0)
        self.updateCurrentTime(0)
        self.updateEndTime(self.audioLength)
        for button in (self.restartButton, self.backwardButton,
                       self.playPauseButton, self.forwardButton):
            unlockItem(button)

    @global_error_handler
    def recordAudio(self):
        '''Record a custom audio file'''
        if self.recordButton.cget("text") == "Record":
            self.recordButton.configure(text="Stop")
            try:
                self.audio.record()
            except Exception as exc:
                self.recordButton.configure(text="Record")
                show_error_popup(self.master, f"Audio recording failed: {exc}")
        else:
            self.recordButton.configure(text="Record")
            try:
                self.audio.stop()
                self.fileNameEntry.delete(0, END)
                self.fileNameEntry.insert(0, "Recording")
                self._setAudioLoaded(self.audio.duration)
                unlockItem(self.transcribeButton)
                unlockItem(self.downloadAudioButton)
                unlockItem(self.master.showGraphButton)
                lockItem(self.uploadButton)
                lockItem(self.recordButton)
            except Exception as exc:
                show_error_popup(self.master, f"Could not finish recording: {exc}")

    # All the audioMenu methods from the original GUI.py would follow here
    # (apply_labels, on_transcription_click, color_code_transcription, etc.)
    # Each method should be decorated with @global_error_handler

    @global_error_handler
    def apply_labels(self, speaker):
        """Applies speaker labels with color coding."""
        current_text = self.getTranscriptionText()
        current_segments = current_text.split('\n')
        
        for var, idx in self.segment_selections:
            if var.get() and not current_segments[idx].startswith(f"{speaker} "):
                current_segments[idx] = f"{speaker} {current_segments[idx]}"
                var.set(0)

        new_transcription_text = "\n".join(current_segments)
        self.transcriptionBox.delete("0.0", "end")
        self.transcriptionBox.insert("0.0", new_transcription_text)
        self.color_code_transcription()
        unlockItem(self.applyAliasesButton)

    @global_error_handler
    def on_transcription_click(self, event):
        index = self.transcriptionBox.index(f"@{event.x},{event.y}")
        line_num = index.split('.')[0]
        line_start = f"{line_num}.0"
        line_end = f"{line_num}.end"
        line_text = self.transcriptionBox.get(line_start, line_end).strip()
        
        match = re.match(r'\[(\d+:\d+)\]', line_text)
        if match:
            timestamp_str = match.group(1)
            minutes, seconds = map(int, timestamp_str.split(':'))
            total_seconds = minutes * 60 + seconds
            
            if not self.audio.filePath:
                return
            
            was_playing = self.is_playing and not self.is_paused
            if was_playing:
                self.pauseAudio()
            
            self.current_position = total_seconds
            self.audio.seek(total_seconds)
            self.timelineSlider.set(total_seconds)
            self.updateCurrentTime(total_seconds)
            
            if was_playing:
                self.playAudio()

    @global_error_handler
    def color_code_transcription(self):
        self.transcriptionBox.tag_config("Speaker 1", foreground=SPEAKER_COLORS["Speaker 1"])
        self.transcriptionBox.tag_config("Speaker 2", foreground=SPEAKER_COLORS["Speaker 2"])

        for speaker, alias in self.speaker_aliases.items():
            self.transcriptionBox.tag_config(alias, foreground=SPEAKER_COLORS[speaker])

        self.transcriptionBox.tag_remove("Speaker 1", "1.0", "end")
        self.transcriptionBox.tag_remove("Speaker 2", "1.0", "end")

        for speaker, alias in self.speaker_aliases.items():
            start_idx = "1.0"
            while True:
                start_idx = self.transcriptionBox.search(f"{alias} ", start_idx, stopindex="end", exact=True, nocase=False)
                if not start_idx:
                    break
                end_idx = self.transcriptionBox.index(f"{start_idx} lineend")
                self.transcriptionBox.tag_add(alias, start_idx, end_idx)
                start_idx = self.transcriptionBox.index(f"{start_idx} + 1 line")

        transcription_text = self.getTranscriptionText()
        self.transcriptionBox.mark_set("range_start", "1.0")
        
        for speaker in SPEAKER_COLORS.keys():
            start_idx = "1.0"
            while True:
                start_idx = self.transcriptionBox.search(f"{speaker} ", start_idx, stopindex="end", exact=True, nocase=False)
                if not start_idx:
                    break
                end_idx = self.transcriptionBox.index(f"{start_idx} lineend")
                self.transcriptionBox.tag_add(speaker, start_idx, end_idx)
                start_idx = self.transcriptionBox.index(f"{start_idx} + 1 line")

    @global_error_handler
    def togglePlayPause(self):
        if self.is_playing and not self.is_paused:
            self.pauseAudio()
        else:
            self.playAudio()
        self.updateButtonState()

    @global_error_handler
    def playAudio(self):
        if not self.audio.has_audio:
            return

        if self.playback_thread and self.playback_thread.is_alive():
            with self.audio.lock:
                if self.audio.playing and self.audio.paused:
                    self.audio.paused = False
                elif not self.audio.playing:
                    self.master.after(50, self.playAudio)
                    return
                else:
                    return
        else:
            self.playback_thread = threading.Thread(
                target=self.audio.play,
                daemon=True,
                kwargs={
                    "startPosition": self.current_position,
                    "on_error": self._handlePlaybackError,
                },
            )
            self.playback_thread.start()

        self.is_playing = True
        self.is_paused = False
        self.updateButtonState()
        if self._playback_update_id is None:
            self.updatePlayback()

    def _handlePlaybackError(self, error):
        self.is_playing = False
        self.is_paused = False
        self.current_position = self.audio.get_current_position()
        self.updateButtonState()
        show_error_popup(self.master, f"Audio playback failed: {error}")

    @global_error_handler
    def pauseAudio(self):
        with self.audio.lock:
            self.audio.paused = True
        self.is_playing = False
        self.is_paused = True
        if self._playback_update_id is not None:
            self.master.after_cancel(self._playback_update_id)
            self._playback_update_id = None
        self.updateButtonState()

    @global_error_handler
    def restartAudio(self):
        if not self.audio.has_audio:
            return
        self.current_position = self.audio.seek(0)
        self.timelineSlider.set(0)
        self.updateCurrentTime(0)

    @global_error_handler
    def updateEndTime(self, duration):
        mins, secs = divmod(int(duration), 60)
        self.endTimeLabel.configure(text=f"{mins:02}:{secs:02}")

    @global_error_handler
    def updateCurrentTime(self, position):
        mins, secs = divmod(int(position), 60)
        self.currentTimeLabel.configure(text=f"{mins:02}:{secs:02}")

    @global_error_handler
    def forwardAudio(self):
        if not self.audio.has_audio:
            return
        new_position = self.audio.seek(self.current_position + 5)
        self.current_position = new_position
        self.timelineSlider.set(new_position)
        self.updateCurrentTime(new_position)

    @global_error_handler
    def backwardAudio(self):
        if not self.audio.has_audio:
            return
        new_position = self.audio.seek(self.current_position - 5)
        self.current_position = new_position
        self.timelineSlider.set(new_position)
        self.updateCurrentTime(new_position)

    @global_error_handler
    def updatePlayback(self):
        self._playback_update_id = None
        if self.is_playing and self.audio.playing and not self.is_paused:
            self.current_position = self.audio.get_current_position()
            self.timelineSlider.set(self.current_position)
            self.updateCurrentTime(self.current_position)
            self._playback_update_id = self.master.after(50, self.updatePlayback)
        elif self.is_playing and self.playback_thread and self.playback_thread.is_alive():
            self._playback_update_id = self.master.after(50, self.updatePlayback)
        elif self.is_playing:
            self.is_playing = False
            self.is_paused = False
            self.current_position = self.audio.get_current_position()
            self.timelineSlider.set(self.current_position)
            self.updateCurrentTime(self.current_position)
            self.updateButtonState()
        elif self.audio.has_audio:
            self.timelineSlider.set(self.current_position)

    @global_error_handler
    def updateButtonState(self):
        if self.is_playing and not self.is_paused:
            self.playPauseButton.configure(image=self._pause_icon)
        else:
            self.playPauseButton.configure(image=self._play_icon)

    @global_error_handler
    def scrubAudio(self, value):
        if not self.audio.has_audio:
            return
        self.current_position = self.audio.seek(float(value))
        self.updateCurrentTime(self.current_position)

    @global_error_handler
    def startProgressBar(self, status=""):
        """Starts the animated gradient striped progress bar with better spacing."""
        if self._hideProgressId is not None:
            self.after_cancel(self._hideProgressId)
            self._hideProgressId = None
        self.transcribeButton.grid(row=2, column=0, rowspan=1, columnspan=2)
        self.transcribeButton.configure(height=100)  # Keep button visible
        self.mediaTimeLabel.pack_forget()
        self.progressFrame.grid(row=3, column=0, columnspan=2, padx=10, pady=10, sticky=N)
        self.progressLabel.configure(text=status)
        self.progress = 0
        self.running = True
        if self._animateId is None:
            self.animate_striped_progress()


    def animate_striped_progress(self):
        """Creates a moving striped gradient effect on the progress bar."""
        self._animateId = None
        if not self.running:
            return  # Stop animation if needed

        self.progressCanvas.delete("all")  # Clear previous frame

        stripe_width = 20  # Width of each stripe
        self.stripe_offset = (self.stripe_offset + 3) % stripe_width  # Move stripes

        # Define two gradient shades of blue
        color1 = "#1E90FF"  # Lighter blue
        color2 = "#104E8B"  # Darker blue

        # Draw diagonal stripes
        for i in range(-stripe_width, 225, stripe_width):
            x1 = i + self.stripe_offset
            x2 = x1 + stripe_width
            self.progressCanvas.create_polygon(
                x1, 0, x2, 0, x2 - 10, 20, x1 - 10, 20,
                fill=color1 if (i // stripe_width) % 2 == 0 else color2, outline=""
            )

        # Draw a progress overlay
        self.progressCanvas.create_rectangle(0, 0, 225 * self.progress, 20, fill="blue", outline="")

        self._animateId = self.progressCanvas.after(50, self.animate_striped_progress)  # Schedule next frame

    @global_error_handler
    def update_progress_bar(self, progress, status=None):
        """Fills the bar to the given fraction; switches to a solid fill at 100%."""
        self.progress = max(self.progress, min(progress, 1.0))  # never move backwards
        if status is not None:
            self.progressLabel.configure(text=status)

        if progress >= 1.0:  # If fully completed, stop animation
            self.running = False
            self.progressCanvas.delete("all")
            self.progressCanvas.create_rectangle(0, 0, 225, 20, fill="blue", outline="")

    @global_error_handler
    def stopProgressBar(self, status="Done", completed=True):
        """Shows the final state briefly, then hides the progress bar."""
        if completed:
            self.update_progress_bar(1.0, status)
        else:
            self.running = False
            self.mediaTimeLabel.pack_forget()
            self.progressLabel.configure(text=status)
        # Hide after a short delay without freezing the window
        self._hideProgressId = self.after(1500 if not completed else 500, self._hideProgressBar)

    def _hideProgressBar(self):
        self._hideProgressId = None
        self.progressFrame.grid_remove()
        self.transcribeButton.configure(height=200)  # Reset button size
        self.transcribeButton.grid(row=2, column=0, rowspan=2, columnspan=2)

    def _processingButton(self, kind):
        """The button that starts this kind of work, and its normal label. It becomes Cancel while running."""
        if kind == "transcription":
            return self.transcribeButton, "Transcribe"
        return self.grammarButton, "Grammar Check"

    def _beginProcessing(self, kind, status):
        """Locks conflicting controls so the same work can't be started twice."""
        self.processing = kind
        self._processingMessages = queue.Queue()
        self._processingCancel = threading.Event()
        cancelButton, _ = self._processingButton(kind)
        cancelButton.configure(text="Cancel")
        # Everything that would clash with the running work, except its own Cancel button
        widgets = [widget for widget in (
            self.uploadButton, self.recordButton, self.transcribeButton, self.labelSpeakersButton,
            self.applyAliasesButton, self.downloadAudioButton, self.exportButton, self.grammarButton,
            self.morphemesButton, self.submitGrammarButton, self.transcriptionBoxClearButton,
            self.conventionBoxClearButton) if widget is not cancelButton]
        if kind == "grammar":
            widgets.append(self.correctionEntryBox)
        self._lockedForProcessing = [(widget, widget.cget("state")) for widget in widgets]
        for widget in widgets:
            lockItem(widget)
        self.startProgressBar(status)
        self._pollId = self.after(100, self._pollProcessing)

    def _endProcessing(self):
        """Puts every control back the way it was before the work started."""
        cancelButton, label = self._processingButton(self.processing)
        cancelButton.configure(text=label)
        unlockItem(cancelButton)
        self.processing = None
        self._processingMessages = None
        self._transcriptionJob = None
        self._prepareThread = None
        self._cancelling = False
        self._releasePreparationLocks()
        if self._pollId is not None:
            self.after_cancel(self._pollId)
            self._pollId = None
        for widget, state in self._lockedForProcessing:
            widget.configure(state=state)
        self._lockedForProcessing = []

    def _pollProcessing(self):
        """Runs on the GUI thread and applies messages from the background work."""
        self._pollId = None
        if self.processing is None:
            return
        try:
            self._applyProcessingMessages()
        except Exception as error:
            # Never leave the controls locked because the GUI side failed
            if self.processing is None:
                print(traceback.format_exc())
                show_error_popup(self.master, f"Something went wrong after processing finished: {error}")
            else:
                self._failProcessing(f"Something went wrong while processing: {error}", traceback.format_exc())

    def _applyProcessingMessages(self):
        if self._cancelling:
            # Waiting for audio preparation to end before giving the controls back
            if self._prepareThread is None or not self._prepareThread.is_alive():
                self._finishCancel()
            else:
                self._pollId = self.after(100, self._pollProcessing)
            return
        messages = []
        try:
            while True:
                messages.append(self._processingMessages.get_nowait())
        except queue.Empty:
            pass
        if self._transcriptionJob is not None:
            messages += self._transcriptionJob.poll()
        if self.processing == "grammar":
            fraction = self._grammarRun.getProgress()
            self.update_progress_bar(min(fraction, 0.99), f"Checking grammar... {int(fraction * 100)}%")

        for message in messages:
            kind = message[0]
            if kind == "prepared":
                self._releasePreparationLocks()
                self._startTranscriptionJob(message[1])
            elif kind == "progress":
                stage, fraction = message[1], message[2]
                self.update_progress_bar(min(fraction, 0.99), f"{stage}... {int(fraction * 100)}%")
            elif kind == "media_progress" and self.audio.duration > 0:
                self.mediaTimeLabel.configure(text=formatMediaProgress(message[1], self.audio.duration))
                self.mediaTimeLabel.pack()
            elif kind == "done":
                self._finishProcessing(message[1])
                return
            elif kind == "error":
                self._failProcessing(message[1], message[2])
                return
        self._pollId = self.after(100, self._pollProcessing)

    @global_error_handler
    def cancelProcessing(self):
        """Stops whatever is running. The audio and transcript are left as they were."""
        if self.processing is None or self._cancelling:
            return
        self._processingCancel.set()
        if self._transcriptionJob is not None:
            self._transcriptionJob.cancel()
        if self._prepareThread is not None and self._prepareThread.is_alive():
            # Normalization is still rewriting the audio file and can't be interrupted. Keep every
            # control locked until it ends so nothing can load or play audio underneath it.
            self._cancelling = True
            cancelButton, _ = self._processingButton(self.processing)
            cancelButton.configure(text="Cancelling...")
            lockItem(cancelButton)
            self.progressLabel.configure(text="Cancelling... finishing audio preparation")
            return
        self._finishCancel()

    def _finishCancel(self):
        kind = self.processing
        continuation = self._grammarContinuation
        self._endProcessing()
        if kind == "grammar" and continuation:
            self._resetGrammarStep()
        self.stopProgressBar("Transcription cancelled" if kind == "transcription" else "Grammar check cancelled",
                             completed=False)

    def _lockForPreparation(self):
        """Playback reads the audio file that normalization replaces, so pause access to it."""
        widgets = (self.restartButton, self.backwardButton, self.playPauseButton, self.forwardButton,
                   self.timelineSlider)
        self._lockedForPreparation = [(widget, widget.cget("state")) for widget in widgets]
        for widget in widgets:
            lockItem(widget)

    def _releasePreparationLocks(self):
        for widget, state in self._lockedForPreparation:
            widget.configure(state=state)
        self._lockedForPreparation = []

    def _failProcessing(self, message, details):
        kind = self.processing
        continuation = self._grammarContinuation
        print(details)
        self._endProcessing()
        if kind == "grammar" and continuation:
            self._resetGrammarStep()
        self.stopProgressBar("Transcription failed" if kind == "transcription" else "Grammar check failed",
                             completed=False)
        retry = self.startTranscription if kind == "transcription" else self.grammarCheckThread
        show_error_popup(self.master, message, retry=retry)

    def _finishProcessing(self, result):
        kind = self.processing
        self._endProcessing()
        if kind == "transcription":
            self._onTranscriptionDone(result)
        else:
            self._onGrammarCheckDone(result)

    def get_color_for_label(self, label):
        # direct match first
        if label in SPEAKER_COLORS:
            return SPEAKER_COLORS[label]

        # if label is an alias, find which speaker it maps to and return that speaker color
        for base_speaker, alias in self.speaker_aliases.items():
            if alias == label:
                return SPEAKER_COLORS.get(base_speaker, "#000000")

        # fallback
        return "#000000"

    @global_error_handler
    def labelSpeakers(self):
        if self.labelSpeakersOpen:
            return
        self.labelSpeakersOpen = True

        popup = CTkToplevel(self)
        popup.title("Label Speakers")
        popup.geometry("600x400")
        popup.attributes("-topmost", True)

        scrollable_frame = CTkScrollableFrame(popup)
        scrollable_frame.pack(fill='both', expand=True)

        initial_segments = self.getTranscriptionText().split('\n')
        self.segment_selections = []

        for idx, segment in enumerate(initial_segments):
            if segment.strip():
                var = IntVar()
                
                segment_frame = CTkFrame(scrollable_frame)
                segment_frame.pack(fill='x', padx=5, pady=2)
                
                speaker_match = re.match(r'^(\[?\d+:\d+\]?)?\s*(Speaker \d+)', segment)
                if speaker_match:
                    speaker = speaker_match.group(2)
                    color = SPEAKER_COLORS.get(speaker, "#FFFFFF") 
                    segment_label = CTkLabel(segment_frame, text=segment, text_color=color, anchor='w') 
                else:
                    segment_label = CTkLabel(segment_frame, text=segment, anchor='w') 
                
                chk = CTkCheckBox(segment_frame, text="", variable=var, width=20)
                chk.pack(side='left', padx=(0, 5))
                segment_label.pack(side='left', fill='x', expand=True, anchor='w')  
                
                self.segment_selections.append((var, idx))

        def apply_labels(speaker):
            current_text = self.getTranscriptionText()
            current_segments = current_text.split('\n')
            color = self.get_color_for_label(speaker)
            speaker1_alias = self.speaker_aliases.get("Speaker 1", "C")
            speaker2_alias = self.speaker_aliases.get("Speaker 2", "E")
            other = ""
            if speaker == speaker1_alias:
                other = speaker2_alias
            else:
                other = speaker1_alias

            for var, idx in self.segment_selections:
                if var.get() and not current_segments[idx].startswith(f"{speaker} "):
                    line = current_segments[idx]
                    match = re.match(r'^\[(\d+:\d+)\]\s*(.*)', line)
                    if match:
                        timestamp = match.group(1)
                        rest = match.group(2)

                        #prevent previous speaker label from being maintained
                        if rest[:len(other) + 1] == other + " ":
                            current_segments[idx] = f"[{timestamp}] {speaker} {rest[1 + len(other):]}"
                        elif rest[:len(speaker) + 1] != speaker + " ":
                            current_segments[idx] = f"[{timestamp}] {speaker} {rest}"
                    else:
                        current_segments[idx] = f"{speaker} {line}"
                    var.set(0)

                    # Update the displayed text with color
                    for widget in scrollable_frame.winfo_children():
                        if isinstance(widget, CTkFrame):
                            for child in widget.winfo_children():
                                if isinstance(child, CTkLabel) and child.cget("text") == line:
                                    child.configure(text=current_segments[idx], text_color=color)

            new_transcription_text = "\n".join(current_segments)
            new_transcription_text = new_transcription_text[:len(new_transcription_text) - 1]
            self.transcriptionBox.configure(state="normal")
            self.transcriptionBox.delete("1.0", "end")
            self.transcriptionBox.insert("1.0", new_transcription_text)
            self.transcriptionBox.configure(state="disabled")
            self.color_code_transcription()

        button_frame = CTkFrame(popup)
        button_frame.pack(pady=10)

        def on_closing():
            popup.destroy()
            self.labelSpeakersOpen = False

        popup.protocol("WM_DELETE_WINDOW", on_closing)

        speaker1_alias = self.speaker_aliases.get("Speaker 1", "C")
        speaker2_alias = self.speaker_aliases.get("Speaker 2", "E")
        CTkButton(button_frame, text=f"Label as {speaker1_alias}", command=lambda: apply_labels(speaker1_alias), fg_color="#029CFF").pack(side="left", padx=10)
        CTkButton(button_frame, text=f"Label as {speaker2_alias}", command=lambda: apply_labels(speaker2_alias), fg_color="#FF5733").pack(side="right", padx=10)

    @global_error_handler
    def customizeSpeakerAliases(self):
        if self.applyAliasesOpen:
            return
        self.applyAliasesOpen = True

        popup = CTkToplevel(self)
        popup.title("Customize Speaker Aliases")
        popup.geometry("400x200")
        popup.minsize(400, 250)
        popup.maxsize(600, 300)
        popup.attributes("-topmost", True)

        def on_closing():
            popup.destroy()
            self.applyAliasesOpen = False
        popup.protocol("WM_DELETE_WINDOW", on_closing)

        speaker1_alias_label = CTkLabel(popup, text="Speaker 1 Alias:")
        speaker1_alias_label.pack(pady=(10, 0))
        speaker1_alias_entry = CTkEntry(popup, fg_color="#029CFF", text_color="white")
        speaker1_alias_entry.pack(pady=(0, 10))

        speaker2_alias_label = CTkLabel(popup, text="Speaker 2 Alias:")
        speaker2_alias_label.pack(pady=(10, 0))
        speaker2_alias_entry = CTkEntry(popup, fg_color="#FF5733", text_color="white")
        speaker2_alias_entry.pack(pady=(0, 20))

        def applyAliases():
            speaker1_alias = speaker1_alias_entry.get().strip()
            speaker2_alias = speaker2_alias_entry.get().strip()

            if speaker1_alias:
                self.speaker_aliases["Speaker 1"] = speaker1_alias
            if speaker2_alias:
                self.speaker_aliases["Speaker 2"] = speaker2_alias

            transcription_text = self.getTranscriptionText()

            # Define all possible previous speaker labels to replace
            label_mapping = {
                "Speaker 1": self.speaker_aliases["Speaker 1"],
                "C": self.speaker_aliases["Speaker 1"],
                "Child": self.speaker_aliases["Speaker 1"],
                "Speaker 2": self.speaker_aliases["Speaker 2"],
                "E": self.speaker_aliases["Speaker 2"],
                "Examiner": self.speaker_aliases["Speaker 2"]
            }

            # Replace all known labels with the current alias
            # pattern = r'(\[\d{2}:\d{2}\]\s*)?(' + "|".join(re.escape(label) for label in label_mapping.keys()) + r'):'
            # transcription_text = re.sub(pattern, lambda m: f"{m.group(1) or ''}{label_mapping[m.group(2)]}:", transcription_text)

            transcription_arr = transcription_text.split("\n")
            transcription_text = ""
            for i in range(len(transcription_arr)):
                match = re.match(r'^\[(\d+:\d+)\]\s*(.*)', transcription_arr[i])
                if match:
                    timestamp = match.group(1)
                    rest = match.group(2)
                    words = rest.split(" ")

                    if " ".join(words[:len(self.prev_alias_1.split(" "))]) == self.prev_alias_1:
                        words[0] = self.speaker_aliases["Speaker 1"].strip()
                        j = 1
                        while j < len(self.prev_alias_1.split(" ")):
                            words.pop(1)
                            j += 1
                    elif " ".join(words[:len(self.prev_alias_2.split(" "))]) == self.prev_alias_2:
                        words[0] = self.speaker_aliases["Speaker 2"].strip()
                        j = 1
                        while j < len(self.prev_alias_2.split(" ")):
                            words.pop(1)
                            j += 1
                    else:
                        for label in label_mapping.keys():
                            if " ".join(words[:len(label.split(" "))]) == label:
                                words[0] = label_mapping[label].strip()
                                j = 1
                                while j < len(label.split(" ")):
                                    words.pop(1)
                                    j += 1
                    rest = " ".join(words)
                    transcription_arr[i] = f"[{timestamp}] {rest}"                             

            transcription_text = "\n".join(transcription_arr)
            transcription_text = transcription_text[:len(transcription_text)-1]

            self.prev_alias_1 = self.speaker_aliases["Speaker 1"]
            self.prev_alias_2 = self.speaker_aliases["Speaker 2"]

            self.transcriptionBox.configure(state="normal")
            self.transcriptionBox.delete("0.0", "end")
            self.transcriptionBox.insert("0.0", transcription_text)
            self.transcriptionBox.configure(state="disabled")
            self.color_code_transcription()
            self.applyAliasesOpen = False
            popup.destroy()

        apply_button = CTkButton(popup, text="Apply Aliases", command=applyAliases)
        apply_button.pack(pady=10)

    @global_error_handler
    def toggleTranscription(self):
        """The Transcribe button turns into Cancel while a transcription is running."""
        if self.processing == "transcription":
            self.cancelProcessing()
        else:
            self.startTranscription()

    @global_error_handler
    def startTranscription(self):
        if self.processing is not None or not self.audio.filePath:
            return  # already running; ignore repeated clicks
        if self.is_playing or self.is_paused:
            self.pauseAudio()
            self.playPauseButton.configure(image=self._play_icon)

        self._beginProcessing("transcription", "Preparing audio...")
        self._lockForPreparation()
        self._prepareThread = threading.Thread(target=self._prepareAudio,
                                               args=(self._processingMessages, self._processingCancel),
                                               daemon=True)
        self._prepareThread.start()

    def _prepareAudio(self, messages, cancel):
        # Runs off the GUI thread; only talks to the GUI through the message queue
        try:
            filename = self.audio.normalizeUploadedFile()
            if not os.path.exists(filename) or os.path.getsize(filename) == 0:
                raise FileNotFoundError(filename)
            if not cancel.is_set():
                messages.put(("prepared", filename))
        except Exception as error:
            if not cancel.is_set():
                messages.put(("error", f"The audio could not be prepared for transcription: {error}. "
                                       "Try uploading or recording it again.", traceback.format_exc()))

    def _startTranscriptionJob(self, filename):
        self.update_progress_bar(0.02, "Starting transcription...")
        self._transcriptionJob = TranscriptionJob(filename)
        self._transcriptionJob.start()

    def _onTranscriptionDone(self, transcribedAudio):
        if not transcribedAudio or not transcribedAudio.strip():
            # Keep whatever was in the box before rather than replacing it with nothing
            self.stopProgressBar("No speech found", completed=False)
            show_error_popup(self.master, "No speech was detected in this recording. "
                                          "Check that the audio has someone talking and retry.",
                             retry=self.startTranscription)
            return
        self._updateTranscriptionBox(transcribedAudio)
        self.stopProgressBar("Transcription complete")

    @global_error_handler
    def _updateTranscriptionBox(self, transcribedAudio):
        self.transcriptionBox.configure(state="normal")
        unlockItem(self.transcriptionBox)
        self.transcriptionBox.delete("1.0", "end")
        self.transcriptionBox.insert("end", transcribedAudio + "\n")
        self.transcriptionBox.configure(state="disabled")

        self.labelSpeakersButton.configure(state="normal")
        self.applyAliasesButton.configure(state="normal")
        self.exportButton.configure(state="normal")
        self.grammarButton.configure(state="normal")
        self.submitGrammarButton.configure(state="normal")
        self.morphemesButton.configure(state="normal")

    @global_error_handler
    def downloadRecordedAudio(self):
        default_name = self.fileNameEntry.get() or "downloaded_audio.wav"
        downloadFile = filedialog.asksaveasfile(defaultextension=".wav", filetypes=[("Wave File", ".wav"), ("All Files", ".*")],
                                              initialfile=default_name)
        if downloadFile:
            self.audio.saveAudioFile(downloadFile.name)

    @global_error_handler
    def exportToWord(self):
        downloadFile = filedialog.asksaveasfile(defaultextension=".docx", filetypes=[("Word Document", ".docx"), ("All Files", ".*")],
                                              initialfile=self.exporter.getDefaultFilename() + ".docx")
        if downloadFile:
            text = self.getTranscriptionText()
            text_without_timestamps = re.sub(r'\[\d+:\d+\] ', '', text)
            
            if self.grammarCheckPerformed:
                grammar_text = self.getGrammarText()
                grammar_text_without_timestamps = re.sub(r'\[\d+:\d+\] ', '', grammar_text)
                self.exporter.exportToWord(grammar_text_without_timestamps, downloadFile.name)
            else:
                self.exporter.exportToWord(text_without_timestamps, downloadFile.name)

    def _runGrammarCheck(self, checker, text, messages, cancel):
        # Runs off the GUI thread: only computes, the GUI is updated in _onGrammarCheckDone
        try:
            if text is not None:
                checker.checkGrammar(text, False)
            correction = checker.getNextCorrection(shouldStop=cancel.is_set)
            if not cancel.is_set():
                messages.put(("done", (checker, correction)))
        except Exception as error:
            if not cancel.is_set():
                messages.put(("error", f"The grammar check failed: {error}. Your transcript has not been changed; "
                                       "you can retry.", traceback.format_exc()))

    def _startGrammarRun(self, checker, text, status):
        """text is the transcript for a new check, or None to continue to the next correction."""
        self._grammarRun = checker
        self._grammarContinuation = text is None
        self._beginProcessing("grammar", status)
        threading.Thread(target=self._runGrammarCheck,
                         args=(checker, text, self._processingMessages, self._processingCancel),
                         daemon=True).start()

    @global_error_handler
    def toggleGrammarCheck(self):
        """The Grammar Check button turns into Cancel while the check is running."""
        if self.processing == "grammar":
            self.cancelProcessing()
        else:
            self.grammarCheckThread()

    @global_error_handler
    def grammarCheckThread(self):
        if self.processing is not None:
            return  # already running; ignore repeated clicks
        # A fresh checker per run, so a cancelled run still finishing can't touch the next one
        self._startGrammarRun(GrammarChecker(), self.getTranscriptionText(), "Checking grammar...")

    def _onGrammarCheckDone(self, result):
        checker, correction = result
        if not self._grammarContinuation:
            self.grammar = checker
            lockItem(self.exportButton)
            unlockItem(self.conventionBox)
            unlockItem(self.correctionEntryBox)
            unlockItem(self.submitGrammarButton)
            self.conventionBox.delete("1.0", "end")
            self.correctionEntryBox.delete("1.0", "end")
            self.color_code_transcription()
        self._showGrammarCorrection(*correction)
        self.stopProgressBar("Grammar check complete" if correction[1] is None else "Next correction ready")

    def _resetGrammarStep(self):
        """After a cancelled or failed search for the next correction, end the grammar step.
        Running Grammar Check again starts over."""
        self.correctionEntryBox.delete("1.0", "end")
        lockItem(self.correctionEntryBox)
        lockItem(self.submitGrammarButton)
        unlockItem(self.exportButton)
        self.grammarCheckPerformed = False

    @global_error_handler
    def applyCorrection(self):
        if self.processing is not None:
            return
        unlockItem(self.conventionBox)
        correctedSentence = format_correction_for_convention_box(
            self.correctionEntryBox.get("1.0", "end")
        )
        self.conventionBox.insert("end", correctedSentence)
        self.correctionEntryBox.delete("1.0", "end")
        # Finding the next correction can check many sentences, so do it off the GUI thread
        self._startGrammarRun(self.grammar, None, "Finding next correction...")

    def _showGrammarCorrection(self, corrected, sentenceToCorrect):
        if corrected:
            self.conventionBox.insert("end", corrected)
        if sentenceToCorrect:
            self.correctionEntryBox.insert("end", sentenceToCorrect)
        else:
            unlockItem(self.morphemesButton)
            unlockItem(self.exportButton)
            lockItem(self.correctionEntryBox)
            lockItem(self.submitGrammarButton)
            self.grammarCheckPerformed = True

    
    
    @global_error_handler
    def inflectionalMorphemes(self):
        unlockItem(self.conventionBox)
        text = self.conventionBox.get("1.0", "end").split("\n")
        headers = []
        lines = ""
        #remove timestamps
        for line in text:
            timestamp = line.find("]")
            headers.append(line[:timestamp+1])
            lines += line[timestamp+1:] + "\n"

        converting = self.grammar.getInflectionalMorphemes(lines)

        #re-add timestamps
        convertedList = converting.split('\n')
        convertedList = list(filter(lambda x: x != "", convertedList))
        newConverting = ""
        i = 0
        while i < len(convertedList):
            newConverting += headers[i] + " " + convertedList[i] + "\n"
            i += 1

        
        self.conventionBox.delete("1.0", "end")
        self.conventionBox.insert("end", newConverting)
        lockItem(self.morphemesButton)

    @global_error_handler
    def getTranscriptionText(self):
        return self.transcriptionBox.get('1.0', "end")

    @global_error_handler
    def getGrammarText(self):
        return self.conventionBox.get('1.0', "end")

    @global_error_handler
    def toggleTranscriptionBox(self):
        if self.transcriptionBoxLockButton.cget('image') == LOCK_ICON:
            self.transcriptionBox.configure(state="normal")
            self.transcriptionBoxLockButton.configure(image=UNLOCK_ICON)
        else:
            self.transcriptionBox.configure(state="disabled")
            self.transcriptionBoxLockButton.configure(image=LOCK_ICON)

    @global_error_handler
    def toggleGrammarBox(self):
        if self.conventionBoxLockButton.cget('image') == LOCK_ICON:
            self.conventionBox.configure(state="normal")
            self.conventionBoxLockButton.configure(image=UNLOCK_ICON)
        else:
            self.conventionBox.configure(state="disabled")
            self.conventionBoxLockButton.configure(image=LOCK_ICON)

    @global_error_handler
    def clearTranscriptionBox(self):
        if self.transcriptionBoxLockButton.cget('image') == LOCK_ICON:
            self.toggleTranscriptionBox()
            self.transcriptionBox.delete("1.0", END)
            self.toggleTranscriptionBox()
        else:
            self.transcriptionBox.delete("1.0", END)

    @global_error_handler
    def clearGrammarBox(self):
        if self.conventionBoxLockButton.cget('image') == LOCK_ICON:
            self.toggleGrammarBox()
            self.conventionBox.delete("1.0", END)
            self.toggleGrammarBox()
        else:
            self.conventionBox.delete("1.0", END)
