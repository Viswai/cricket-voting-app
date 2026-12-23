"""Loads the players from the CSV file once, at startup, and keeps them in memory."""
import csv

from .config import CATEGORY_IDS


class PlayerStore:
    def __init__(self, path):
        self.names = {}                              # player id -> name
        self.by_category = {c: [] for c in CATEGORY_IDS}   # category -> [ids in CSV order]

        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                pid, name, cat = row["id"].strip(), row["name"].strip(), row["category"].strip()
                if cat not in self.by_category:
                    raise ValueError(f"players.csv: unknown category '{cat}' for {pid}")
                # The same player may appear in several categories (same id, same name).
                if self.names.setdefault(pid, name) != name:
                    raise ValueError(f"players.csv: id '{pid}' has two different names")
                if pid not in self.by_category[cat]:
                    self.by_category[cat].append(pid)

    def name(self, pid):
        return self.names.get(pid, pid)

    def in_category(self, pid, category):
        return pid in self.by_category.get(category, [])

    def list_for(self, category):
        return [{"id": pid, "name": self.names[pid]} for pid in self.by_category[category]]
