import json
import os


class Encyclopedia:
  """New Gameしても引き継がれる図鑑データの読み書き"""

  CATEGORIES = ("weapons", "armors", "skills", "items", "monsters")

  def __init__(self, save_path: str = "data/save_encyclopedia.json"):
    self.save_path = save_path
    self.data: dict[str, set[str]] = {c: set() for c in self.CATEGORIES}
    self.load()

  def load(self):
    if not os.path.exists(self.save_path):
      return
    try:
      with open(self.save_path, "r", encoding="utf-8") as f:
        raw = json.load(f)
      for c in self.CATEGORIES:
        self.data[c] = set(raw.get(c, []))
    except (OSError, json.JSONDecodeError):
      pass

  def save(self):
    os.makedirs(os.path.dirname(self.save_path), exist_ok=True)
    out = {c: sorted(self.data[c]) for c in self.CATEGORIES}
    with open(self.save_path, "w", encoding="utf-8") as f:
      json.dump(out, f, ensure_ascii=False, indent=2)

  def unlock(self, category: str, item_id: str) -> bool:
    """新しく登録できたら True を返す"""
    if category not in self.data or not item_id:
      return False
    if item_id in self.data[category]:
      return False
    self.data[category].add(item_id)
    self.save()
    return True

  def count(self, category: str) -> int:
    return len(self.data.get(category, set()))

  def total_count(self) -> int:
    return sum(len(v) for v in self.data.values())
