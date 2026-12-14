#!/usr/bin/env python3
"""GPF Desktop: native Windows GitHub Pages Finder.

Local catalogue search works offline. Live search uses GitHub's public
repository Search API and labels computed Pages URLs as unverified candidates.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import tkinter as tk
from tkinter import ttk, messagebox


APP_NAME = "GPF — GitHub Pages Finder"
REPO_URL = "https://github.com/YeOldMutantCarp/GPF"
SITE_URL = "https://yeoldmutantcarp.github.io/GPF/"


def resource_path(relative: str) -> Path:
    """Resolve bundled data both in development and in a PyInstaller EXE."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / relative


def safe_http_url(value: str) -> str:
    value = str(value or "").strip()
    if value.startswith("https://") or value.startswith("http://"):
        return value
    return ""


def category_of(site: dict) -> str:
    text = " ".join([
        str(site.get("name", "")), str(site.get("full_name", "")),
        str(site.get("description", "")), str(site.get("language", "")),
        " ".join(site.get("topics", []) or []),
    ]).lower()
    if any(word in text for word in ("game", "gaming", "minecraft", "playable", "arcade")):
        return "Games"
    if any(word in text for word in ("portfolio", "personal website", "developer profile", "resume", " cv ")):
        return "Portfolios"
    if any(word in text for word in ("education", "course", "learn", "tutorial", "school", "study")):
        return "Education"
    if any(word in text for word in ("art", "design", "drawing", "illustration", "creative", "font", "theme")):
        return "Art & design"
    if any(word in text for word in ("docs", "documentation", "wiki", "guide", "reference")):
        return "Documentation"
    if any(word in text for word in ("tool", "generator", "converter", "calculator", "editor", "utility", "app")):
        return "Tools & apps"
    return "Other"


def candidate_pages_url(repo: dict) -> str:
    owner_obj = repo.get("owner") or {}
    owner = owner_obj.get("login") or str(repo.get("full_name", "")).split("/")[0]
    name = repo.get("name") or (str(repo.get("full_name", "")).split("/") + [""])[1]
    if not owner or not name:
        return ""
    if name.lower() == (owner + ".github.io").lower():
        return "https://" + owner + ".github.io/"
    return "https://" + owner + ".github.io/" + name + "/"


