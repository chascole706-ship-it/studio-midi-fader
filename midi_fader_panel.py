import json
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import mido

if sys.platform.startswith("linux"):
  mido.set_backend("mido.backends.rtmidi/LINUX_ALSA")

CONFIG_FILE = os.path.join(
    os.path.expanduser("~"), ".studio_midi_fader_autosave.json"
)


class VirtualMidiPanel:

  def __init__(self, root):
    self.root = root
    self.root.title("Studio Virtual MIDI Fader Controller Pro v1.0")
    self.root.geometry("865x460")
    self.root.configure(bg="#1e1e1e")

    self.outport = None

    self.device_profiles = {
        "M-Audio MIDISPORT 2x2 (Port A/B)": {"channel": 0, "base_cc": 1},
        "Behringer UMX25/49/61": {"channel": 1, "base_cc": 7},
        "Roland MIDI Piano": {"channel": 2, "base_cc": 7},
        "Behringer X-Touch (Standard CC)": {"channel": 0, "base_cc": 70},
        "Asus Prime B550 / Virtual Loopback": {"channel": 3, "base_cc": 20},
    }

    self.setup_ui()
    self.refresh_ports()
    self.load_autosave()
    self.root.protocol("WM_DELETE_WINDOW", self.on_close)

  def setup_ui(self):
    style = ttk.Style()
    style.theme_use("clam")
    style.configure(
        "TLabel", background="#1e1e1e", foreground="#ffffff", font=("Arial", 10)
    )
    style.configure("TFrame", background="#1e1e1e")
    style.configure("TButton", font=("Arial", 9, "bold"))

    top_frame = ttk.Frame(self.root, padding=10)
    top_frame.pack(fill="x")

    ttk.Label(top_frame, text="Target MIDI Output:").pack(side="left", padx=5)
    self.port_combo = ttk.Combobox(top_frame, width=34, state="readonly")
    self.port_combo.pack(side="left", padx=5)
    self.port_combo.bind("<<ComboboxSelected>>", self.connect_port)

    ttk.Button(top_frame, text="Refresh Ports", command=self.refresh_ports).pack(
        side="left", padx=4
    )
    ttk.Button(top_frame, text="Save Preset", command=self.save_preset).pack(
        side="right", padx=4
    )
    ttk.Button(top_frame, text="Load Preset", command=self.load_preset).pack(
        side="right", padx=4
    )
    ttk.Button(top_frame, text="Setup Help", command=self.show_help).pack(
        side="right", padx=4
    )

    profile_frame = ttk.Frame(self.root, padding=(10, 0, 10, 10))
    profile_frame.pack(fill="x")

    ttk.Label(profile_frame, text="Hardware Preset:").pack(side="left", padx=5)
    self.profile_combo = ttk.Combobox(
        profile_frame,
        values=list(self.device_profiles.keys()),
        width=34,
        state="readonly",
    )
    self.profile_combo.current(0)
    self.profile_combo.pack(side="left", padx=5)
    self.profile_combo.bind("<<ComboboxSelected>>", self.apply_profile)

    ttk.Label(profile_frame, text="MIDI Ch (1-16):").pack(
        side="left", padx=(15, 5)
    )
    self.channel_spin = tk.Spinbox(profile_frame, from_=1, to=16, width=5)
    self.channel_spin.pack(side="left")

    ttk.Button(
        profile_frame, text="Reset All to 0", command=self.reset_faders
    ).pack(side="right", padx=4)

    fader_container = ttk.Frame(self.root, padding=15)
    fader_container.pack(fill="both", expand=True)

    self.faders = []
    self.cc_entries = []
    self.val_labels = []
    self.name_entries = []

    default_names = [
        "Vol / Ch 1",
        "Pan / Ch 2",
        "Expr / Ch 3",
        "Mod / Ch 4",
        "Cutoff",
        "Resonance",
        "Reverb",
        "Master",
    ]

    for i in range(8):
      col = ttk.Frame(fader_container, padding=5)
      col.pack(side="left", fill="both", expand=True)

      name_var = tk.StringVar(value=default_names[i])
      name_entry = tk.Entry(
          col,
          textvariable=name_var,
          width=12,
          justify="center",
          bg="#2d2d2d",
          fg="#ffffff",
          insertbackground="#ffffff",
          relief="flat",
          font=("Arial", 9, "bold"),
      )
      name_entry.pack(pady=(0, 6))
      self.name_entries.append(name_var)

      cc_frame = ttk.Frame(col)
      cc_frame.pack(pady=2)
      ttk.Label(cc_frame, text="CC:", font=("Arial", 8)).pack(side="left")
      cc_var = tk.StringVar(value=str(70 + i))
      cc_box = tk.Spinbox(
          cc_frame, from_=0, to=127, width=4, textvariable=cc_var
      )
      cc_box.pack(side="left")
      self.cc_entries.append(cc_var)

      slider = tk.Scale(
          col,
          from_=127,
          to=0,
          orient="vertical",
          length=215,
          bg="#2d2d2d",
          fg="#00ffcc",
          troughcolor="#121212",
          highlightthickness=0,
          command=lambda val, idx=i: self.on_fader_move(idx, val),
      )
      slider.pack(pady=6)
      self.faders.append(slider)

      val_lbl = ttk.Label(col, text="0", font=("Consolas", 10))
      val_lbl.pack()
      self.val_labels.append(val_lbl)

    monitor_frame = tk.Frame(self.root, bg="#121212", pady=8, padx=12)
    monitor_frame.pack(fill="x", side="bottom")
    self.monitor_label = tk.Label(
        monitor_frame,
        text="MIDI Monitor: Ready - move any fader to transmit CC data",
        bg="#121212",
        fg="#00ffcc",
        font=("Consolas", 10),
        anchor="w",
    )
    self.monitor_label.pack(fill="x")

  def refresh_ports(self):
    ports = mido.get_output_names()
    if not sys.platform.startswith("win"):
      ports.append("Virtual Test Port (Loopback)")
    self.port_combo["values"] = ports
    if ports:
      selected = 0
      for idx, name in enumerate(ports):
        if any(
            k in name.lower()
            for k in [
                "m-audio",
                "midisport",
                "umx",
                "roland",
                "x-touch",
                "loopmidi",
            ]
        ):
          selected = idx
          break
      self.port_combo.current(selected)
      self.connect_port()
    else:
      self.monitor_label.config(
          text=(
              "No MIDI ports found. Plug in USB MIDI gear or start loopMIDI,"
              " then click Refresh."
          )
      )

  def connect_port(self, event=None):
    port_name = self.port_combo.get()
    if not port_name:
      return
    if self.outport:
      self.outport.close()
    try:
      if port_name == "Virtual Test Port (Loopback)":
        self.outport = mido.open_output("VirtualFaderOut", virtual=True)
      else:
        self.outport = mido.open_output(port_name)
      self.monitor_label.config(text=f"Connected to: {port_name}")
    except Exception as e:
      messagebox.showerror(
          "MIDI Port Busy or Unavailable",
          f"Could not open '{port_name}':\n{e}\n\nTip: On Windows, close any DAW"
          " currently using this USB port or route via loopMIDI.",
      )

  def apply_profile(self, event=None):
    profile = self.device_profiles[self.profile_combo.get()]
    self.channel_spin.delete(0, "end")
    self.channel_spin.insert(0, str(profile["channel"] + 1))

    base = profile["base_cc"]
    for i in range(8):
      self.cc_entries[i].set(str(min(127, base + i)))

  def reset_faders(self):
    for i, slider in enumerate(self.faders):
      slider.set(0)
      self.on_fader_move(i, 0)

  def on_fader_move(self, fader_idx, value):
    val = int(value)
    self.val_labels[fader_idx].config(text=str(val))

    if self.outport:
      try:
        channel = int(self.channel_spin.get()) - 1
        cc_num = int(self.cc_entries[fader_idx].get())
        fader_name = self.name_entries[fader_idx].get()
        msg = mido.Message(
            "control_change", channel=channel, control=cc_num, value=val
        )
        self.outport.send(msg)
        self.monitor_label.config(
            text=(
                f"SENT -> [{fader_name}]  Ch: {channel + 1} | CC: {cc_num} |"
                f" Value: {val}  -->  {self.port_combo.get()}"
            )
        )
      except ValueError:
        pass

  def get_state_dict(self):
    return {
        "channel": self.channel_spin.get(),
        "names": [n.get() for n in self.name_entries],
        "ccs": [c.get() for c in self.cc_entries],
        "values": [s.get() for s in self.faders],
    }

  def apply_state_dict(self, data):
    if "channel" in data:
      self.channel_spin.delete(0, "end")
      self.channel_spin.insert(0, str(data["channel"]))
    for i in range(8):
      if "names" in data and i < len(data["names"]):
        self.name_entries[i].set(data["names"][i])
      if "ccs" in data and i < len(data["ccs"]):
        self.cc_entries[i].set(str(data["ccs"][i]))
      if "values" in data and i < len(data["values"]):
        self.faders[i].set(int(data["values"][i]))

  def save_preset(self):
    path = filedialog.asksaveasfilename(
        defaultextension=".json",
        filetypes=[("MIDI Preset Files", "*.json")],
        title="Save MIDI Fader Preset",
    )
    if path:
      with open(path, "w", encoding="utf-8") as f:
        json.dump(self.get_state_dict(), f, indent=2)
      self.monitor_label.config(text=f"Saved preset: {os.path.basename(path)}")

  def load_preset(self):
    path = filedialog.askopenfilename(
        filetypes=[("MIDI Preset Files", "*.json")],
        title="Load MIDI Fader Preset",
    )
    if path:
      try:
        with open(path, "r", encoding="utf-8") as f:
          data = json.load(f)
        self.apply_state_dict(data)
        self.monitor_label.config(
            text=f"Loaded preset: {os.path.basename(path)}"
        )
      except Exception as e:
        messagebox.showerror("Preset Error", f"Failed to load preset:\n{e}")

  def load_autosave(self):
    if os.path.exists(CONFIG_FILE):
      try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
          self.apply_state_dict(json.load(f))
      except Exception:
        pass

  def on_close(self):
    try:
      with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(self.get_state_dict(), f, indent=2)
    except Exception:
      pass
    if self.outport:
      self.outport.close()
    self.root.destroy()

  def show_help(self):
   
    guide = (
        "1. Direct Hardware Control:\n"
        "Plug in your USB MIDI interface (M-Audio MIDISPORT 2x2, Behringer"
        " X-Touch, etc.) before opening this app, or click Refresh Ports.\n\n"
        "2. Controlling a DAW (Ableton, Reaper, Cubase, FL Studio):\n"
        "Windows only allows one app to open a USB MIDI port at a time."
        " Install free loopMIDI, create a virtual port, select it here, and"
        " enable it as a Remote/Control input in your DAW.\n\n"
        "3. Customizing Faders:\n"
        "Click any fader name box at the top to rename it, adjust its CC number"
        " (0-127), and use Save Preset to export your setup."
    )
    messagebox.showinfo("Windows and Hardware Setup Guide", guide)


if __name__ == "__main__":
  root = tk.Tk()
  app = VirtualMidiPanel(root)
  root.mainloop()
  
