from src.systems.encyclopedia import Encyclopedia


def snapshot_encyclopedia(encyclopedia: Encyclopedia) -> dict[str, set[str]]:
  return {k: set(v) for k, v in encyclopedia.data.items()}


def diff_encyclopedia(
    before: dict[str, set[str]], encyclopedia: Encyclopedia
) -> list[str]:
  labels = {
      "weapons": "武器",
      "armors": "防具",
      "skills": "スキル",
      "items": "アイテム",
      "monsters": "モンスター",
  }
  added = []
  for cat, items in encyclopedia.data.items():
    for item_id in sorted(items - before.get(cat, set())):
      added.append(f"[{labels.get(cat, cat)}] {item_id}")
  return added