class GPFDesktop:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1160x790")
        self.root.minsize(900, 620)
        self.root.configure(bg="#080d19")
        self.catalogue: list[dict] = []
        self.rows: dict[str, dict] = {}
        self.current_items: list[dict] = []
        self.cancel_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.total_live = 0
        self.page_live = 0
        self._build_style()
        self._build_ui()
        self._load_catalogue()
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _build_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", font=("Segoe UI", 10), background="#101a2b", foreground="#e9f1ff")
        style.configure("TFrame", background="#080d19")
        style.configure("Panel.TFrame", background="#101a2b")
        style.configure("TLabel", background="#080d19", foreground="#dce7f8")
        style.configure("Muted.TLabel", background="#080d19", foreground="#91a0ba")
        style.configure("Panel.TLabel", background="#101a2b", foreground="#e9f1ff")
        style.configure("Title.TLabel", background="#080d19", foreground="#f0f6ff",
                        font=("Segoe UI", 24, "bold"))
        style.configure("Kicker.TLabel", background="#080d19", foreground="#5be5e7",
                        font=("Segoe UI", 8, "bold"))
        style.configure("TButton", padding=(12, 8), background="#1b2a41",
                        foreground="#e9f1ff", borderwidth=0)
        style.map("TButton", background=[("active", "#29415c"), ("disabled", "#172235")])
        style.configure("Accent.TButton", padding=(14, 9), background="#5be5e7",
                        foreground="#071521", font=("Segoe UI", 10, "bold"))
        style.map("Accent.TButton", background=[("active", "#9af1ef")])
        style.configure("TEntry", fieldbackground="#0a1423", foreground="#f1f5fd",
                        bordercolor="#34455f", insertcolor="#5be5e7", padding=8)
        style.configure("TCombobox", fieldbackground="#0a1423", background="#0a1423",
                        foreground="#edf3ff", arrowcolor="#5be5e7", padding=7)
        style.map("TCombobox", fieldbackground=[("readonly", "#0a1423")],
                  foreground=[("readonly", "#edf3ff")])
        style.configure("Treeview", background="#0c1626", fieldbackground="#0c1626",
                        foreground="#dce7f8", rowheight=29, borderwidth=0)
        style.configure("Treeview.Heading", background="#17263b", foreground="#9ce9e9",
                        padding=8, font=("Segoe UI", 9, "bold"), relief="flat")
        style.map("Treeview", background=[("selected", "#214452")],
                  foreground=[("selected", "#ffffff")])
        style.configure("Horizontal.TProgressbar", troughcolor="#0a1423",
                        background="#5be5e7", bordercolor="#0a1423", lightcolor="#5be5e7",
                        darkcolor="#5be5e7")

    def _build_ui(self):
        outer = ttk.Frame(self.root, padding=(24, 18, 24, 18))
        outer.pack(fill="both", expand=True)

        top = ttk.Frame(outer)
        top.pack(fill="x")
        branding = ttk.Frame(top)
        branding.pack(side="left", fill="x", expand=True)
        ttk.Label(branding, text="G P F", foreground="#5be5e7",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(branding, text="GitHub Pages Finder", style="Title.TLabel").pack(anchor="w", pady=(3, 1))
        ttk.Label(branding, text="DISCOVER • SEARCH • OPEN", style="Kicker.TLabel").pack(anchor="w")
        links = ttk.Frame(top)
        links.pack(side="right", anchor="ne", pady=8)
        ttk.Button(links, text="Open website", command=lambda: webbrowser.open(SITE_URL)).pack(side="left", padx=4)
        ttk.Button(links, text="GitHub source", command=lambda: webbrowser.open(REPO_URL)).pack(side="left", padx=4)

        self.stats_var = tk.StringVar(value="Loading local catalogue…")
        ttk.Label(outer, textvariable=self.stats_var, style="Muted.TLabel").pack(anchor="w", pady=(14, 13))

        panel = ttk.Frame(outer, style="Panel.TFrame", padding=16)
        panel.pack(fill="x")
        ttk.Label(panel, text="SEARCH GPF", style="Panel.TLabel",
                  font=("Segoe UI", 9, "bold")).pack(anchor="w")
        search_row = ttk.Frame(panel, style="Panel.TFrame")
        search_row.pack(fill="x", pady=(10, 9))
        self.query_var = tk.StringVar()
        self.query_entry = ttk.Entry(search_row, textvariable=self.query_var, font=("Segoe UI", 11))
        self.query_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.query_entry.bind("<Return>", lambda _event: self.search())
        self.search_button = ttk.Button(search_row, text="Search", style="Accent.TButton", command=self.search)
        self.search_button.pack(side="left")

        options = ttk.Frame(panel, style="Panel.TFrame")
        options.pack(fill="x")
        self.mode_var = tk.StringVar(value="Catalogue")
        self.mode_box = ttk.Combobox(options, textvariable=self.mode_var, values=("Catalogue", "Live GitHub"),
                                     state="readonly", width=16)
        self.mode_box.pack(side="left", padx=(0, 8))
        self.mode_box.bind("<<ComboboxSelected>>", self._mode_changed)

        self.sort_var = tk.StringVar(value="Best match")
        ttk.Label(options, text="Sort:", style="Panel.TLabel").pack(side="left", padx=(6, 4))
        ttk.Combobox(options, textvariable=self.sort_var,
                     values=("Best match", "Most stars", "Recently updated", "Name A–Z"),
                     state="readonly", width=18).pack(side="left", padx=(0, 8))
        self.category_var = tk.StringVar(value="All categories")
        ttk.Label(options, text="Category:", style="Panel.TLabel").pack(side="left", padx=(4, 4))
        self.category_box = ttk.Combobox(options, textvariable=self.category_var,
                                         values=("All categories", "Games", "Tools & apps", "Portfolios",
                                                 "Education", "Art & design", "Documentation", "Other"),
                                         state="readonly", width=18)
        self.category_box.pack(side="left", padx=(0, 8))
        self.category_box.bind("<<ComboboxSelected>>", lambda _event: self._search_catalogue())

        self.limit_var = tk.StringVar(value="1,000")
        ttk.Label(options, text="Live result limit:", style="Panel.TLabel").pack(side="left", padx=(4, 4))
        self.limit_box = ttk.Combobox(options, textvariable=self.limit_var,
                                      values=("100", "300", "500", "1,000"), state="readonly", width=9)
        self.limit_box.pack(side="left")
        self.pages_only_var = tk.BooleanVar(value=True)
        self.pages_check = ttk.Checkbutton(panel, text="Prioritise repositories tagged topic:github-pages",
                                           variable=self.pages_only_var)
        self.pages_check.pack(anchor="w", pady=(10, 2))

        token_row = ttk.Frame(panel, style="Panel.TFrame")
        token_row.pack(fill="x", pady=(9, 0))
        ttk.Label(token_row, text="Optional GitHub token:", style="Panel.TLabel").pack(side="left", padx=(0, 8))
        self.token_var = tk.StringVar()
        ttk.Entry(token_row, textvariable=self.token_var, show="•", width=44).pack(side="left", fill="x", expand=True)
        ttk.Label(token_row, text="Not saved by this app", style="Panel.TLabel",
                  foreground="#91a0ba").pack(side="left", padx=(8, 0))

        status_row = ttk.Frame(outer)
        status_row.pack(fill="x", pady=(14, 8))
        self.status_var = tk.StringVar(value="Ready.")
        ttk.Label(status_row, textvariable=self.status_var, style="Muted.TLabel").pack(side="left", fill="x", expand=True)
        self.cancel_button = ttk.Button(status_row, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="right")

        self.progress = ttk.Progressbar(outer, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(0, 12))

        table_frame = ttk.Frame(outer)
        table_frame.pack(fill="both", expand=True)
        columns = ("name", "kind", "stars", "site", "repository")
        self.table = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="browse")
        headings = {"name":"Repository / site","kind":"Status","stars":"Stars","site":"Potential Pages URL","repository":"Repository URL"}
        widths = {"name":260,"kind":140,"stars":80,"site":290,"repository":290}
        for col in columns:
            self.table.heading(col, text=headings[col])
            self.table.column(col, width=widths[col], minwidth=90, anchor="w")
        yscroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        xscroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.table.bind("<<TreeviewSelect>>", self._selection_changed)
        self.table.bind("<Double-1>", lambda _event: self.open_site())

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(11, 0))
        self.detail_var = tk.StringVar(value="Select a result to see its description and search status.")
        ttk.Label(bottom, textvariable=self.detail_var, style="Muted.TLabel",
                  wraplength=740, justify="left").pack(side="left", fill="x", expand=True)
        action_frame = ttk.Frame(bottom)
        action_frame.pack(side="right")
        ttk.Button(action_frame, text="Open site", command=self.open_site).pack(side="left", padx=3)
        ttk.Button(action_frame, text="Open repository", command=self.open_repository).pack(side="left", padx=3)
        ttk.Button(action_frame, text="Copy site URL", command=self.copy_site).pack(side="left", padx=3)

        self._mode_changed()

    def _load_catalogue(self):
        try:
            path = resource_path("data/sites.json")
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.catalogue = payload.get("sites", []) if isinstance(payload, dict) else []
            verified = int(payload.get("verified_count", 0))
            sightings = int(payload.get("commoncrawl_site_count", 0))
            updated = payload.get("updated_at", "unknown date")
            self.stats_var.set(
                f"{len(self.catalogue):,} catalogue records   •   {verified:,} Pages API verified   •   "
                f"{sightings:,} historical crawl sightings   •   Updated {updated[:10]}"
            )
            languages = sorted({str(item.get("language")) for item in self.catalogue if item.get("language")})
            self.current_items = sorted(self.catalogue, key=lambda item: int(item.get("stars", 0)), reverse=True)
            self._show_items(self.current_items[:200])
            self.status_var.set("Local catalogue loaded. Search works offline.")
        except Exception as exc:
            self.catalogue = []
            self.stats_var.set("The bundled catalogue could not be loaded.")
            self.status_var.set("Catalogue error: " + str(exc))
            messagebox.showerror("GPF catalogue error", "Could not load the bundled catalogue:\n" + str(exc))

    def _mode_changed(self, _event=None):
        live = self.mode_var.get() == "Live GitHub"
        self.pages_check.configure(state="normal" if live else "disabled")
        self.limit_box.configure(state="readonly" if live else "disabled")
        self.category_box.configure(state="disabled" if live else "readonly")
        self.search_button.configure(text="Search GitHub" if live else "Search catalogue")
        if live:
            self.status_var.set("Live search sends your query to GitHub. Guessed Pages URLs are unverified candidates.")
        else:
            self.status_var.set("Local catalogue search works offline.")
    
    def search(self):
        if self.worker and self.worker.is_alive():
            return
        if self.mode_var.get() == "Live GitHub":
            self._start_live_search()
        else:
            self._search_catalogue()

    def _sort_items(self, items):
        mode = self.sort_var.get()
        if mode == "Most stars":
            return sorted(items, key=lambda item: int(item.get("stars", item.get("stargazers_count", 0)) or 0), reverse=True)
        if mode == "Recently updated":
            return sorted(items, key=lambda item: str(item.get("updated_at", item.get("pushed_at", ""))), reverse=True)
        if mode == "Name A–Z":
            return sorted(items, key=lambda item: str(item.get("name", item.get("full_name", ""))).lower())
        return items

    def _search_catalogue(self):
        query = self.query_var.get().strip().lower()
        category = self.category_var.get()
        found = []
        for site in self.catalogue:
            hay = " ".join([
                str(site.get("name", "")), str(site.get("full_name", "")),
                str(site.get("description", "")), str(site.get("language", "")),
                str(site.get("pages_url", "")), " ".join(site.get("topics", []) or []),
            ]).lower()
            if query and query not in hay:
                continue
            if category != "All categories" and category_of(site) != category:
                continue
            found.append(site)
        self.current_items = self._sort_items(found)
        self._show_items(self.current_items)
        self.status_var.set(f"Local search complete: {len(found):,} matching catalogue records.")
    
    def _show_items(self, items):
        self.table.delete(*self.table.get_children())
        self.rows.clear()
        for number, site in enumerate(items):
            key = str(number)
            self.rows[key] = site
            source = site.get("source", "")
            if source == "common_crawl":
                kind = "Historical sighting"
            elif site.get("online") is True:
                kind = "Pages API verified"
            elif source == "live_search_candidate":
                kind = "Unverified candidate"
            else:
                kind = "Catalogue record"
            site_url = safe_http_url(site.get("pages_url") or site.get("homepage", ""))
            repo_url = safe_http_url(site.get("html_url", ""))
            self.table.insert("", "end", iid=key, values=(
                site.get("full_name") or site.get("name") or "Unknown",
                kind,
                f"{int(site.get('stars', site.get('stargazers_count', 0)) or 0):,}",
                site_url,
                repo_url,
            ))
        self.detail_var.set(f"Showing {len(items):,} results. Double-click a row or select it and use Open site.")

    def _selection(self):
        selection = self.table.selection()
        if not selection:
            return None
        return self.rows.get(selection[0])

    def _selection_changed(self, _event=None):
        site = self._selection()
        if not site:
            return
        name = site.get("full_name") or site.get("name") or "Repository"
        desc = site.get("description") or "No description was provided."
        source = "Unverified GitHub search candidate" if site.get("source") == "live_search_candidate" else (
            "Pages API verified" if site.get("online") is True else
            "Historical Common Crawl sighting" if site.get("source") == "common_crawl" else "Catalogue record"
        )
        self.detail_var.set(f"{name}  •  {source}  •  {desc[:500]}")

    def _start_live_search(self):
        raw_query = self.query_var.get().strip()
        query = raw_query if raw_query else "github-pages"
        if raw_query:
            query += " in:name,description,readme"
        if self.pages_only_var.get() and "topic:github-pages" not in query.lower():
            query += " topic:github-pages"
        if not raw_query and not self.pages_only_var.get():
            query = "github.io"
        try:
            limit = int(self.limit_var.get().replace(",", ""))
        except ValueError:
            limit = 1000
        limit = max(100, min(1000, limit))
        token = self.token_var.get().strip()
        self.cancel_event.clear()
        self.progress["value"] = 0
        self.cancel_button.configure(state="normal")
        self.search_button.configure(state="disabled")
        self.status_var.set(f"Connecting to GitHub Search API: {query}")
        self.worker = threading.Thread(
            target=self._live_worker, args=(query, limit, token), daemon=True
        )
        self.worker.start()

    def _live_worker(self, query: str, limit: int, token: str):
        found = {}
        total = 0
        pages = (limit + 99) // 100
        message = "Live search complete."
        failed = False
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "GPF-Desktop/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            for page in range(1, pages + 1):
                if page > 1:
                    wait = 2.2 if token else 6.2
                    if self.cancel_event.wait(wait):
                        message = "Search cancelled. Results already received were kept."
                        break
                if self.cancel_event.is_set():
                    message = "Search cancelled. Results already received were kept."
                    break
                params = urlencode({"q": query, "per_page": 100, "page": page})
                request = Request("https://api.github.com/search/repositories?" + params, headers=headers)
                try:
                    with urlopen(request, timeout=30) as response:
                        payload = json.loads(response.read().decode("utf-8"))
                        rate_remaining = response.headers.get("X-RateLimit-Remaining", "?")
                except HTTPError as exc:
                    body = exc.read().decode("utf-8", errors="replace")
                    if exc.code in (403, 429):
                        raise RuntimeError(
                            "GitHub search rate limit reached. Wait for the limit to reset or enter an optional token."
                        ) from exc
                    if exc.code == 422:
                        raise RuntimeError("GitHub did not accept the query. Try fewer words.") from exc
                    raise RuntimeError(f"GitHub returned HTTP {exc.code}: {body[:240]}") from exc
                except (URLError, TimeoutError) as exc:
                    raise RuntimeError("Could not connect to GitHub. Check the internet connection and try again.") from exc
                total = int(payload.get("total_count", total))
                for repo in payload.get("items", []):
                    full_name = repo.get("full_name")
                    if not full_name:
                        continue
                    found[full_name.lower()] = {
                        "name": repo.get("name"),
                        "full_name": full_name,
                        "description": repo.get("description") or "",
                        "language": repo.get("language"),
                        "stars": repo.get("stargazers_count", 0),
                        "updated_at": repo.get("pushed_at") or repo.get("updated_at"),
                        "html_url": repo.get("html_url"),
                        "pages_url": candidate_pages_url(repo),
                        "topics": repo.get("topics", []) or [],
                        "online": False,
                        "source": "live_search_candidate",
                    }
                snapshot = list(found.values())
                self.root.after(0, self._live_page_received, snapshot, total, page, pages, rate_remaining)
                if not payload.get("items") or len(found) >= limit or page * 100 >= min(total, 1000):
                    break
            if self.cancel_event.is_set() and message == "Live search complete.":
                message = "Search cancelled. Results already received were kept."
            else:
                message = f"Finished: {len(found):,} candidate repositories. Pages status is not automatically verified."
        except Exception as exc:
            message = str(exc)
            failed = True
        self.root.after(0, self._live_finished, message, failed)

    def _live_page_received(self, items, total, page, pages, rate_remaining):
        self.total_live = total
        self.page_live = page
        self.current_items = self._sort_items(items)
        self._show_items(self.current_items)
        self.progress["value"] = min(100, round(page / max(1, pages) * 100))
        self.status_var.set(
            f"Loaded {len(items):,} real repository matches • page {page}/{pages} • "
            f"GitHub matches: {total:,} • API requests left: {rate_remaining}"
        )

    def _live_finished(self, message, failed):
        self.search_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")
        self.status_var.set(message)
        if failed:
            self.status_var.set("Live search stopped: " + message)
        self.progress["value"] = 0

    def cancel(self):
        self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
        self.status_var.set("Cancelling the current live search…")

    def open_site(self):
        site = self._selection()
        if not site:
            messagebox.showinfo("Choose a result", "Select a result first.")
            return
        url = safe_http_url(site.get("pages_url") or site.get("homepage", ""))
        if not url:
            messagebox.showinfo("No site URL", "This result does not have a safe HTTP or HTTPS site URL.")
            return
        webbrowser.open(url)

    def open_repository(self):
        site = self._selection()
        if not site:
            messagebox.showinfo("Choose a result", "Select a result first.")
            return
        url = safe_http_url(site.get("html_url", ""))
        if url:
            webbrowser.open(url)
        else:
            messagebox.showinfo("No repository URL", "This record does not include a repository URL.")

    def copy_site(self):
        site = self._selection()
        if not site:
            messagebox.showinfo("Choose a result", "Select a result first.")
            return
        url = safe_http_url(site.get("pages_url") or site.get("homepage", ""))
        if not url:
            messagebox.showinfo("No site URL", "This result does not have a site URL to copy.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(url)
        self.status_var.set("Copied: " + url)

    def _close(self):
        self.cancel_event.set()
        self.root.destroy()


def main():
    root = tk.Tk()
    GPFDesktop(root)
    root.mainloop()


if __name__ == "__main__":
    main()
