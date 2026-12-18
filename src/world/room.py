import json
import os
import random
import pygame
from src.settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT, WALL_THICKNESS, DOOR_SIZE,
    COLOR_WALL, COLOR_DOOR, ROOM_COLORS
)
from src.systems.asset_manager import AssetManager

_ASSETS = AssetManager()
_ROOM_LAYOUTS_CACHE: list[dict] | None = None


def load_room_layouts(json_path: str = "data/room_layouts.json") -> list[dict]:
  global _ROOM_LAYOUTS_CACHE
  if _ROOM_LAYOUTS_CACHE is not None:
    return _ROOM_LAYOUTS_CACHE
  if not os.path.exists(json_path):
    layouts = [{"id": "open", "obstacles": []}]
    _ROOM_LAYOUTS_CACHE = layouts
    return layouts
  with open(json_path, "r", encoding="utf-8") as f:
    layouts = json.load(f)
  _ROOM_LAYOUTS_CACHE = layouts
  return layouts


class BaseRoom:
  """全部屋の基底クラス"""
  room_type = "empty"

  def __init__(self, gx: int, gy: int):
    self.gx = gx
    self.gy = gy
    self.neighbors: dict[str, BaseRoom] = {}
    self.visited = False
    self.cleared = True
    self.enemies = []
    self.spawned = False

    # 障害物（壁・柱）と 奈落（pit）を分離して保持
    self.layout_id = "open"
    self.obstacles: list[dict] = []
    self.pits: list[dict] = []
    self.secret_hint_timer = 0.0
    self.secret_hint_played = False

    if self.room_type in ("monster", "treasure", "empty"):
      layout = random.choice(load_room_layouts())
      self.layout_id = layout.get("id", "open")
      for ob in layout.get("obstacles", []):
        rect = pygame.Rect(int(ob["x"]), int(ob["y"]),
                           int(ob["w"]), int(ob["h"]))
        otype = ob.get("type", "pillar")
        if otype == "pit":
          self.pits.append({
              "rect": rect,
              "is_secret": False,
              "secret_kind": None,
              "used": False,
          })
        else:
          self.obstacles.append({"rect": rect, "type": otype})

      # 奈落がある場合、15%の確率で1マスを隠し部屋への入口にする
      if self.pits and random.random() < 0.15:
        target = random.choice(self.pits)
        target["is_secret"] = True
        target["secret_kind"] = random.choice(
            ["legend_skill", "rare_item", "bonus_loot"]
        )

  def get_door_rect(self, direction: str) -> pygame.Rect:
    if direction == "N":
      return pygame.Rect((SCREEN_WIDTH - DOOR_SIZE) // 2, 0, DOOR_SIZE, WALL_THICKNESS)
    if direction == "S":
      return pygame.Rect((SCREEN_WIDTH - DOOR_SIZE) // 2, SCREEN_HEIGHT - WALL_THICKNESS, DOOR_SIZE, WALL_THICKNESS)
    if direction == "W":
      return pygame.Rect(0, (SCREEN_HEIGHT - DOOR_SIZE) // 2, WALL_THICKNESS, DOOR_SIZE)
    if direction == "E":
      return pygame.Rect(SCREEN_WIDTH - WALL_THICKNESS, (SCREEN_HEIGHT - DOOR_SIZE) // 2, WALL_THICKNESS, DOOR_SIZE)
    return pygame.Rect(0, 0, 0, 0)

  def draw(
      self,
      surface: pygame.Surface,
      offset_x: float = 0,
      offset_y: float = 0,
      floor_num: int = 1,
  ):
    ox, oy = int(offset_x), int(offset_y)

    # 壁（外枠）：floor別画像 → 共通画像 → 仮描画の順で自動フォールバック
    wall_img = (
        _ASSETS.get_image(
            f"tiles/wall_{floor_num}f.png", SCREEN_WIDTH, SCREEN_HEIGHT)
        or _ASSETS.get_image("tiles/wall.png", SCREEN_WIDTH, SCREEN_HEIGHT)
    )
    if wall_img is not None:
      surface.blit(wall_img, (ox, oy))
    else:
      pygame.draw.rect(surface, COLOR_WALL,
                       (ox, oy, SCREEN_WIDTH, SCREEN_HEIGHT))

    # 床（内側）：遷移中に白く光らないようデフォルトを落ち着いた色に変更
    floor_rect = pygame.Rect(
        ox + WALL_THICKNESS,
        oy + WALL_THICKNESS,
        SCREEN_WIDTH - WALL_THICKNESS * 2,
        SCREEN_HEIGHT - WALL_THICKNESS * 2,
    )
    floor_img = (
        _ASSETS.get_image(
            f"tiles/floor_{floor_num}f.png", floor_rect.w, floor_rect.h)
        or _ASSETS.get_image("tiles/floor.png", floor_rect.w, floor_rect.h)
    )
    if floor_img is not None:
      surface.blit(floor_img, floor_rect.topleft)
    else:
      floor_color = ROOM_COLORS.get(self.room_type, (42, 46, 56))
      if self.room_type == "secret":
        floor_color = (90, 75, 115)
      pygame.draw.rect(surface, floor_color, floor_rect)

    # 接続されている方向だけ扉を描画
    for direction in self.neighbors:
      drect = self.get_door_rect(direction).move(ox, oy)
      door_img = _ASSETS.get_image("tiles/door.png", drect.w, drect.h)
      if door_img is not None:
        surface.blit(door_img, drect.topleft)
      else:
        pygame.draw.rect(surface, COLOR_DOOR, drect)

    # 奈落（pit）を描画
    for pit in self.pits:
      prect = pit["rect"].move(ox, oy)
      pygame.draw.rect(surface, (15, 15, 20), prect, border_radius=6)
      inner = prect.inflate(-10, -10)
      pygame.draw.rect(surface, (5, 5, 8), inner, border_radius=4)
      pygame.draw.rect(surface, (70, 70, 85), prect, 2, border_radius=6)

      # 部屋に入った瞬間に1回だけ光る隠し部屋の合図
      if pit["is_secret"] and self.secret_hint_timer > 0:
        alpha = int(min(1.0, self.secret_hint_timer) * 200)
        glow = pygame.Surface((prect.w, prect.h), pygame.SRCALPHA)
        glow.fill((255, 235, 120, alpha))
        surface.blit(glow, prect.topleft)
        pygame.draw.rect(surface, (255, 245, 160), prect, 3, border_radius=6)

    # 障害物（柱・壁）を描画
    for ob in self.obstacles:
      orect = ob["rect"].move(ox, oy)
      ob_img = _ASSETS.get_image(f"tiles/{ob['type']}.png", orect.w, orect.h)
      if ob_img is not None:
        surface.blit(ob_img, orect.topleft)
      else:
        col = (120, 120, 130) if ob["type"] == "pillar" else (105, 105, 115)
        pygame.draw.rect(surface, col, orect, border_radius=6)
        pygame.draw.rect(surface, (60, 60, 70), orect, 2, border_radius=6)


class EntranceRoom(BaseRoom):
  room_type = "entrance"


class BossRoom(BaseRoom):
  room_type = "boss"


class HealRoom(BaseRoom):
  room_type = "heal"


class TreasureRoom(BaseRoom):
  room_type = "treasure"


class MonsterRoom(BaseRoom):
  room_type = "monster"


class EmptyRoom(BaseRoom):
  room_type = "empty"


class SecretRoom(BaseRoom):
  """奈落の隠し部屋（ボーナス部屋）"""
  room_type = "secret"

  def __init__(self, return_room: BaseRoom, secret_kind: str):
    super().__init__(return_room.gx, return_room.gy)
    self.return_room = return_room
    self.secret_kind = secret_kind
    self.reward_claimed = False
    self.visited = True
    self.cleared = True
