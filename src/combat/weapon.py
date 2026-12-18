import json
import os
import pygame


class Weapon:
  def __init__(self, data: dict):
    self.id = data.get("id", "unknown")
    self.name = data.get("name", "名称不明")
    self.rarity = data.get("rarity", "Normal")
    self.texture_path = data.get("texture", "")
    self.damage = int(data.get("damage", 10))
    self.cooldown = float(data.get("cooldown", 0.3))
    self.range = int(data.get("range", 64))
    self.dodge_startup = float(data.get("dodge_startup", 0.05))
    self.dodge_duration = float(data.get("dodge_duration", 0.25))
    self.effect_id = str(data.get("effect_id", "none"))
    self.description = data.get("description", "")

  @property
  def is_ranged(self) -> bool:
    """射程が200以上なら遠距離武器（杖・弓など）として扱う"""
    return self.range >= 200


class SlashEffect:
  """近接攻撃の見た目と当たり判定"""

  def __init__(self, rect: pygame.Rect, damage: int, duration: float = 0.12):
    self.rect = rect
    self.damage = damage
    self.timer = duration

  def update(self, dt: float) -> bool:
    self.timer -= dt
    return self.timer > 0

  def draw(self, surface: pygame.Surface):
    col = (255, 190, 50) if getattr(
        self, "is_finisher", False) else (255, 220, 100)
    pygame.draw.rect(surface, col, self.rect, border_radius=4)


class Projectile:
  """遠距離攻撃（魔法弾・矢）"""

  def __init__(self, pos: pygame.Vector2, direction: pygame.Vector2, damage: int, max_range: int, speed: float = 520.0):
    self.pos = pygame.Vector2(pos)
    self.dir = direction.normalize() if direction.length_squared() > 0 else pygame.Vector2(1, 0)
    self.damage = damage
    self.speed = speed
    self.remaining = float(max_range)
    self.radius = 10

  def update(self, dt: float) -> bool:
    step = self.speed * dt
    self.pos += self.dir * step
    self.remaining -= step
    return self.remaining > 0

  @property
  def rect(self) -> pygame.Rect:
    return pygame.Rect(int(self.pos.x - self.radius), int(self.pos.y - self.radius), self.radius * 2, self.radius * 2)

  def draw(self, surface: pygame.Surface):
    pygame.draw.circle(surface, (100, 200, 255),
                       (int(self.pos.x), int(self.pos.y)), self.radius)
    pygame.draw.circle(surface, (255, 255, 255), (int(
        self.pos.x), int(self.pos.y)), self.radius // 2)


def load_weapons(json_path: str = "data/weapons.json") -> dict[str, Weapon]:
  """JSONから全武器データを読み込む（無ければ最小限のデフォルトを返す）"""
  if not os.path.exists(json_path):
    fallback = [
        {"id": "dagger", "name": "短剣", "damage": 12, "cooldown": 0.3, "range": 64,
            "dodge_startup": 0.05, "dodge_duration": 0.25, "effect_id": "none"},
        {"id": "gauntlet", "name": "鉄の籠手", "damage": 10, "cooldown": 0.2, "range": 40,
            "dodge_startup": 0.0, "dodge_duration": 0.15, "effect_id": "gauntlet_buff"},
    ]
    return {w["id"]: Weapon(w) for w in fallback}

  with open(json_path, "r", encoding="utf-8") as f:
    items = json.load(f)
  return {item["id"]: Weapon(item) for item in items}
