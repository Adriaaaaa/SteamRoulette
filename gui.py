import tkinter as tk
from tkinter import ttk, messagebox
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import random
import webbrowser
import time
import io
import os
import re
import html
import logging

try:
    from PIL import Image, ImageTk

    HAS_PIL = True
except ImportError:
    HAS_PIL = False

from steam_api import SteamAPI
from data_manager import DataManager

logger = logging.getLogger("SteamRoulette")


# =============================================================================
# Scrollable Frame helper
# =============================================================================

class ScrollableFrame(ttk.Frame):
    """A vertically-scrollable frame for use inside tabs."""

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0,
                                bg="#1b2838")
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)

        self.inner.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._on_mousewheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _on_canvas_resize(self, event):
        self.canvas.itemconfig(self._window, width=event.width)

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")


# =============================================================================
# Main Application
# =============================================================================

class SteamRouletteApp:
    COLORS = {
        "bg": "#1b2838",
        "bg2": "#2a475e",
        "bg3": "#171a21",
        "accent": "#66c0f4",
        "text": "#c7d5e0",
        "text_dim": "#8f98a0",
        "green": "#5c7e10",
        "green_hover": "#7ea83a",
        "red": "#cd5c5c",
        "red_hover": "#e07070",
        "orange": "#d4880f",
        "orange_hover": "#e8a030",
        "blue": "#1a9fff",
        "blue_hover": "#4db8ff",
    }

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Steam Roulette")
        self.root.configure(bg=self.COLORS["bg"])
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)

        # Lancer en fenêtre maximisée
        self.root.state("zoomed")
        self.root.minsize(560, 620)

        # ---- Data layer ----
        script_dir = os.path.dirname(os.path.abspath(__file__))
        data_dir = os.path.join(script_dir, "data")
        self.data_mgr = DataManager(data_dir)
        self.config = self.data_mgr.load_config()
        self.cache = self.data_mgr.load_cache()
        self.ignored_ids = set(self.data_mgr.load_ignored())
        self.maybe_ids = set(self.data_mgr.load_maybe())

        # ---- API ----
        self.api = None
        if self.config.get("api_key"):
            self.api = SteamAPI(self.config["api_key"], self.config.get("steam_id", ""))

        # ---- State ----
        self.current_game = None
        self.current_photo = None  # prevent GC
        self.tag_vars = {}         # tag_name -> BooleanVar
        self.all_tags = set()
        self._cancel_fetch = threading.Event()
        self._is_fetching = False

        self._collect_all_tags()

        # ---- UI ----
        self._setup_styles()
        self._build_ui()

        # Show settings tab if not configured
        if not self.config.get("api_key") or not self.config.get("steam_id"):
            self.notebook.select(4)

    # =========================================================================
    # Styles
    # =========================================================================

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        c = self.COLORS

        style.configure(".", background=c["bg"], foreground=c["text"])
        style.configure("TNotebook", background=c["bg3"], borderwidth=0)
        style.configure("TNotebook.Tab", background=c["bg2"], foreground=c["text"],
                         padding=[16, 8])
        style.map("TNotebook.Tab",
                  background=[("selected", c["bg"])],
                  foreground=[("selected", c["accent"])])

        style.configure("TFrame", background=c["bg"])
        style.configure("TLabel", background=c["bg"], foreground=c["text"])
        style.configure("TButton", background=c["bg2"], foreground=c["text"], padding=[10, 5])
        style.map("TButton", background=[("active", c["accent"])],
                  foreground=[("active", c["bg"])])

        style.configure("TCheckbutton", background=c["bg"], foreground=c["text"])
        style.map("TCheckbutton",
                  background=[("active", c["bg"])],
                  foreground=[("active", c["accent"])])

        style.configure("TEntry", fieldbackground=c["bg2"], foreground=c["text"])
        style.configure("TLabelframe", background=c["bg"], foreground=c["accent"])
        style.configure("TLabelframe.Label", background=c["bg"], foreground=c["accent"])
        style.configure("TProgressbar", background=c["accent"], troughcolor=c["bg2"])

        # Custom button styles
        for name, bg, hover in [("Green", c["green"], c["green_hover"]),
                                 ("Red", c["red"], c["red_hover"]),
                                 ("Orange", c["orange"], c["orange_hover"]),
                                 ("Blue", c["blue"], c["blue_hover"]),
                                 ("Accent", c["accent"], c["blue_hover"])]:
            style.configure(f"{name}.TButton", background=bg, foreground="white",
                            padding=[12, 6])
            style.map(f"{name}.TButton", background=[("active", hover)])

    # =========================================================================
    # UI Construction
    # =========================================================================

    def _build_ui(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=5, pady=5)

        self.notebook.add(self._build_roulette_tab(), text="  \U0001f3b2 Roulette  ")
        self.notebook.add(self._build_filters_tab(),  text="  \U0001f3f7 Filtres  ")
        self.notebook.add(self._build_maybe_tab(),    text="  \U0001f914 Peut-\u00eatre  ")
        self.notebook.add(self._build_ignored_tab(),  text="  \U0001f6ab Ignor\u00e9s  ")
        self.notebook.add(self._build_settings_tab(), text="  \u2699 Param\u00e8tres  ")

    # ---- Roulette Tab ----

    def _build_roulette_tab(self):
        tab = ttk.Frame(self.notebook)

        # Eligible count
        top = ttk.Frame(tab)
        top.pack(fill="x", padx=15, pady=(15, 5))
        self.eligible_label = ttk.Label(top, text="", font=("Segoe UI", 9))
        self.eligible_label.pack(side="left")

        # Spin button
        self.spin_btn = ttk.Button(tab, text="\U0001f3b2  Lancer la roulette !",
                                   style="Accent.TButton", command=self._spin_roulette)
        self.spin_btn.pack(fill="x", padx=15, pady=10, ipady=8)

        # Game display (scrollable so buttons are always reachable)
        _scroll_frame = ScrollableFrame(tab)
        _scroll_frame.pack(fill="both", expand=True, padx=15, pady=5)
        self.game_frame = _scroll_frame.inner

        self.image_label = ttk.Label(self.game_frame, anchor="center")
        self.image_label.pack(pady=(10, 5))

        self.game_name_label = tk.Label(
            self.game_frame, text="", font=("Segoe UI", 18, "bold"),
            bg=self.COLORS["bg"], fg=self.COLORS["accent"], wraplength=580)
        self.game_name_label.pack(pady=(5, 2))

        self.playtime_label = ttk.Label(self.game_frame, text="", font=("Segoe UI", 10))
        self.playtime_label.pack()

        self.tags_frame = ttk.Frame(self.game_frame)
        self.tags_frame.pack(pady=(2, 5))

        self.desc_label = tk.Label(
            self.game_frame, text="", font=("Segoe UI", 9),
            bg=self.COLORS["bg"], fg=self.COLORS["text"],
            wraplength=580, justify="center")
        self.desc_label.pack(pady=(2, 5), padx=15)

        self.review_label = tk.Label(
            self.game_frame, text="", font=("Segoe UI", 9, "bold"),
            bg=self.COLORS["bg"], fg=self.COLORS["text_dim"])
        self.review_label.pack(pady=(0, 10))

        # Action buttons
        self.action_frame = ttk.Frame(self.game_frame)
        self.action_frame.pack(pady=10)

        self.play_btn = ttk.Button(self.action_frame, text="\U0001f3ae  Jouer !",
                                   style="Green.TButton", command=self._launch_game)
        self.next_btn = ttk.Button(self.action_frame, text="\U0001f504  Autre jeu",
                                   style="Blue.TButton", command=self._spin_roulette)
        self.maybe_btn = ttk.Button(self.action_frame, text="\U0001f914  Peut-\u00eatre",
                                     style="Orange.TButton", command=self._maybe_current)
        self.ignore_btn = ttk.Button(self.action_frame, text="\U0001f6ab  Ignorer",
                                     style="Red.TButton", command=self._ignore_current)

        # Store link
        self.store_link = tk.Label(
            self.game_frame, text="", font=("Segoe UI", 9, "underline"),
            bg=self.COLORS["bg"], fg=self.COLORS["blue"], cursor="hand2")
        self.store_link.pack()
        self.store_link.bind("<Button-1>", self._open_store_page)

        self._hide_game_display()

        # Status message
        self.roulette_status = ttk.Label(tab, text="", font=("Segoe UI", 9),
                                          foreground=self.COLORS["text_dim"])
        self.roulette_status.pack(pady=5)

        self._update_eligible_count()
        return tab

    # ---- Filters Tab ----

    def _build_filters_tab(self):
        tab = ttk.Frame(self.notebook)

        top = ttk.Frame(tab)
        top.pack(fill="x", padx=15, pady=15)
        ttk.Button(top, text="Tout s\u00e9lectionner",
                   command=self._select_all_tags).pack(side="left", padx=(0, 5))
        ttk.Button(top, text="Tout d\u00e9s\u00e9lectionner",
                   command=self._deselect_all_tags).pack(side="left", padx=5)
        self.filter_count_label = ttk.Label(top, text="")
        self.filter_count_label.pack(side="right")

        # Search
        search_frame = ttk.Frame(tab)
        search_frame.pack(fill="x", padx=15, pady=(0, 10))
        ttk.Label(search_frame, text="Rechercher :").pack(side="left", padx=(0, 5))
        self.tag_search_var = tk.StringVar()
        self.tag_search_var.trace_add("write", self._filter_tag_list)
        ttk.Entry(search_frame, textvariable=self.tag_search_var).pack(
            side="left", fill="x", expand=True)

        # Scrollable tag checkboxes
        self.tags_scroll = ScrollableFrame(tab)
        self.tags_scroll.pack(fill="both", expand=True, padx=15, pady=(0, 15))

        self._rebuild_tag_checkboxes()
        return tab

    # ---- Ignored Tab ----

    def _build_ignored_tab(self):
        tab = ttk.Frame(self.notebook)

        top = ttk.Frame(tab)
        top.pack(fill="x", padx=15, pady=15)
        self.ignored_count_label = ttk.Label(top, text="", font=("Segoe UI", 11, "bold"))
        self.ignored_count_label.pack(side="left")
        ttk.Button(top, text="Tout retirer", style="Red.TButton",
                   command=self._clear_all_ignored).pack(side="right")

        self.ignored_scroll = ScrollableFrame(tab)
        self.ignored_scroll.pack(fill="both", expand=True, padx=15, pady=(0, 15))

        self._rebuild_ignored_list()
        return tab

    # ---- Settings Tab ----

    def _build_settings_tab(self):
        tab = ttk.Frame(self.notebook)

        # --- Connection ---
        conn = ttk.LabelFrame(tab, text="  Connexion Steam  ", padding=15)
        conn.pack(fill="x", padx=15, pady=(15, 10))

        ttk.Label(conn, text="Cl\u00e9 API Steam :").pack(anchor="w")
        self.api_key_var = tk.StringVar(value=self.config.get("api_key", ""))
        key_row = ttk.Frame(conn)
        key_row.pack(fill="x", pady=(2, 5))
        self.api_key_entry = ttk.Entry(key_row, textvariable=self.api_key_var, show="\u2022")
        self.api_key_entry.pack(side="left", fill="x", expand=True)
        self.show_key_btn = ttk.Button(key_row, text="\U0001f441", width=3,
                                       command=self._toggle_key_visibility)
        self.show_key_btn.pack(side="left", padx=(5, 0))

        link = tk.Label(conn, text="Obtenir une cl\u00e9 : steamcommunity.com/dev/apikey",
                        font=("Segoe UI", 8, "underline"),
                        fg=self.COLORS["blue"], bg=self.COLORS["bg"], cursor="hand2")
        link.pack(anchor="w")
        link.bind("<Button-1>",
                  lambda e: webbrowser.open("https://steamcommunity.com/dev/apikey"))

        ttk.Label(conn, text="\nSteam ID ou URL personnalis\u00e9e :").pack(anchor="w")
        self.steam_id_var = tk.StringVar(value=self.config.get("steam_id", ""))
        ttk.Entry(conn, textvariable=self.steam_id_var).pack(fill="x", pady=(2, 5))
        ttk.Label(conn, text="Steam64 ID, nom d'URL perso, ou lien complet du profil",
                  font=("Segoe UI", 8),
                  foreground=self.COLORS["text_dim"]).pack(anchor="w")

        btn_row = ttk.Frame(conn)
        btn_row.pack(fill="x", pady=(10, 0))
        ttk.Button(btn_row, text="\U0001f4be  Sauvegarder et connecter",
                   style="Green.TButton",
                   command=self._save_and_connect).pack(side="left")
        self.conn_status = ttk.Label(btn_row, text="", font=("Segoe UI", 9))
        self.conn_status.pack(side="left", padx=10)

        # --- Cache ---
        cache_frame = ttk.LabelFrame(tab, text="  Cache  ", padding=15)
        cache_frame.pack(fill="x", padx=15, pady=10)

        self.cache_status_label = ttk.Label(cache_frame, text="")
        self.cache_status_label.pack(anchor="w")

        btns = ttk.Frame(cache_frame)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="\U0001f504  Rafra\u00eechir les jeux",
                   command=self._refresh_games).pack(side="left", padx=(0, 5))
        self.fetch_tags_btn = ttk.Button(btns, text="\U0001f3f7  R\u00e9cup\u00e9rer les tags",
                                          command=self._fetch_tags_start)
        self.fetch_tags_btn.pack(side="left", padx=5)

        # Progress
        self.tag_progress_frame = ttk.Frame(cache_frame)
        self.tag_progress_bar = ttk.Progressbar(self.tag_progress_frame, mode="determinate")
        self.tag_progress_bar.pack(fill="x")
        self.tag_progress_label = ttk.Label(self.tag_progress_frame, text="",
                                             font=("Segoe UI", 8))
        self.tag_progress_label.pack(anchor="w")
        # Hidden by default — shown during tag fetch

        self._update_cache_status()

        # --- Source des tags ---
        tags_src = ttk.LabelFrame(tab, text="  Source des tags  ", padding=15)
        tags_src.pack(fill="x", padx=15, pady=10)

        ttk.Label(tags_src,
                  text="Quel type de tags utiliser pour les filtres et l'affichage ?",
                  font=("Segoe UI", 9),
                  foreground=self.COLORS["text_dim"]).pack(anchor="w", pady=(0, 8))

        self.tag_source_var = tk.StringVar(value=self.config.get("tag_source", "genres"))
        ttk.Radiobutton(tags_src, text="Genres officiels Steam  (Action, RPG, Aventure…)",
                        variable=self.tag_source_var, value="genres",
                        command=self._save_tag_source).pack(anchor="w", pady=2)
        ttk.Radiobutton(tags_src, text="Tags de la communauté  (Western, Isométrique, Roguelite…)",
                        variable=self.tag_source_var, value="community",
                        command=self._save_tag_source).pack(anchor="w", pady=2)
        ttk.Label(tags_src,
                  text="\u26a0  Changer la source nécessite de relancer « Récupérer les tags ».",
                  font=("Segoe UI", 8),
                  foreground=self.COLORS["orange"]).pack(anchor="w", pady=(6, 0))

        return tab

    def _save_tag_source(self):
        self.config["tag_source"] = self.tag_source_var.get()
        self.data_mgr.save_config(self.config)
        self.tag_vars.clear()
        self._collect_all_tags()
        self._rebuild_tag_checkboxes()
        self._update_eligible_count()
        self._update_cache_status()

    # =========================================================================
    # Roulette Logic
    # =========================================================================

    def _get_eligible_games(self):
        games = self.cache.get("games", {})
        active_tags = {tag for tag, var in self.tag_vars.items() if var.get()}

        eligible = []
        for appid_str, game in games.items():
            if int(appid_str) in self.ignored_ids:
                continue
            if active_tags:
                game_tags = set(game.get(self._tag_field(), []))
                if not game_tags.intersection(active_tags):
                    continue
            eligible.append(game)
        return eligible

    def _spin_roulette(self):
        if not self.cache.get("games"):
            self.roulette_status.config(
                text="Aucun jeu en cache. Allez dans Param\u00e8tres pour charger vos jeux.",
                foreground=self.COLORS["red"])
            return

        eligible = self._get_eligible_games()
        if not eligible:
            self._hide_game_display()
            self.roulette_status.config(
                text="Aucun jeu ne correspond \u00e0 vos filtres.",
                foreground=self.COLORS["red"])
            return

        chosen = random.choice(eligible)
        self._animate_spin(eligible, chosen, 0)

    def _animate_spin(self, eligible, chosen, step):
        if step < 8:
            temp = random.choice(eligible)
            self.game_name_label.config(text=temp["name"])
            self.image_label.config(image="", text="")
            self.playtime_label.config(text="")
            for w in self.tags_frame.winfo_children():
                w.destroy()
            self.desc_label.config(text="")
            self.review_label.config(text="")
            self.store_link.config(text="")
            self._show_action_buttons()
            delay = 30 + step * 25
            self.root.after(delay, lambda: self._animate_spin(eligible, chosen, step + 1))
        else:
            self._display_game(chosen)

    def _display_game(self, game):
        self.current_game = game
        self._show_action_buttons()

        self.game_name_label.config(text=game.get("name", "Inconnu"))

        minutes = game.get("playtime_minutes", 0)
        if minutes >= 60:
            self.playtime_label.config(text=f"\u23f1  {minutes / 60:.1f} heures de jeu")
        elif minutes > 0:
            self.playtime_label.config(text=f"\u23f1  {minutes} minutes de jeu")
        else:
            self.playtime_label.config(text="\u23f1  Jamais jou\u00e9")

        # Tags as badges
        for w in self.tags_frame.winfo_children():
            w.destroy()
        tags = game.get(self._tag_field(), [])
        for tag in tags:
            lbl = tk.Label(self.tags_frame, text=f" {tag} ",
                           font=("Segoe UI", 8), bg=self.COLORS["bg2"],
                           fg=self.COLORS["accent"], padx=4, pady=1)
            lbl.pack(side="left", padx=2, pady=1)

        # Short description
        desc = game.get("short_description", "") or ""
        desc = re.sub(r'<br\s*/?>', '\n', desc, flags=re.IGNORECASE)
        desc = re.sub(r'<[^>]+>', '', desc)
        desc = html.unescape(desc).strip()
        needs_fetch = not desc or not game.get("review_score_desc")
        if desc:
            self.desc_label.config(text=desc)
        elif self.api:
            self.desc_label.config(text="Chargement…")
        else:
            self.desc_label.config(text="")

        # Review score
        review_desc = game.get("review_score_desc", "")
        total_pos = game.get("total_positive", 0)
        total_neg = game.get("total_negative", 0)
        if review_desc:
            total = total_pos + total_neg
            pct = int(total_pos / total * 100) if total > 0 else 0
            color = self.COLORS["green"] if pct >= 70 else (
                self.COLORS["orange"] if pct >= 40 else self.COLORS["red"])
            self.review_label.config(
                text=f"{review_desc}  —  {pct}% positifs ({total_pos:,}/{total:,})",
                fg=color)
        else:
            self.review_label.config(text="")

        # Fetch missing data in background
        if needs_fetch and self.api:
            threading.Thread(target=self._fetch_description,
                             args=(game,), daemon=True).start()

        self.store_link.config(text="Voir sur Steam \u2197")
        self.roulette_status.config(text="")

        # Load image in background
        if HAS_PIL and self.api:
            appid = game["appid"]
            threading.Thread(target=self._load_game_image, args=(appid,), daemon=True).start()

    def _load_game_image(self, appid):
        try:
            img_path = self.data_mgr.get_image_path(appid)
            if os.path.exists(img_path):
                img = Image.open(img_path)
            else:
                img_data = self.api.download_image(appid)
                if img_data:
                    self.data_mgr.save_image(appid, img_data)
                    img = Image.open(io.BytesIO(img_data))
                else:
                    return
            img = img.resize((460, 215), Image.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            self.root.after(0, lambda: self._set_game_image(photo, appid))
        except Exception as e:
            logger.debug(f"Image load failed for {appid}: {e}")

    def _set_game_image(self, photo, appid):
        if self.current_game and self.current_game["appid"] == appid:
            self.current_photo = photo
            self.image_label.config(image=photo)

    def _fetch_description(self, game):
        appid = game["appid"]
        try:
            details = self.api.get_app_details(appid)
            if details:
                desc = details.get("short_description", "")
                game["short_description"] = desc
                if not game.get("genres"):
                    game["genres"] = details.get("genres", [])
                    game["categories"] = details.get("categories", [])
                game["tags_fetched"] = True
            review = self.api.get_review_summary(appid)
            if review:
                game["review_score_desc"] = review["review_score_desc"]
                game["total_positive"] = review["total_positive"]
                game["total_negative"] = review["total_negative"]
            self.data_mgr.save_cache(self.cache)
            self.root.after(0, lambda: self._set_details_ui(game))
        except Exception as e:
            logger.debug(f"Detail fetch failed for {game.get('name')}: {e}")
            self.root.after(0, lambda: self._set_details_ui(game))

    def _set_details_ui(self, game):
        if not self.current_game or self.current_game["appid"] != game["appid"]:
            return
        # Description
        desc = game.get("short_description", "") or ""
        desc = re.sub(r'<br\s*/?>', '\n', desc, flags=re.IGNORECASE)
        desc = re.sub(r'<[^>]+>', '', desc)
        desc = html.unescape(desc).strip()
        self.desc_label.config(text=desc)
        # Review
        review_desc = game.get("review_score_desc", "")
        total_pos = game.get("total_positive", 0)
        total_neg = game.get("total_negative", 0)
        if review_desc:
            total = total_pos + total_neg
            pct = int(total_pos / total * 100) if total > 0 else 0
            color = self.COLORS["green"] if pct >= 70 else (
                self.COLORS["orange"] if pct >= 40 else self.COLORS["red"])
            self.review_label.config(
                text=f"{review_desc}  \u2014  {pct}% positifs ({total_pos:,}/{total:,})",
                fg=color)
        # Tags (may have been fetched)
        for w in self.tags_frame.winfo_children():
            w.destroy()
        for tag in game.get(self._tag_field(), []):
            lbl = tk.Label(self.tags_frame, text=f" {tag} ",
                           font=("Segoe UI", 8), bg=self.COLORS["bg2"],
                           fg=self.COLORS["accent"], padx=4, pady=1)
            lbl.pack(side="left", padx=2, pady=1)

    def _launch_game(self):
        if self.current_game:
            webbrowser.open(f"steam://rungameid/{self.current_game['appid']}")
            self.roulette_status.config(
                text="Bon jeu ! \U0001f3ae", foreground=self.COLORS["green"])

    def _ignore_current(self):
        if not self.current_game:
            return
        appid = self.current_game["appid"]
        name = self.current_game.get("name", "")
        self.ignored_ids.add(appid)
        self.data_mgr.save_ignored(list(self.ignored_ids))
        self.roulette_status.config(
            text=f"'{name}' ajout\u00e9 aux jeux ignor\u00e9s.",
            foreground=self.COLORS["text_dim"])
        self._rebuild_ignored_list()
        self._update_eligible_count()
        self._spin_roulette()

    def _open_store_page(self, event=None):
        if self.current_game:
            webbrowser.open(
                f"steam://store/{self.current_game['appid']}")

    def _hide_game_display(self):
        self.image_label.config(image="", text="")
        self.game_name_label.config(text="")
        self.playtime_label.config(text="")
        for w in self.tags_frame.winfo_children():
            w.destroy()
        self.desc_label.config(text="")
        self.review_label.config(text="")
        self.store_link.config(text="")
        for btn in (self.play_btn, self.next_btn, self.maybe_btn, self.ignore_btn):
            btn.pack_forget()

    def _show_action_buttons(self):
        for btn in (self.play_btn, self.next_btn, self.maybe_btn, self.ignore_btn):
            btn.pack_forget()
        self.play_btn.pack(side="left", padx=5, ipady=5, ipadx=10)
        self.next_btn.pack(side="left", padx=5, ipady=5, ipadx=10)
        self.maybe_btn.pack(side="left", padx=5, ipady=5, ipadx=10)
        self.ignore_btn.pack(side="left", padx=5, ipady=5, ipadx=10)

    # =========================================================================
    # Filters
    # =========================================================================

    def _tag_field(self):
        """Champ du cache à utiliser pour les tags selon le paramètre tag_source."""
        return "community_tags" if self.config.get("tag_source") == "community" else "genres"

    def _tag_fetched_field(self):
        """Flag indiquant si les tags ont été récupérés pour la source courante."""
        return "community_tags_fetched" if self.config.get("tag_source") == "community" else "tags_fetched"

    def _collect_all_tags(self):
        self.all_tags = set()
        field = self._tag_field()
        for game in self.cache.get("games", {}).values():
            for g in game.get(field, []):
                self.all_tags.add(g)

    def _rebuild_tag_checkboxes(self, filter_text=""):
        for w in self.tags_scroll.inner.winfo_children():
            w.destroy()

        games = self.cache.get("games", {})
        sorted_tags = sorted(self.all_tags, key=str.lower)

        for tag in sorted_tags:
            if filter_text and filter_text.lower() not in tag.lower():
                continue
            field = self._tag_field()
            count = sum(1 for g in games.values()
                        if tag in g.get(field, []) and int(g["appid"]) not in self.ignored_ids)
            if tag not in self.tag_vars:
                var = tk.BooleanVar(value=False)
                var.trace_add("write", lambda *_: self._on_tag_filter_changed())
                self.tag_vars[tag] = var
            ttk.Checkbutton(self.tags_scroll.inner, text=f"{tag}  ({count})",
                            variable=self.tag_vars[tag]).pack(anchor="w", pady=1, padx=5)

        self._update_filter_count()

    def _filter_tag_list(self, *_):
        self._rebuild_tag_checkboxes(self.tag_search_var.get())

    def _select_all_tags(self):
        for v in self.tag_vars.values():
            v.set(True)

    def _deselect_all_tags(self):
        for v in self.tag_vars.values():
            v.set(False)

    def _on_tag_filter_changed(self):
        self._update_filter_count()
        self._update_eligible_count()

    def _update_filter_count(self):
        active = sum(1 for v in self.tag_vars.values() if v.get())
        eligible = len(self._get_eligible_games())
        if active == 0:
            self.filter_count_label.config(
                text=f"Aucun filtre \u2014 {eligible} jeux \u00e9ligibles")
        else:
            self.filter_count_label.config(
                text=f"{active} tag(s) actif(s) \u2014 {eligible} jeux \u00e9ligibles")

    def _update_eligible_count(self):
        eligible = len(self._get_eligible_games())
        total = len(self.cache.get("games", {}))
        ignored = len(self.ignored_ids)
        active_tags = sum(1 for v in self.tag_vars.values() if v.get())
        parts = [f"{eligible}/{total} jeux \u00e9ligibles"]
        if ignored:
            parts.append(f"{ignored} ignor\u00e9(s)")
        if active_tags:
            parts.append(f"{active_tags} tag(s) actif(s)")
        self.eligible_label.config(text="  \u2022  ".join(parts))

    # =========================================================================
    # Ignored List
    # =========================================================================

    def _rebuild_ignored_list(self):
        for w in self.ignored_scroll.inner.winfo_children():
            w.destroy()

        games = self.cache.get("games", {})
        items = []
        for appid in self.ignored_ids:
            game = games.get(str(appid), {})
            name = game.get("name", f"App {appid}")
            items.append((appid, name))
        items.sort(key=lambda x: x[1].lower())

        self.ignored_count_label.config(text=f"Jeux ignor\u00e9s ({len(items)})")

        for appid, name in items:
            row = ttk.Frame(self.ignored_scroll.inner)
            row.pack(fill="x", pady=2, padx=5)
            ttk.Label(row, text=name, font=("Segoe UI", 10)).pack(side="left", fill="x",
                                                                    expand=True)
            ttk.Button(row, text="Retirer",
                       command=lambda a=appid: self._unignore(a)).pack(side="right")

    def _unignore(self, appid):
        self.ignored_ids.discard(appid)
        self.data_mgr.save_ignored(list(self.ignored_ids))
        self._rebuild_ignored_list()
        self._update_eligible_count()

    def _clear_all_ignored(self):
        if not self.ignored_ids:
            return
        if messagebox.askyesno(
                "Confirmer",
                f"Retirer les {len(self.ignored_ids)} jeux de la liste des ignor\u00e9s ?"):
            self.ignored_ids.clear()
            self.data_mgr.save_ignored([])
            self._rebuild_ignored_list()
            self._update_eligible_count()

    # =========================================================================
    # Maybe List
    # =========================================================================

    def _build_maybe_tab(self):
        tab = ttk.Frame(self.notebook)

        top = ttk.Frame(tab)
        top.pack(fill="x", padx=15, pady=15)
        self.maybe_count_label = ttk.Label(top, text="", font=("Segoe UI", 11, "bold"))
        self.maybe_count_label.pack(side="left")
        ttk.Button(top, text="Tout retirer", style="Red.TButton",
                   command=self._clear_all_maybe).pack(side="right")

        self.maybe_scroll = ScrollableFrame(tab)
        self.maybe_scroll.pack(fill="both", expand=True, padx=15, pady=(0, 15))

        self._rebuild_maybe_list()
        return tab

    def _rebuild_maybe_list(self):
        for w in self.maybe_scroll.inner.winfo_children():
            w.destroy()

        games = self.cache.get("games", {})
        items = []
        for appid in self.maybe_ids:
            game = games.get(str(appid), {})
            name = game.get("name", f"App {appid}")
            genres = game.get("genres", [])
            items.append((appid, name, genres))
        items.sort(key=lambda x: x[1].lower())

        self.maybe_count_label.config(text=f"Peut-\u00eatre ({len(items)})")

        for appid, name, genres in items:
            row = ttk.Frame(self.maybe_scroll.inner)
            row.pack(fill="x", pady=2, padx=5)
            info = ttk.Frame(row)
            info.pack(side="left", fill="x", expand=True)
            ttk.Label(info, text=name, font=("Segoe UI", 10)).pack(anchor="w")
            if genres:
                ttk.Label(info, text="  \u2022  ".join(genres),
                          font=("Segoe UI", 8),
                          foreground=self.COLORS["text_dim"]).pack(anchor="w")
            btn_frame = ttk.Frame(row)
            btn_frame.pack(side="right")
            ttk.Button(btn_frame, text="\U0001f3ae",
                       command=lambda a=appid: webbrowser.open(
                           f"steam://rungameid/{a}")).pack(side="left", padx=2)
            ttk.Button(btn_frame, text="Retirer",
                       command=lambda a=appid: self._unmaybe(a)).pack(side="left", padx=2)

    def _maybe_current(self):
        if not self.current_game:
            return
        appid = self.current_game["appid"]
        name = self.current_game.get("name", "")
        if appid in self.maybe_ids:
            self.roulette_status.config(
                text=f"'{name}' est d\u00e9j\u00e0 dans la liste peut-\u00eatre.",
                foreground=self.COLORS["text_dim"])
            return
        self.maybe_ids.add(appid)
        self.data_mgr.save_maybe(list(self.maybe_ids))
        self.roulette_status.config(
            text=f"'{name}' ajout\u00e9 \u00e0 la liste peut-\u00eatre.",
            foreground=self.COLORS["orange"])
        self._rebuild_maybe_list()

    def _unmaybe(self, appid):
        self.maybe_ids.discard(appid)
        self.data_mgr.save_maybe(list(self.maybe_ids))
        self._rebuild_maybe_list()

    def _clear_all_maybe(self):
        if not self.maybe_ids:
            return
        if messagebox.askyesno(
                "Confirmer",
                f"Retirer les {len(self.maybe_ids)} jeux de la liste peut-\u00eatre ?"):
            self.maybe_ids.clear()
            self.data_mgr.save_maybe([])
            self._rebuild_maybe_list()

    # =========================================================================
    # Settings / Connection
    # =========================================================================

    def _toggle_key_visibility(self):
        if self.api_key_entry.cget("show") == "\u2022":
            self.api_key_entry.config(show="")
            self.show_key_btn.config(text="\U0001f512")
        else:
            self.api_key_entry.config(show="\u2022")
            self.show_key_btn.config(text="\U0001f441")

    def _save_and_connect(self):
        api_key = self.api_key_var.get().strip()
        steam_id_input = self.steam_id_var.get().strip()

        if not api_key:
            self.conn_status.config(text="\u274c Cl\u00e9 API requise",
                                    foreground=self.COLORS["red"])
            return
        if not steam_id_input:
            self.conn_status.config(text="\u274c Steam ID requis",
                                    foreground=self.COLORS["red"])
            return

        self.conn_status.config(text="Connexion\u2026", foreground=self.COLORS["text_dim"])
        self.root.update()

        # Resolve Steam ID
        self.api = SteamAPI(api_key, "")
        resolved = self._resolve_steam_id(steam_id_input)
        if not resolved:
            self.conn_status.config(text="\u274c Steam ID invalide",
                                    foreground=self.COLORS["red"])
            return

        self.config["api_key"] = api_key
        self.config["steam_id"] = resolved
        self.data_mgr.save_config(self.config)
        self.api = SteamAPI(api_key, resolved)

        ok, msg = self.api.test_connection()
        if ok:
            self.conn_status.config(text=f"\u2705 {msg}", foreground=self.COLORS["green"])
            self._refresh_games()
        else:
            self.conn_status.config(text=f"\u274c {msg}", foreground=self.COLORS["red"])

    def _resolve_steam_id(self, raw):
        # Direct Steam64 ID
        if raw.isdigit() and len(raw) == 17:
            return raw

        # Full profile URL
        if "steamcommunity.com" in raw:
            parts = raw.rstrip("/").split("/")
            if "profiles" in parts:
                idx = parts.index("profiles")
                if idx + 1 < len(parts) and parts[idx + 1].isdigit():
                    return parts[idx + 1]
            if "id" in parts:
                idx = parts.index("id")
                if idx + 1 < len(parts):
                    try:
                        return self.api.resolve_vanity_url(parts[idx + 1])
                    except Exception:
                        return None

        # Try as vanity name
        try:
            resolved = self.api.resolve_vanity_url(raw)
            if resolved:
                return resolved
        except Exception:
            pass

        if raw.isdigit():
            return raw
        return None

    # =========================================================================
    # Cache / Tag Fetching
    # =========================================================================

    def _refresh_games(self):
        if not self.api:
            return
        if self._is_fetching:
            messagebox.showinfo("Info",
                                "Arr\u00eatez d'abord la r\u00e9cup\u00e9ration des tags.")
            return

        self.cache_status_label.config(text="R\u00e9cup\u00e9ration des jeux\u2026")
        self.root.update()

        def worker():
            try:
                games_list = self.api.get_owned_games()
                self.root.after(0, lambda: self._on_games_refreshed(games_list))
            except Exception as e:
                self.root.after(0, lambda: self.cache_status_label.config(
                    text=f"\u274c {e}"))

        threading.Thread(target=worker, daemon=True).start()

    def _on_games_refreshed(self, games_list):
        existing = self.cache.get("games", {})
        for g in games_list:
            key = str(g["appid"])
            if key in existing:
                existing[key]["name"] = g.get("name", existing[key].get("name", ""))
                existing[key]["playtime_minutes"] = g.get("playtime_forever", 0)
            else:
                existing[key] = {
                    "appid": g["appid"],
                    "name": g.get("name", f"App {g['appid']}"),
                    "playtime_minutes": g.get("playtime_forever", 0),
                    "genres": [],
                    "categories": [],
                    "short_description": "",
                    "tags_fetched": False,
                }
        self.cache["games"] = existing
        self.cache["last_updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.data_mgr.save_cache(self.cache)

        self._collect_all_tags()
        self._rebuild_tag_checkboxes()
        self._update_cache_status()
        self._update_eligible_count()

        unfetched = sum(1 for g in existing.values()
                       if not g.get("tags_fetched") or not g.get("short_description"))
        if unfetched:
            self.cache_status_label.config(
                text=f"\u2705 {len(existing)} jeux charg\u00e9s. "
                     f"{unfetched} d\u00e9tails \u00e0 r\u00e9cup\u00e9rer.")
        else:
            self.cache_status_label.config(
                text=f"\u2705 {len(existing)} jeux charg\u00e9s, tags \u00e0 jour.")

    def _fetch_tags_start(self):
        if self._is_fetching:
            self._cancel_fetch.set()
            return
        if not self.api:
            return

        games = self.cache.get("games", {})
        tag_source = self.config.get("tag_source", "genres")
        fetched_flag = self._tag_fetched_field()
        if tag_source == "community":
            # Retente aussi les jeux dont le fetch a échoué (community_tags vide)
            unfetched = [g for g in games.values() if not g.get("community_tags")]
        else:
            unfetched = [g for g in games.values()
                         if not g.get(fetched_flag) or not g.get("short_description")]
        if not unfetched:
            self.cache_status_label.config(text="Tous les tags sont d\u00e9j\u00e0 \u00e0 jour.")
            return

        self._is_fetching = True
        self._cancel_fetch.clear()
        self.fetch_tags_btn.config(text="\u23f9  Arr\u00eater")
        self.tag_progress_frame.pack(fill="x", pady=(10, 0))
        self.tag_progress_bar["value"] = 0
        self.tag_progress_bar["maximum"] = len(unfetched)

        completed_count = [0]
        lock = threading.Lock()
        total = len(unfetched)

        # Rate limiter global : max 1 requête toutes les 500 ms (2 req/s)
        # _next_req_time = moment auquel la prochaine requête est autorisée
        _next_req_time = [0.0]
        _rate_lock = threading.Lock()
        MIN_INTERVAL = 0.5

        def _throttled_get(appid):
            with _rate_lock:
                now = time.monotonic()
                wait = _next_req_time[0] - now
                if wait > 0:
                    time.sleep(wait)
                # Réserve le prochain créneau avant de libérer le lock
                _next_req_time[0] = time.monotonic() + MIN_INTERVAL
            if tag_source == "community":
                return self.api.get_community_tags(appid)
            return self.api.get_app_details(appid)

        def fetch_one(game):
            appid = game["appid"]
            name = game.get("name", f"appid:{appid}")
            if self._cancel_fetch.is_set():
                logger.debug(f"[fetch] annulé avant démarrage — {name}")
                return
            retries = 0
            while retries < 3:
                if self._cancel_fetch.is_set():
                    return
                try:
                    logger.debug(f"[fetch] début — {name} (appid={appid}, tentative={retries+1})")
                    result = _throttled_get(appid)
                    if tag_source == "community":
                        game["community_tags"] = result or []
                        logger.debug(f"[fetch] OK — {name} tags={game['community_tags'][:3]}")
                    else:
                        if result:
                            game["genres"] = result["genres"]
                            game["categories"] = result["categories"]
                            game["short_description"] = result.get("short_description", "")
                            logger.debug(f"[fetch] OK — {name} genres={result['genres']}")
                        else:
                            logger.debug(f"[fetch] pas de détails retournés — {name}")
                    game[fetched_flag] = True
                    break
                except Exception as e:
                    status = getattr(getattr(e, 'response', None), 'status_code', None)
                    logger.warning(f"[fetch] erreur {status} — {name}: {e}")
                    if status == 429:
                        retries += 1
                        wait = 15 * retries  # 15s, 30s, 45s
                        logger.info(f"[fetch] rate-limit 429, attente {wait}s avant retry — {name}")
                        # Attente interruptible par le bouton Arrêter
                        deadline = time.monotonic() + wait
                        while time.monotonic() < deadline:
                            if self._cancel_fetch.is_set():
                                return
                            time.sleep(0.5)
                    else:
                        game[fetched_flag] = True
                        break
            # Si les 3 tentatives 429 sont épuisées : on laisse fetched_flag=False
            # → le jeu sera relancé au prochain appui sur "Récupérer les tags"
            if retries >= 3:
                logger.warning(f"[fetch] abandon après 3 tentatives 429 — {name} (sera réessayé)")

            with lock:
                completed_count[0] += 1
                count = completed_count[0]
                self.root.after(0, lambda c=count, n=name:
                                self._update_tag_progress(c, total, n))
                if count % 20 == 0:
                    logger.info(f"[fetch] progression sauvegardée ({count}/{total})")
                    self.data_mgr.save_cache(self.cache)

        def worker():
            logger.info(f"[fetch] démarrage — {total} jeux, throttle={MIN_INTERVAL}s (~{1/MIN_INTERVAL:.1f} req/s)")
            with ThreadPoolExecutor(max_workers=4) as executor:
                futures = {executor.submit(fetch_one, game): game for game in unfetched}
                for future in as_completed(futures):
                    if self._cancel_fetch.is_set():
                        logger.info("[fetch] annulation demandée, arrêt du pool")
                        executor.shutdown(wait=False, cancel_futures=True)
                        break
                    try:
                        future.result()
                    except Exception as e:
                        logger.error(f"[fetch] erreur inattendue dans le pool: {e}", exc_info=True)

            logger.info(f"[fetch] terminé — {completed_count[0]}/{total} traités")
            self.data_mgr.save_cache(self.cache)
            self.root.after(0, self._on_tags_fetch_done)

        threading.Thread(target=worker, daemon=True).start()

    def _update_tag_progress(self, current, total, name):
        self.tag_progress_bar["value"] = current
        self.tag_progress_label.config(text=f"{current}/{total} \u2014 {name}")

    def _on_tags_fetch_done(self):
        self._is_fetching = False
        self.fetch_tags_btn.config(text="\U0001f3f7  R\u00e9cup\u00e9rer les tags")
        self.tag_progress_frame.pack_forget()
        self._collect_all_tags()
        self._rebuild_tag_checkboxes()
        self._update_cache_status()
        self._update_eligible_count()

        if self._cancel_fetch.is_set():
            self.cache_status_label.config(
                text="R\u00e9cup\u00e9ration interrompue. Progression sauvegard\u00e9e.")
        else:
            self.cache_status_label.config(
                text="\u2705 Tous les tags ont \u00e9t\u00e9 r\u00e9cup\u00e9r\u00e9s !")

    def _update_cache_status(self):
        games = self.cache.get("games", {})
        total = len(games)
        with_tags = sum(1 for g in games.values() if g.get(self._tag_fetched_field()))
        last = self.cache.get("last_updated", "Jamais")
        self.cache_status_label.config(
            text=f"{total} jeux en cache, {with_tags} avec tags \u2022 MaJ : {last}")

    # =========================================================================
    # Lifecycle
    # =========================================================================

    def _on_closing(self):
        self._cancel_fetch.set()
        self.data_mgr.save_cache(self.cache)
        self.data_mgr.save_ignored(list(self.ignored_ids))
        self.data_mgr.save_maybe(list(self.maybe_ids))
        self.root.destroy()

    def run(self):
        self.root.mainloop()
