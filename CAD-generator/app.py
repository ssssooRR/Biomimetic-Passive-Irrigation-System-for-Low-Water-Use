import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import cadquery as cq

from mount import compute_pot_geometry, compute_mount_geometry, generate_mount
from lid import compute_lid_geometry, generate_lid

# ── Colour palette ──────────────────────────────────────────────
BG = "#1e1e1e"
SURFACE = "#2a2a2a"
BORDER = "#3a3a3a"
ACCENT = "#c8a84b"
TEXT = "#f0ede8"
TEXT_DIM = "#888480"
ERROR = "#e05c5c"
SUCCESS = "#6abf69"

FONT = ("Helvetica", 13)
FONT_SM = ("Helvetica", 11)
FONT_LG = ("Helvetica", 15, "bold")
FONT_CAP = ("Helvetica", 9, "bold")

# ── Units ───────────────────────────────────────────────────────
UNITS = ["mm", "cm", "in"]
TO_MM = {"mm": 1.0, "cm": 10.0, "in": 25.4}

# ── Field definitions (kept from your original structure) ───────
SHARED_FIELDS = [
    ("Rim outer diameter", "d_rim_out", 215.0, "dim"),
    ("Rim inner diameter", "d_rim_in", 200.0, "dim"),
    ("Wall angle", "wall_angle_deg", 80.0, "°"),
]

MOUNT_SECTIONS = [
    ("FIT & GEOMETRY", [
        ("Tolerance offset", "tolerance_offset", 0.10, "dim"),
        ("Leaf angle", "leaf_angle_deg", 45.0, "°"),
        ("Joint offset", "joint_offset", 0.25, "dim"),
    ]),
    ("ARM GEOMETRY", [
        ("Inner arm length", "arm_length_in", 20.0, "dim"),
        ("Outer arm length", "arm_length_out", 30.0, "dim"),
        ("Tip thickness", "tip_thickness", 5.0, "dim"),
        ("Hip thickness", "hip_thickness", 9.0, "dim"),
    ]),
]

LID_SECTIONS = [
    ("FIT & GEOMETRY", [
        ("Tolerance offset", "tolerance_offset", 0.10, "dim"),
        ("Leaf angle", "leaf_angle_deg", 45.0, "°"),
        ("Number of leaves", "number_of_leaves", 4, "count"),
        ("Lid thickness", "lid_thickness", 7.5, "dim"),
    ]),
    ("ARM GEOMETRY", [
        ("Inner arm length", "arm_length_in", 15.0, "dim"),
        ("Outer arm length", "arm_length_out", 15.0, "dim"),
        ("Tip thickness", "tip_thickness", 5.0, "dim"),
        ("Hip thickness", "hip_thickness", 7.5, "dim"),
    ]),
    ("PRINT SETTINGS", [
        ("Build plate width", "build_plate_x", 150.0, "dim"),
        ("Build plate depth", "build_plate_y", 150.0, "dim"),
    ]),
]


# ── UI helpers ──────────────────────────────────────────────────
def _expanduser(path: str) -> str:
    return os.path.abspath(os.path.expanduser(path))


def _safe_float(s: str) -> float:
    s = s.strip()
    if not s:
        raise ValueError("Empty value")
    return float(s)


def _safe_int(s: str) -> int:
    s = s.strip()
    if not s:
        raise ValueError("Empty value")
    return int(float(s))


