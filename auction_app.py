import os
import json
import random
import shutil
import textwrap
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime

APP_TITLE = "Auction Manager"
POSITIONS = ["Goalkeeper", "Defender", "Midfielder", "Striker"]
BATCHES = ["Alumni", "20ᵗʰ", "21ˢᵗ", "22ⁿᵈ", "23ʳᵈ", "24ᵗʰ", "25ᵗʰ", "26ᵗʰ"]
BID_STEP = 5

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "auction_data")
PHOTO_DIR = os.path.join(DATA_DIR, "photos")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")
os.makedirs(PHOTO_DIR, exist_ok=True)
os.makedirs(EXPORT_DIR, exist_ok=True)

try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None


def safe_filename(name: str) -> str:
    cleaned = "".join(c for c in name if c.isalnum() or c in (" ", "_", "-")).strip()
    return cleaned.replace(" ", "_") or "auction"


def make_simple_pdf(path, auction):
    # Small dependency-free PDF writer. Supports simple ASCII/Latin text. Unicode superscripts are normalized.
    def clean(s):
        rep = {"ᵗʰ": "th", "ˢᵗ": "st", "ⁿᵈ": "nd", "ʳᵈ": "rd"}
        s = str(s)
        for k, v in rep.items():
            s = s.replace(k, v)
        return s.encode("latin-1", "replace").decode("latin-1")

    lines = []
    lines.append(f"Auction Result: {auction.get('auction_name','')}")
    lines.append(f"Exported: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append("")
    for team in auction["teams"]:
        lines.append(f"Team: {team['name']}")
        lines.append(f"Captain: {team.get('captain','')}")
        lines.append(f"Manager: {team.get('manager','')}")
        lines.append(f"Remaining Balance: {team.get('wallet',0)}")
        lines.append("Players:")
        bought = team.get("players", [])
        if bought:
            for i, p in enumerate(bought, 1):
                lines.append(f"  {i}. {p['name']} | {p.get('batch','')} | {p.get('position','')} | Amount: {p.get('sold_amount',0)}")
        else:
            lines.append("  No players bought")
        lines.append("")

    wrapped = []
    for line in lines:
        wrapped.extend(textwrap.wrap(clean(line), width=92) or [""])

    pages = [wrapped[i:i+45] for i in range(0, len(wrapped), 45)] or [[]]
    objects = []

    def pdf_escape(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    # Object 1 catalog, object 2 pages. Later page/content/font.
    objects.append("<< /Type /Catalog /Pages 2 0 R >>")
    kids = []
    font_obj_num = 3 + len(pages) * 2
    for idx, page_lines in enumerate(pages):
        page_obj_num = 3 + idx * 2
        content_obj_num = page_obj_num + 1
        kids.append(f"{page_obj_num} 0 R")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 {font_obj_num} 0 R >> >> /Contents {content_obj_num} 0 R >>")
        content = ["BT", "/F1 11 Tf", "50 800 Td", "14 TL"]
        for line in page_lines:
            content.append(f"({pdf_escape(line)}) Tj")
            content.append("T*")
        content.append("ET")
        stream = "\n".join(content)
        objects.append(f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream")
    pages_obj = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >>"
    objects.insert(1, pages_obj)
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n{obj}\nendobj\n".encode("latin-1"))
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode("latin-1"))
    with open(path, "wb") as f:
        f.write(out)


class AuctionApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1200x720")
        self.minsize(1050, 650)
        self.auction = None
        self.current_player = None
        self.bid_history = []
        self.sale_history = []
        self.fresh_queue = []
        self.skipped_queue = []
        self.photo_cache = None
        self.show_setup()

    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    def show_setup(self):
        self.clear()
        self.setup_players = []
        self.selected_photo = ""
        root = ttk.Frame(self, padding=12)
        root.pack(fill="both", expand=True)

        title = ttk.Label(root, text="Auction Setup", font=("Arial", 18, "bold"))
        title.pack(anchor="w")

        top = ttk.LabelFrame(root, text="Auction Information", padding=10)
        top.pack(fill="x", pady=8)
        ttk.Label(top, text="Auction Name").grid(row=0, column=0, sticky="w", padx=4, pady=4)
        self.auction_name_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.auction_name_var, width=35).grid(row=0, column=1, sticky="w", padx=4)
        ttk.Label(top, text="Number of Teams").grid(row=0, column=2, sticky="w", padx=4)
        self.team_count_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.team_count_var, width=10).grid(row=0, column=3, sticky="w", padx=4)
        ttk.Button(top, text="Generate Team Fields", command=self.generate_team_fields).grid(row=0, column=4, padx=8)
        ttk.Label(top, text="Equal Wallet Amount").grid(row=0, column=5, sticky="w", padx=4)
        self.wallet_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.wallet_var, width=12).grid(row=0, column=6, sticky="w", padx=4)

        self.team_frame = ttk.LabelFrame(root, text="Teams", padding=10)
        self.team_frame.pack(fill="x", pady=8)
        self.team_fields = []
        ttk.Label(self.team_frame, text="Enter team count and click Generate Team Fields.").pack(anchor="w")

        main = ttk.Frame(root)
        main.pack(fill="both", expand=True)
        player_box = ttk.LabelFrame(main, text="Add Players", padding=10)
        player_box.pack(side="left", fill="y", padx=(0,8))
        ttk.Label(player_box, text="Player Name").grid(row=0, column=0, sticky="w", pady=3)
        self.player_name_var = tk.StringVar()
        ttk.Entry(player_box, textvariable=self.player_name_var, width=28).grid(row=0, column=1, pady=3)
        ttk.Label(player_box, text="Position").grid(row=1, column=0, sticky="w", pady=3)
        self.position_var = tk.StringVar(value=POSITIONS[0])
        ttk.Combobox(player_box, textvariable=self.position_var, values=POSITIONS, state="readonly", width=25).grid(row=1, column=1, pady=3)
        ttk.Label(player_box, text="Batch").grid(row=2, column=0, sticky="w", pady=3)
        self.batch_var = tk.StringVar(value=BATCHES[0])
        ttk.Combobox(player_box, textvariable=self.batch_var, values=BATCHES, state="readonly", width=25).grid(row=2, column=1, pady=3)
        ttk.Button(player_box, text="Choose Photo (Optional)", command=self.choose_photo).grid(row=3, column=0, columnspan=2, sticky="ew", pady=5)
        self.photo_label = ttk.Label(player_box, text="No photo selected")
        self.photo_label.grid(row=4, column=0, columnspan=2, sticky="w")
        ttk.Button(player_box, text="Add Player", command=self.add_player).grid(row=5, column=0, columnspan=2, sticky="ew", pady=10)
        ttk.Button(player_box, text="Save & Start Auction", command=self.save_and_start).grid(row=6, column=0, columnspan=2, sticky="ew", pady=10)

        list_box = ttk.LabelFrame(main, text="Player List Preview", padding=10)
        list_box.pack(side="left", fill="both", expand=True)
        self.player_tree = ttk.Treeview(list_box, columns=("name","position","batch"), show="headings", height=15)
        self.player_tree.heading("name", text="Name")
        self.player_tree.heading("position", text="Position")
        self.player_tree.heading("batch", text="Batch")
        self.player_tree.pack(fill="both", expand=True)

    def generate_team_fields(self):
        for w in self.team_frame.winfo_children():
            w.destroy()
        self.team_fields = []
        try:
            count = int(self.team_count_var.get())
            if count <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid", "Enter a valid positive number of teams.")
            return
        headers = ["Team Name", "Captain", "Manager"]
        for c, h in enumerate(headers):
            ttk.Label(self.team_frame, text=h, font=("Arial", 9, "bold")).grid(row=0, column=c+1, padx=4, pady=2)
        for i in range(count):
            ttk.Label(self.team_frame, text=f"Team {i+1}").grid(row=i+1, column=0, sticky="w", padx=4, pady=3)
            name = tk.StringVar(value=f"Team {i+1}")
            captain = tk.StringVar()
            manager = tk.StringVar()
            ttk.Entry(self.team_frame, textvariable=name, width=22).grid(row=i+1, column=1, padx=4, pady=3)
            ttk.Entry(self.team_frame, textvariable=captain, width=22).grid(row=i+1, column=2, padx=4, pady=3)
            ttk.Entry(self.team_frame, textvariable=manager, width=22).grid(row=i+1, column=3, padx=4, pady=3)
            self.team_fields.append((name, captain, manager))

    def choose_photo(self):
        path = filedialog.askopenfilename(title="Choose Player Photo", filetypes=[("Image Files", "*.png *.jpg *.jpeg *.gif *.bmp"), ("All Files", "*.*")])
        if path:
            self.selected_photo = path
            self.photo_label.config(text=os.path.basename(path))

    def add_player(self):
        name = self.player_name_var.get().strip()
        if not name:
            messagebox.showerror("Missing", "Enter player name.")
            return
        photo_path = ""
        if self.selected_photo:
            ext = os.path.splitext(self.selected_photo)[1]
            dest = os.path.join(PHOTO_DIR, f"{safe_filename(name)}_{len(self.setup_players)+1}{ext}")
            try:
                shutil.copy2(self.selected_photo, dest)
                photo_path = dest
            except Exception as e:
                messagebox.showwarning("Photo", f"Could not copy photo. Player will be added without photo.\n{e}")
        p = {"id": len(self.setup_players)+1, "name": name, "position": self.position_var.get(), "batch": self.batch_var.get(), "photo": photo_path, "base_price": 0, "status": "unsold"}
        self.setup_players.append(p)
        self.player_tree.insert("", "end", values=(p["name"], p["position"], p["batch"]))
        self.player_name_var.set("")
        self.selected_photo = ""
        self.photo_label.config(text="No photo selected")

    def save_and_start(self):
        auction_name = self.auction_name_var.get().strip()
        if not auction_name:
            messagebox.showerror("Missing", "Enter auction name.")
            return
        if not self.team_fields:
            messagebox.showerror("Missing", "Generate and fill team fields.")
            return
        try:
            wallet = int(self.wallet_var.get())
            if wallet < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid", "Enter a valid wallet amount.")
            return
        teams = []
        for i, (name, captain, manager) in enumerate(self.team_fields, 1):
            team_name = name.get().strip()
            if not team_name:
                messagebox.showerror("Missing", f"Enter name for Team {i}.")
                return
            teams.append({"id": i, "name": team_name, "captain": captain.get().strip(), "manager": manager.get().strip(), "wallet": wallet, "starting_wallet": wallet, "players": []})
        if not self.setup_players:
            messagebox.showerror("Missing", "Add at least one player.")
            return
        self.auction = {"auction_name": auction_name, "created_at": datetime.now().isoformat(timespec="seconds"), "teams": teams, "players": self.setup_players}
        self.save_auction_file()
        self.fresh_queue = self.auction["players"][:]
        random.shuffle(self.fresh_queue)
        self.skipped_queue = []
        self.sale_history = []
        self.show_auction()

    def save_auction_file(self):
        if not self.auction:
            return
        path = os.path.join(DATA_DIR, f"{safe_filename(self.auction['auction_name'])}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.auction, f, ensure_ascii=False, indent=2)

    def show_auction(self):
        self.clear()
        self.bid_history = []
        root = ttk.Frame(self, padding=8)
        root.pack(fill="both", expand=True)
        ttk.Label(root, text=self.auction["auction_name"], font=("Arial", 16, "bold")).pack(anchor="w")
        body = ttk.Frame(root)
        body.pack(fill="both", expand=True)
        self.left_panel = ttk.LabelFrame(body, text="Current Player", padding=10)
        self.left_panel.pack(side="left", fill="both", expand=False, padx=5)
        self.middle_panel = ttk.LabelFrame(body, text="Bid Control", padding=10)
        self.middle_panel.pack(side="left", fill="both", expand=False, padx=5)
        self.right_panel = ttk.LabelFrame(body, text="Teams Live Dashboard", padding=10)
        self.right_panel.pack(side="left", fill="both", expand=True, padx=5)
        self.load_next_player()
        self.render_middle()
        self.render_right()

    def available_unsold(self):
        return [p for p in self.auction["players"] if p.get("status") != "sold"]

    def load_next_player(self):
        if not self.fresh_queue:
            if self.skipped_queue:
                self.fresh_queue = self.skipped_queue[:]
                random.shuffle(self.fresh_queue)
                self.skipped_queue = []
            else:
                self.current_player = None
                self.render_left()
                return
        self.current_player = self.fresh_queue.pop(0)
        self.bid_history = []
        self.render_left()

    def render_left(self):
        for w in self.left_panel.winfo_children():
            w.destroy()
        if not self.current_player:
            ttk.Label(self.left_panel, text="No more players to auction.", font=("Arial", 12)).pack(padx=20, pady=20)
            return
        photo = self.current_player.get("photo")
        if photo and Image and ImageTk and os.path.exists(photo):
            try:
                img = Image.open(photo)
                img.thumbnail((260,260))
                self.photo_cache = ImageTk.PhotoImage(img)
                ttk.Label(self.left_panel, image=self.photo_cache).pack(pady=8)
            except Exception:
                ttk.Label(self.left_panel, text="[Photo unavailable]").pack(pady=8)
        else:
            ttk.Label(self.left_panel, text="No Photo", font=("Arial", 14), width=24).pack(pady=40)
        ttk.Label(self.left_panel, text=self.current_player["name"], font=("Arial", 16, "bold")).pack(pady=4)
        ttk.Label(self.left_panel, text=f"Batch: {self.current_player['batch']}").pack(anchor="w")
        ttk.Label(self.left_panel, text=f"Position: {self.current_player['position']}").pack(anchor="w")
        ttk.Label(self.left_panel, text="Base Price: 0").pack(anchor="w")

    def current_bid(self):
        return len(self.bid_history) * BID_STEP

    def highest_team(self):
        return self.bid_history[-1] if self.bid_history else None

    def render_middle(self):
        for w in self.middle_panel.winfo_children():
            w.destroy()
        bid = self.current_bid()
        team = self.highest_team()
        ttk.Label(self.middle_panel, text=f"Current Bid: {bid}", font=("Arial", 15, "bold")).pack(pady=5)
        ttk.Label(self.middle_panel, text=f"Highest Bidder: {team['name'] if team else 'None'}", font=("Arial", 12)).pack(pady=5)
        btn_frame = ttk.Frame(self.middle_panel)
        btn_frame.pack(fill="x", pady=8)
        next_bid = bid + BID_STEP
        for t in self.auction["teams"]:
            state = "normal" if self.current_player and t["wallet"] >= next_bid else "disabled"
            ttk.Button(btn_frame, text=t["name"], state=state, command=lambda team=t: self.place_bid(team)).pack(fill="x", pady=2)
        ttk.Separator(self.middle_panel).pack(fill="x", pady=8)
        ttk.Button(self.middle_panel, text="Skip Player", command=self.skip_player).pack(fill="x", pady=3)
        ttk.Button(self.middle_panel, text="Undo Last Bid", command=self.undo_bid).pack(fill="x", pady=3)
        ttk.Button(self.middle_panel, text="Sold", command=self.sell_player).pack(fill="x", pady=3)
        ttk.Button(self.middle_panel, text="Undo Last Sold", command=self.undo_sold).pack(fill="x", pady=3)
        ttk.Button(self.middle_panel, text="End Auction", command=self.end_auction).pack(fill="x", pady=18)

    def place_bid(self, team):
        if not self.current_player:
            return
        next_bid = self.current_bid() + BID_STEP
        if team["wallet"] < next_bid:
            messagebox.showwarning("Insufficient Balance", f"{team['name']} does not have enough balance for this bid.")
            return
        self.bid_history.append(team)
        self.render_middle()

    def skip_player(self):
        if not self.current_player:
            return
        self.skipped_queue.append(self.current_player)
        self.current_player = None
        self.load_next_player()
        self.render_middle()

    def undo_bid(self):
        if self.bid_history:
            self.bid_history.pop()
            self.render_middle()

    def sell_player(self):
        if not self.current_player:
            return
        team = self.highest_team()
        amount = self.current_bid()
        if not team:
            messagebox.showwarning("No Bid", "No team has bid for this player yet.")
            return
        if team["wallet"] < amount:
            messagebox.showerror("Insufficient Balance", "Team balance is not enough.")
            return
        player = self.current_player
        player["status"] = "sold"
        player["sold_team_id"] = team["id"]
        player["sold_amount"] = amount
        team["wallet"] -= amount
        team["players"].append({"id": player["id"], "name": player["name"], "position": player["position"], "batch": player["batch"], "sold_amount": amount})
        self.sale_history.append({"player": player, "team": team, "amount": amount})
        self.save_auction_file()
        self.load_next_player()
        self.render_middle()
        self.render_right()

    def undo_sold(self):
        if not self.sale_history:
            return
        sale = self.sale_history.pop()
        player, team, amount = sale["player"], sale["team"], sale["amount"]
        team["wallet"] += amount
        team["players"] = [p for p in team["players"] if p["id"] != player["id"]]
        player["status"] = "unsold"
        player.pop("sold_team_id", None)
        player.pop("sold_amount", None)
        self.fresh_queue.append(player)
        random.shuffle(self.fresh_queue)
        self.save_auction_file()
        self.render_middle()
        self.render_right()

    def render_right(self):
        for w in self.right_panel.winfo_children():
            w.destroy()
        canvas = tk.Canvas(self.right_panel, highlightthickness=0)
        xscroll = ttk.Scrollbar(self.right_panel, orient="horizontal", command=canvas.xview)
        yscroll = ttk.Scrollbar(self.right_panel, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0), window=inner, anchor="nw")
        canvas.configure(xscrollcommand=xscroll.set, yscrollcommand=yscroll.set)
        canvas.pack(side="top", fill="both", expand=True)
        yscroll.pack(side="right", fill="y")
        xscroll.pack(side="bottom", fill="x")
        for col, t in enumerate(self.auction["teams"]):
            box = ttk.LabelFrame(inner, text=t["name"], padding=8)
            box.grid(row=0, column=col, padx=5, pady=5, sticky="n")
            ttk.Label(box, text=f"Captain: {t.get('captain','') or '-'}").pack(anchor="w")
            ttk.Label(box, text=f"Manager: {t.get('manager','') or '-'}").pack(anchor="w")
            ttk.Label(box, text=f"Remaining: {t['wallet']}", font=("Arial", 11, "bold")).pack(anchor="w", pady=6)
            ttk.Label(box, text="Bought Players:").pack(anchor="w")
            for i, p in enumerate(t.get("players", []), 1):
                ttk.Label(box, text=f"{i}. {p['name']} ({p['sold_amount']})", wraplength=155).pack(anchor="w")

    def end_auction(self):
        self.save_auction_file()
        self.show_results()

    def show_results(self):
        self.clear()
        root = ttk.Frame(self, padding=12)
        root.pack(fill="both", expand=True)
        ttk.Label(root, text="Final Auction Result", font=("Arial", 18, "bold")).pack(anchor="w")
        container = ttk.Frame(root)
        container.pack(fill="both", expand=True, pady=8)
        tree = ttk.Treeview(container, columns=("team","captain","manager","player","amount"), show="headings")
        for col, txt in [("team","Team"),("captain","Captain"),("manager","Manager"),("player","Player"),("amount","Amount")]:
            tree.heading(col, text=txt)
            tree.column(col, width=170)
        tree.pack(fill="both", expand=True)
        for t in self.auction["teams"]:
            if t.get("players"):
                for p in t["players"]:
                    tree.insert("", "end", values=(t["name"], t.get("captain",""), t.get("manager",""), p["name"], p["sold_amount"]))
            else:
                tree.insert("", "end", values=(t["name"], t.get("captain",""), t.get("manager",""), "", ""))
        btns = ttk.Frame(root)
        btns.pack(fill="x")
        ttk.Button(btns, text="Export to PDF", command=self.export_pdf).pack(side="left", padx=4)
        ttk.Button(btns, text="Back to Auction", command=self.show_auction).pack(side="left", padx=4)

    def export_pdf(self):
        name = safe_filename(self.auction.get("auction_name", "auction"))
        path = os.path.join(EXPORT_DIR, f"{name}_result.pdf")
        try:
            make_simple_pdf(path, self.auction)
            messagebox.showinfo("Exported", f"PDF exported successfully:\n{path}")
        except Exception as e:
            messagebox.showerror("Export Failed", str(e))


if __name__ == "__main__":
    app = AuctionApp()
    app.mainloop()
