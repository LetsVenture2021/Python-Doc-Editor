"""Investor Document Perfection Studio Tkinter application."""

import re
import threading
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
import tkinter as tk
from tkinter import ttk

import requests

API_BASE = "http://127.0.0.1:8000"

DOCUMENT_TYPES = [
    "term_sheet",
    "offering_memo",
    "note",
    "guarantee",
    "email",
    "other",
]


class StudioApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Investor Document Perfection Studio")
        self.root.geometry("1200x800")

        self.deal_id = None
        self.document_id = None
        self.last_revision = None
        self.current_file_path: Path | None = None

        self.deal_name_var = tk.StringVar(value="Ad Hoc Deal")
        self.doc_type_var = tk.StringVar(value="term_sheet")
        self.jurisdiction_var = tk.StringVar(value="Texas")
        self.tone_var = tk.StringVar(value="crisp")
        self.risk_var = tk.StringVar(value="balanced")

        self._build_layout()
        self._ensure_deal()
        self._set_status("Ready.")

    def _build_layout(self):
        main_pane = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True)

        # Left panel
        left_frame = ttk.Frame(main_pane, padding=10)
        main_pane.add(left_frame, weight=2)

        meta_frame = ttk.Frame(left_frame)
        meta_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(meta_frame, text="Deal name").grid(row=0, column=0, sticky="w")
        ttk.Entry(meta_frame, textvariable=self.deal_name_var, width=25).grid(row=0, column=1, sticky="w", padx=(4, 10))
        ttk.Label(meta_frame, text="Doc type").grid(row=0, column=2, sticky="w")
        ttk.Combobox(meta_frame, values=DOCUMENT_TYPES, textvariable=self.doc_type_var, width=18).grid(
            row=0, column=3, sticky="w", padx=(4, 10)
        )
        ttk.Label(meta_frame, text="Jurisdiction").grid(row=0, column=4, sticky="w")
        ttk.Entry(meta_frame, textvariable=self.jurisdiction_var, width=16).grid(row=0, column=5, sticky="w")

        tone_frame = ttk.Frame(left_frame)
        tone_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(tone_frame, text="Tone").grid(row=0, column=0, sticky="w")
        ttk.Combobox(tone_frame, values=["crisp", "conservative"], textvariable=self.tone_var, width=16).grid(
            row=0, column=1, sticky="w", padx=(4, 10)
        )
        ttk.Label(tone_frame, text="Risk posture").grid(row=0, column=2, sticky="w")
        ttk.Combobox(
            tone_frame, values=["investor_protective", "balanced", "borrower_friendly"], textvariable=self.risk_var, width=18
        ).grid(row=0, column=3, sticky="w", padx=(4, 10))

        btn_frame = ttk.Frame(left_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(btn_frame, text="Open", command=self.open_file).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Save Doc", command=self.save_document).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Improve", command=self.improve_document).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Apply Improvements", command=self.apply_improved).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="Export Package", command=self.export_package).pack(side=tk.LEFT, padx=2)

        editor_frame = ttk.Frame(left_frame)
        editor_frame.pack(fill=tk.BOTH, expand=True)
        self.editor = tk.Text(editor_frame, wrap=tk.WORD)
        editor_scroll = ttk.Scrollbar(editor_frame, orient=tk.VERTICAL, command=self.editor.yview)
        self.editor.configure(yscrollcommand=editor_scroll.set)
        self.editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        editor_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Right panel
        right_frame = ttk.Frame(main_pane, padding=10)
        main_pane.add(right_frame, weight=1)

        self.tabs = ttk.Notebook(right_frame)
        self.tab_widgets = {}
        for name in ["Improved", "Issues/Risks", "Questions", "Suggested Exhibits", "Optional Upgrades", "Diff"]:
            frame = ttk.Frame(self.tabs)
            text_widget = tk.Text(frame, wrap=tk.WORD, state="disabled")
            scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=text_widget.yview)
            text_widget.configure(yscrollcommand=scroll.set)
            text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            scroll.pack(side=tk.RIGHT, fill=tk.Y)
            self.tabs.add(frame, text=name)
            self.tab_widgets[name] = text_widget
        self.tabs.pack(fill=tk.BOTH, expand=True)

        # Status bar
        status_frame = ttk.Frame(self.root)
        status_frame.pack(fill=tk.X)
        self.status_label = ttk.Label(status_frame, text="Starting...", anchor="w")
        self.status_label.pack(fill=tk.X, padx=6, pady=4)

    def _set_status(self, msg: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.status_label.config(text=f"[{timestamp}] {msg}")

    def _ensure_deal(self):
        try:
            resp = requests.post(f"{API_BASE}/deals", json={"deal_name": self.deal_name_var.get(), "jurisdiction": self.jurisdiction_var.get()})
            resp.raise_for_status()
            self.deal_id = resp.json()["id"]
            self._set_status(f"Created deal '{self.deal_name_var.get()}' (id {self.deal_id}).")
        except requests.RequestException as exc:
            messagebox.showerror("Backend error", f"Unable to create deal. Is the API running?\\n{exc}")

    def _warn_if_placeholders(self, text: str) -> list[str]:
        return sorted(set(part for part in re.findall(r"\[[^\]]+\]", text)))

    def open_file(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("Text", "*.txt"), ("Word", "*.docx"), ("PDF", "*.pdf"), ("All files", "*.*")]
        )
        if not file_path:
            return
        path = Path(file_path)
        try:
            suffix = path.suffix.lower()
            if suffix == ".docx":
                from docx import Document as DocxDocument

                doc = DocxDocument(path)
                content = "\\n".join(p.text for p in doc.paragraphs)
            elif suffix == ".pdf":
                from pypdf import PdfReader

                reader = PdfReader(str(path))
                content = "\\n".join(page.extract_text() or "" for page in reader.pages)
            else:
                content = path.read_text(encoding="utf-8")
            self.editor.delete("1.0", tk.END)
            self.editor.insert(tk.END, content)
            self.current_file_path = path
            self._set_status(f"Loaded {path.name}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("File error", f"Unable to open file: {exc}")

    def save_document(self):
        text = self.editor.get("1.0", tk.END).strip()
        if not text:
            messagebox.showwarning("Empty document", "Please paste or open content first.")
            return
        payload = {
            "deal_id": self.deal_id,
            "type": self.doc_type_var.get(),
            "source_format": "paste",
            "original_text": text,
        }
        try:
            resp = requests.post(f"{API_BASE}/documents", json=payload)
            resp.raise_for_status()
            data = resp.json()
            self.document_id = data["id"]
            placeholders = self._warn_if_placeholders(text)
            note = f"Saved document id {self.document_id}."
            if placeholders:
                note += f" Placeholders detected: {', '.join(placeholders)}"
            self._set_status(note)
        except requests.RequestException as exc:
            messagebox.showerror("Backend error", f"Unable to save document: {exc}")

    def _run_improve(self):
        if not self.document_id:
            self.save_document()
        if not self.document_id:
            return
        payload = {
            "document_id": self.document_id,
            "allow_economic_changes": False,
            "settings": {
                "tone": self.tone_var.get(),
                "risk_posture": self.risk_var.get(),
                "jurisdiction": self.jurisdiction_var.get(),
            },
        }
        self._set_status("Improving document...")
        try:
            resp = requests.post(f"{API_BASE}/improve", json=payload, timeout=60)
            resp.raise_for_status()
            revision = resp.json()
            self.last_revision = revision
            self._populate_tabs(revision)
            self._set_status(f"Improve complete. Revision {revision['revision_number']}.")
        except requests.RequestException as exc:
            messagebox.showerror("Improve failed", f"Unable to improve document: {exc}")
            self._set_status("Improve failed.")

    def improve_document(self):
        thread = threading.Thread(target=self._run_improve, daemon=True)
        thread.start()

    def _populate_tabs(self, revision: dict):
        improved_text = revision.get("improved_text", "")
        diff_text = revision.get("diff_text", "")
        issues = revision.get("issues") or []
        questions = revision.get("questions") or []
        exhibits = revision.get("exhibits") or []
        upgrades = revision.get("upgrades") or []

        self._set_tab_text("Improved", improved_text)
        self._set_tab_text("Diff", diff_text or "No diff available.")
        self._set_tab_text("Issues/Risks", "\\n".join(f"- {item}" for item in issues) or "No issues detected.")
        self._set_tab_text("Questions", "\\n".join(f"- {item}" for item in questions) or "No clarification questions.")
        self._set_tab_text("Suggested Exhibits", "\\n".join(f"- {item}" for item in exhibits) or "No exhibits suggested.")
        self._set_tab_text("Optional Upgrades", "\\n".join(f"- {item}" for item in upgrades) or "No upgrades suggested.")

    def _set_tab_text(self, tab_name: str, content: str):
        widget = self.tab_widgets[tab_name]
        widget.config(state="normal")
        widget.delete("1.0", tk.END)
        widget.insert(tk.END, content)
        widget.config(state="disabled")

    def apply_improved(self):
        if not self.last_revision:
            messagebox.showinfo("No revision", "Run Improve first.")
            return
        self.editor.delete("1.0", tk.END)
        self.editor.insert(tk.END, self.last_revision.get("improved_text", ""))
        self._set_status("Applied improved text to editor.")

    def export_package(self):
        if not self.deal_id:
            messagebox.showwarning("No deal", "Create or load a deal first.")
            return
        self._set_status("Exporting lender package...")
        try:
            resp = requests.post(f"{API_BASE}/export/{self.deal_id}", timeout=30)
            resp.raise_for_status()
            package_path = resp.json().get("package_path")
            messagebox.showinfo("Export complete", f"Lender package saved to:\\n{package_path}")
            self._set_status("Export complete.")
        except requests.RequestException as exc:
            messagebox.showerror("Export failed", f"Unable to export package: {exc}")
            self._set_status("Export failed.")


if __name__ == "__main__":
    root = tk.Tk()
    app = StudioApp(root)
    root.mainloop()