class App(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Pot Accessory Generator")
        self.configure(bg=BG)
        self.resizable(False, False)

        # state
        self.current_units = tk.StringVar(value="mm")
        self.current_model = tk.StringVar(value="Mount")

        # All vars keyed by "scope.key" where scope in {"shared","mount","lid"}
        self.field_vars: dict[str, tk.StringVar] = {}
        self.field_meta: dict[str, dict] = {}   # includes kind, label, scope, key
        self.unit_labels: dict[str, tk.Label] = {}  # per field var key for dim kinds

        self._busy = False
        self._last_model_obj = None
        self._last_model_kind = None
        self._last_params_mm = None

        self._build_styles()
        self._build_ui()
        self._set_fixed_geometry_to_fit()

    # ── Styles ───────────────────────────────────────────────────
    def _build_styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        # ttk widgets (combobox) themed to match dark UI
        style.configure(
            "TCombobox",
            fieldbackground=SURFACE,
            background=SURFACE,
            foreground=TEXT,
            arrowcolor=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", SURFACE)],
            foreground=[("readonly", TEXT)],
            background=[("readonly", SURFACE)],
        )

    # ── Layout ───────────────────────────────────────────────────
    def _build_ui(self):
        outer = tk.Frame(self, bg=BG, padx=14, pady=14)
        outer.pack(fill="both", expand=True)

        # Top row: Units + Model selector
        top = tk.Frame(outer, bg=BG)
        top.pack(fill="x")

        tk.Label(top, text="Units", bg=BG, fg=TEXT_DIM, font=FONT_SM).grid(row=0, column=0, sticky="w")
        units_cb = ttk.Combobox(
            top,
            values=UNITS,
            textvariable=self.current_units,
            state="readonly",
            width=6,
        )
        units_cb.grid(row=0, column=1, padx=(8, 18), sticky="w")
        units_cb.bind("<<ComboboxSelected>>", self._on_units_change)

        tk.Label(top, text="Model", bg=BG, fg=TEXT_DIM, font=FONT_SM).grid(row=0, column=2, sticky="w")
        model_cb = ttk.Combobox(
            top,
            values=["Mount", "Lid"],
            textvariable=self.current_model,
            state="readonly",
            width=10,
        )
        model_cb.grid(row=0, column=3, padx=(8, 0), sticky="w")
        model_cb.bind("<<ComboboxSelected>>", self._on_model_change)

        top.grid_columnconfigure(4, weight=1)

        # Shared fields section
        self.shared_frame = self._make_section_frame(outer, "SHARED GEOMETRY")
        self.shared_frame.pack(fill="x", pady=(12, 10))
        self._populate_fields(self.shared_frame, "shared", SHARED_FIELDS)

        # Model-specific container (swap contents)
        self.model_container = tk.Frame(outer, bg=BG)
        self.model_container.pack(fill="x")

        self.mount_frame = tk.Frame(self.model_container, bg=BG)
        self.lid_frame = tk.Frame(self.model_container, bg=BG)

        self.mount_frame.grid(row=0, column=0, sticky="nsew")
        self.lid_frame.grid(row=0, column=0, sticky="nsew")
        self.model_container.grid_columnconfigure(0, weight=1)

        # Populate Mount sections
        for title, fields in MOUNT_SECTIONS:
            sec = self._make_section_frame(self.mount_frame, title)
            sec.pack(fill="x", pady=(0, 10))
            self._populate_fields(sec, "mount", fields)

        # Populate Lid sections
        for title, fields in LID_SECTIONS:
            sec = self._make_section_frame(self.lid_frame, title)
            sec.pack(fill="x", pady=(0, 10))
            self._populate_fields(sec, "lid", fields)

        # Show initial model
        self._show_model_frame(self.current_model.get())

        # Bottom actions
        bottom = tk.Frame(outer, bg=BG)
        bottom.pack(fill="x", pady=(8, 0))

        self.generate_btn = tk.Button(
            bottom,
            text="Generate",
            command=self._on_generate_clicked,
            bg=ACCENT,
            fg="#121212",
            font=FONT_LG,
            relief="flat",
            activebackground=ACCENT,
            activeforeground="#121212",
            padx=16,
            pady=8,
        )
        self.generate_btn.pack(side="left")

        self.status_lbl = tk.Label(
            bottom,
            text="",
            bg=BG,
            fg=TEXT_DIM,
            font=FONT_SM,
            anchor="w",
        )
        self.status_lbl.pack(side="left", padx=(14, 0), fill="x", expand=True)

    def _make_section_frame(self, parent, title: str) -> tk.Frame:
        frame = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        header = tk.Label(frame, text=title, bg=SURFACE, fg=TEXT, font=FONT_CAP, pady=8)
        header.pack(fill="x")
        body = tk.Frame(frame, bg=SURFACE, padx=10, pady=8)
        body.pack(fill="x")
        frame.body = body  # attach for convenience
        return frame

    def _populate_fields(self, section_frame: tk.Frame, scope: str, fields: list[tuple]):
        body = section_frame.body

        # Column layout:
        # 0 = label, 1 = entry, 2 = unit label
        for r, (label, key, default, kind) in enumerate(fields):
            full_key = f"{scope}.{key}"

            var = tk.StringVar(value=str(default))
            self.field_vars[full_key] = var
            self.field_meta[full_key] = {"scope": scope, "key": key, "label": label, "kind": kind}

            tk.Label(body, text=label, bg=SURFACE, fg=TEXT, font=FONT_SM).grid(
                row=r, column=0, sticky="w", pady=4
            )

            ent = tk.Entry(
                body,
                textvariable=var,
                bg=BG,
                fg=TEXT,
                insertbackground=TEXT,
                relief="flat",
                highlightbackground=BORDER,
                highlightcolor=ACCENT,
                highlightthickness=1,
                width=14,
                font=FONT_SM,
            )
            ent.grid(row=r, column=1, sticky="w", padx=(12, 8), pady=4)

            # unit label
            unit_text = ""
            if kind == "dim":
                unit_text = self.current_units.get()
            elif kind == "°":
                unit_text = "°"
            elif kind == "count":
                unit_text = ""
            u = tk.Label(body, text=unit_text, bg=SURFACE, fg=TEXT_DIM, font=FONT_SM)
            u.grid(row=r, column=2, sticky="w", pady=4)

            if kind == "dim":
                self.unit_labels[full_key] = u

        body.grid_columnconfigure(0, weight=1)

    # ── Fixed size calculation ────────────────────────────────────
    def _estimate_total_rows(self) -> int:
        def count_rows_for_section_list(section_list):
            rows = 0
            for _, fields in section_list:
                rows += 1  # header line
                rows += len(fields)
            return rows

        shared_rows = 1 + len(SHARED_FIELDS)  # header + fields
        mount_rows = count_rows_for_section_list(MOUNT_SECTIONS)
        lid_rows = count_rows_for_section_list(LID_SECTIONS)

        top_rows = 1
        bottom_rows = 2  # button row + some breathing room
        return top_rows + shared_rows + max(mount_rows, lid_rows) + bottom_rows

    def _set_fixed_geometry_to_fit(self):
        rows = self._estimate_total_rows()

        # Tune these based on font sizes and padding.
        row_px = 32
        base_h = 120  # top padding + section borders
        height = base_h + rows * row_px

        width = 600
        height = max(620, min(height, 920))

        self.geometry(f"{width}x{height}")

    # ── Events ────────────────────────────────────────────────────
    def _on_model_change(self, _evt=None):
        self._show_model_frame(self.current_model.get())

    def _show_model_frame(self, model_name: str):
        if model_name.lower() == "lid":
            self.lid_frame.tkraise()
        else:
            self.mount_frame.tkraise()

    def _on_units_change(self, _evt=None):
        # Convert displayed dim values from old units -> new units so the *meaning* stays the same.
        new_u = self.current_units.get()
        # Determine previous units by reading what unit labels currently show (any dim field)
        old_u = None
        for fk, lbl in self.unit_labels.items():
            old_u = lbl.cget("text")
            if old_u:
                break
        if old_u is None:
            old_u = "mm"

        if old_u == new_u:
            return

        # Convert all "dim" fields
        for full_key, meta in self.field_meta.items():
            if meta["kind"] != "dim":
                continue
            var = self.field_vars[full_key]
            s = var.get().strip()
            if not s:
                continue
            try:
                v_old = float(s)
            except ValueError:
                continue
            # old display -> mm -> new display
            v_mm = v_old * TO_MM.get(old_u, 1.0)
            v_new = v_mm / TO_MM.get(new_u, 1.0)
            var.set(self._format_num(v_new))

        # Update all dim unit labels
        for lbl in self.unit_labels.values():
            lbl.configure(text=new_u)

    # ── Generate pipeline ─────────────────────────────────────────
    def _on_generate_clicked(self):
        if self._busy:
            return

        try:
            params_mm = self._collect_params_in_mm()
        except Exception as e:
            messagebox.showerror("Invalid input", str(e))
            return

        self._set_busy(True, "Generating model...")

        model_kind = self.current_model.get().strip().lower()
        t = threading.Thread(
            target=self._generate_worker,
            args=(model_kind, params_mm),
            daemon=True,
        )
        t.start()

    def _generate_worker(self, model_kind: str, params_mm: dict):
        try:
            # Shared pot geometry
            r_out, r_in, wall_angle = compute_pot_geometry(
                d_rim_out=params_mm["shared"]["d_rim_out"],
                d_rim_in=params_mm["shared"]["d_rim_in"],
                wall_angle_deg=params_mm["shared"]["wall_angle_deg"],
            )

            if model_kind == "mount":
                mp = params_mm["mount"]
                verts = compute_mount_geometry(
                    r_out, r_in, wall_angle,
                    leaf_angle_deg=mp["leaf_angle_deg"],
                    tolerance_offset=mp["tolerance_offset"],
                    arm_length_in=mp["arm_length_in"],
                    arm_length_out=mp["arm_length_out"],
                    tip_thickness=mp["tip_thickness"],
                    hip_thickness=mp["hip_thickness"],
                )
                obj = generate_mount(
                    verts,
                    tolerance_offset=mp["tolerance_offset"],
                    joint_offset=mp["joint_offset"],
                )

            else:
                lp = params_mm["lid"]
                lid_vertices = compute_lid_geometry(
                    r_out, r_in, wall_angle,
                    leaf_angle_deg=lp["leaf_angle_deg"],
                    tolerance_offset=lp["tolerance_offset"],
                    arm_length_in=lp["arm_length_in"],
                    arm_length_out=lp["arm_length_out"],
                    tip_thickness=lp["tip_thickness"],
                    hip_thickness=lp["hip_thickness"],
                    lid_thickness=lp["lid_thickness"],
                )
                obj = generate_lid(
                    lid_vertices=lid_vertices,
                    tolerance_offset=lp["tolerance_offset"],
                    number_of_leaves=lp["number_of_leaves"],
                    build_plate_x=lp["build_plate_x"],
                    build_plate_y=lp["build_plate_y"],
                )

            self.after(0, lambda: self._on_generated_success(obj, model_kind, params_mm))
        except Exception as e:
            self.after(0, lambda: self._on_generated_error(e))

    def _on_generated_success(self, obj, model_kind: str, params_mm: dict):
        self._last_model_obj = obj
        self._last_model_kind = model_kind
        self._last_params_mm = params_mm

        self._set_busy(False, "Generated successfully. Opening preview...")

        # Preview immediately after Generate (before Save)
        self._preview_object(obj, model_kind)

        # Then open save/cancel popup
        self._open_save_dialog(obj, model_kind, params_mm)

        self.status_lbl.configure(fg=SUCCESS, text="Ready.")

    def _on_generated_error(self, err: Exception):
        self._set_busy(False, "")
        self.status_lbl.configure(fg=ERROR, text="Generation failed.")
        messagebox.showerror("Generation failed", str(err))

    def _preview_object(self, obj, model_kind: str):
        """
        Best-effort preview:
        - If ocp_vscode is available, show_object() the model.
        - Otherwise show a message telling the user preview is unavailable.
        """
        try:     
            from cadquery.vis import show
            show(obj)
        except Exception:
            messagebox.showinfo(
                "Preview unavailable",
                "Could not open a live preview (ocp_vscode not available).\n\n"
                "You can still export an STL from the Save dialog.",
            )

    # ── Save dialog ───────────────────────────────────────────────
    def _open_save_dialog(self, obj, model_kind: str, params_mm: dict):
        dlg = tk.Toplevel(self)
        dlg.title("Save STL")
        dlg.configure(bg=BG)
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        pad = 14
        frame = tk.Frame(dlg, bg=BG, padx=pad, pady=pad)
        frame.pack(fill="both", expand=True)

        # Default path + filename
        default_dir = _expanduser("~/Downloads")
        filename_default = self._default_filename(model_kind, params_mm)

        path_var = tk.StringVar(value=default_dir)
        name_var = tk.StringVar(value=filename_default)

        tk.Label(frame, text="Output folder", bg=BG, fg=TEXT, font=FONT_SM).grid(
            row=0, column=0, sticky="w"
        )
        path_entry = tk.Entry(
            frame, textvariable=path_var, bg=SURFACE, fg=TEXT, insertbackground=TEXT,
            relief="flat", highlightbackground=BORDER, highlightcolor=ACCENT, highlightthickness=1,
            width=44, font=FONT_SM
        )
        path_entry.grid(row=1, column=0, sticky="w", pady=(4, 12))

        def browse():
            d = filedialog.askdirectory(initialdir=path_var.get() or default_dir, title="Select output folder")
            if d:
                path_var.set(d)

        tk.Button(
            frame, text="Browse…", command=browse,
            bg=BORDER, fg="#121212", font=FONT_SM, relief="flat", padx=10, pady=6
        ).grid(row=1, column=1, padx=(10, 0), sticky="w")

        tk.Label(frame, text="File name", bg=BG, fg=TEXT, font=FONT_SM).grid(
            row=2, column=0, sticky="w"
        )
        name_entry = tk.Entry(
            frame, textvariable=name_var, bg=SURFACE, fg=TEXT, insertbackground=TEXT,
            relief="flat", highlightbackground=BORDER, highlightcolor=ACCENT, highlightthickness=1,
            width=44, font=FONT_SM
        )
        name_entry.grid(row=3, column=0, sticky="w", pady=(4, 6))
        tk.Label(frame, text=".stl will be added if missing", bg=BG, fg=TEXT_DIM, font=FONT_SM).grid(
            row=4, column=0, sticky="w", pady=(0, 12)
        )

        # Buttons
        btn_row = tk.Frame(frame, bg=BG)
        btn_row.grid(row=5, column=0, columnspan=2, sticky="e")

        def do_cancel():
            dlg.destroy()

        def do_save():
            out_dir = _expanduser(path_var.get().strip() or default_dir)
            fname = name_var.get().strip() or filename_default
            if not fname.lower().endswith(".stl"):
                fname += ".stl"

            if not os.path.isdir(out_dir):
                messagebox.showerror("Invalid folder", f"Folder does not exist:\n{out_dir}")
                return

            out_path = os.path.join(out_dir, fname)
            try:
                cq.Assembly(obj).toCompound().exportStl(out_path, relative=False)
                #cq.exporters.export(obj, out_path, exportType='STL', tolerance=0.001, angularTolerance=0.1,opt={'relative': False})
                # TODO: expand built in exporters.export method so that this ^ works; would allow for easy export file type support later.
                messagebox.showinfo("Saved", f"Saved STL to:\n{out_path}")
                dlg.destroy()
            except Exception as e:
                messagebox.showerror("Save failed", str(e))

        tk.Button(
            btn_row, text="Cancel", command=do_cancel,
            bg=SURFACE, fg="#121212", font=FONT_SM, relief="flat", padx=12, pady=8
        ).pack(side="right", padx=(10, 0))

        tk.Button(
            btn_row, text="Save", command=do_save,
            bg=ACCENT, fg="#121212", font=FONT_SM, relief="flat", padx=14, pady=8
        ).pack(side="right")

        frame.grid_columnconfigure(0, weight=1)

        # Center dialog over parent
        self._center_dialog(dlg)

    def _center_dialog(self, dlg: tk.Toplevel):
        dlg.update_idletasks()
        px = self.winfo_rootx()
        py = self.winfo_rooty()
        pw = self.winfo_width()
        ph = self.winfo_height()

        dw = dlg.winfo_width()
        dh = dlg.winfo_height()

        x = px + (pw - dw) // 2
        y = py + (ph - dh) // 2
        dlg.geometry(f"+{x}+{y}")

    # ── Parameter collection & conversion ─────────────────────────
    def _collect_params_in_mm(self) -> dict:
        unit = self.current_units.get()

        def read_scope(scope: str, fields_flat: list[tuple]) -> dict:
            out = {}
            for label, key, _default, kind in fields_flat:
                full_key = f"{scope}.{key}"
                raw = self.field_vars[full_key].get()
                if kind == "count":
                    out[key] = _safe_int(raw)
                elif kind == "°":
                    out[key] = _safe_float(raw)
                elif kind == "dim":
                    v = _safe_float(raw)
                    out[key] = v * TO_MM[unit]
                else:
                    # fallback
                    out[key] = _safe_float(raw)
            return out

        shared = read_scope("shared", SHARED_FIELDS)

        # Flatten section lists
        mount_flat = [f for (_t, fs) in MOUNT_SECTIONS for f in fs]
        lid_flat = [f for (_t, fs) in LID_SECTIONS for f in fs]

        mount = read_scope("mount", mount_flat)
        lid = read_scope("lid", lid_flat)

        # Sanity checks
        if shared["d_rim_in"] >= shared["d_rim_out"]:
            raise ValueError("Rim inner diameter must be smaller than rim outer diameter.")
        if not (0 < shared["wall_angle_deg"] < 90):
            raise ValueError("Wall angle must be between 0 and 90 degrees (exclusive).")

        return {"shared": shared, "mount": mount, "lid": lid}

    # ── Busy/UI state ─────────────────────────────────────────────
    def _set_busy(self, busy: bool, status: str):
        self._busy = busy
        self.generate_btn.configure(state=("disabled" if busy else "normal"))
        self.status_lbl.configure(
            text=status,
            fg=(TEXT_DIM if busy else TEXT_DIM),
        )

    # ── Filenames ────────────────────────────────────────────────
    def _default_filename(self, model_kind: str, params_mm: dict) -> str:
        d_out = params_mm["shared"]["d_rim_out"]
        if model_kind == "mount":
            return f"d{d_out:.0f}mm_mount"
        else:
            leaves = params_mm["lid"]["number_of_leaves"]
            return f"d{d_out:.0f}mm_{leaves}leaf_lid"

    @staticmethod
    def _format_num(x: float) -> str:
        s = f"{x:.6f}".rstrip("0").rstrip(".")
        return s if s else "0"


if __name__ == "__main__":
    App().mainloop()
