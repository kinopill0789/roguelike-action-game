import json
import os
import random
import pygame
from src.settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT, WALL_THICKNESS, DOOR_SIZE,
    COLOR_WALL, COLOR_DOOR, ROOM_COLORS
)
from src.systems.asset_manager import AssetManager
from src.world.gimmicks import (
    build_room_terrain,
    generate_spike_cluster_rects,
    get_floor_gimmick_pool,
)

_ASSETS = AssetManager()
_ROOM_LAYOUTS_CACHE: list[dict] | None = None
MIN_PASSAGE_GAP = 72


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
  _ROOM_LAYOUTS_CACHE = layouts if isinstance(
      layouts, list) else [{"id": "open", "obstacles": []}]
  return _ROOM_LAYOUTS_CACHE


def _rect_gap(a: pygame.Rect, b: pygame.Rect) -> int:
  dx = max(0, b.left - a.right, a.left - b.right)
  dy = max(0, b.top - a.bottom, a.top - b.bottom)
  if dx == 0 and dy == 0:
    return 0
  return int((dx * dx + dy * dy) ** 0.5)


def _has_awkward_gap(
    rect: pygame.Rect,
    solid_rects: list[pygame.Rect],
    min_gap: int = MIN_PASSAGE_GAP,
) -> bool:
  for s in solid_rects:
    if rect.colliderect(s):
      return True
    gap = _rect_gap(rect, s)
    if 0 < gap < min_gap:
      return True
  return False


class BaseRoom:
  room_type = "empty"

  def __init__(self, gx: int, gy: int, init_terrain: bool = True, floor_num: int = 1):
    self.gx = gx
    self.gy = gy
    self.floor_num = floor_num
    self.neighbors: dict[str, BaseRoom] = {}
    self.visited = False
    self.cleared = True
    self.enemies = []
    self.spawned = False

    self.layout_id = "open"
    self.obstacles: list[dict] = []
    self.terrain_solid: list[dict] = []
    self.pits: list[dict] = []
    self.gimmicks: list[dict] = []
    self.magma_fields: list[dict] = []
    self.spike_cluster_timer = 0.0
    self.secret_hint_timer = 0.0
    self.secret_hint_played = False

    if init_terrain and self.room_type in ("monster", "treasure", "empty"):
      self._setup_terrain_and_gimmicks()

  def _setup_terrain_and_gimmicks(self):
    layout = random.choice(load_room_layouts())
    self.layout_id = layout.get("id", "open")
    raw_entries: list[dict] = []

    solid_rects: list[pygame.Rect] = []
    pit_rects: list[pygame.Rect] = []

    for ob in layout.get("obstacles", []):
      x = int(ob["x"])
      y = int(ob["y"])
      w = int(ob["w"])
      h = int(ob["h"])
      otype = str(ob.get("type", "pillar")).strip()
      rect = pygame.Rect(x, y, w, h)

      if otype == "pit":
        self.pits.append({
            "rect": rect,
            "is_secret": False,
            "secret_kind": None,
            "used": False,
        })
        pit_rects.append(rect)
      else:
        raw_entries.append({
            "type": otype,
            "x": rect.centerx,
            "y": rect.centery,
            "w": w,
            "h": h,
        })
        solid_rects.append(rect)

    if self.pits and random.random() < 0.15:
      target = random.choice(self.pits)
      target["is_secret"] = True
      target["secret_kind"] = random.choice(
          ["legend_skill", "rare_item", "bonus_loot"]
      )

    if self.room_type in ("monster", "treasure", "empty"):
      gimmick_entries = self._pick_room_gimmicks(solid_rects, pit_rects)
      raw_entries.extend(gimmick_entries)

    self.obstacles = []
    build_room_terrain(self, raw_entries)

  def _pick_room_gimmicks(
      self,
      solid_rects: list[pygame.Rect],
      pit_rects: list[pygame.Rect],
  ) -> list[dict]:

    door_zones = [
        self.get_door_rect(d).inflate(80, 80) for d in self.neighbors
    ]
    chest_body_block: pygame.Rect | None = None
    if self.room_type == "treasure":
      chest_rect = pygame.Rect(0, 0, 48, 48)
      chest_rect.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
      chest_body_block = chest_rect.inflate(120, 120)

    pool = get_floor_gimmick_pool(self.floor_num)
    if not pool:
      return []

    spawn_chance = 0.70 if self.room_type == "monster" else 0.45
    if random.random() > spawn_chance:
      return []

    gid = random.choice(pool)

    chest_body_block: pygame.Rect | None = None
    if self.room_type == "treasure":
      chest_rect = pygame.Rect(0, 0, 48, 48)
      chest_rect.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
      chest_body_block = chest_rect.inflate(120, 120)

    if gid == "spikes":
      cluster = generate_spike_cluster_rects(
          self,
          solid_rects=solid_rects,
          pit_rects=pit_rects,
          chest_block=chest_body_block,
          tile_size=44,
          min_count=3,
          max_count=6,
      )
      if not cluster:
        print(
            f"[gimmicks] DEBUG: spikes cluster 0件 "
            f"(room={self.room_type}, layout={self.layout_id})"
        )
      return [
          {"type": "spikes", "x": r.centerx, "y": r.centery, "w": r.w, "h": r.h}
          for r in cluster
      ]

    size = 48 if gid == "mini_volcano" else 44

    door_zones = [
        self.get_door_rect(d).inflate(150, 150) for d in self.neighbors
    ]
    center_safe = pygame.Rect(0, 0, 150, 150)
    center_safe.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)

    inner_floor = pygame.Rect(
        WALL_THICKNESS,
        WALL_THICKNESS,
        SCREEN_WIDTH - WALL_THICKNESS * 2,
        SCREEN_HEIGHT - WALL_THICKNESS * 2,
    )

    candidates: list[pygame.Rect] = []

    # 候補A：柱・壁に隣接する位置（上下左右に密着）
    for r in solid_rects:
      adj_rects = [
          pygame.Rect(0, 0, size, size),
          pygame.Rect(0, 0, size, size),
          pygame.Rect(0, 0, size, size),
          pygame.Rect(0, 0, size, size),
      ]
      adj_rects[0].midbottom = (r.centerx, r.top)
      adj_rects[1].midtop = (r.centerx, r.bottom)
      adj_rects[2].midright = (r.left, r.centery)
      adj_rects[3].midleft = (r.right, r.centery)
      candidates.extend(adj_rects)

    # 候補B：部屋4辺の壁に隣接する位置（柱がない部屋でも生成可能）
    wall_sides = ["N", "S", "W", "E"]
    random.shuffle(wall_sides)
    for side in wall_sides:
      for _ in range(6):
        rect = pygame.Rect(0, 0, size, size)
        if side == "N":
          rect.midtop = (
              random.randint(WALL_THICKNESS + 140,
                             SCREEN_WIDTH - WALL_THICKNESS - 140),
              WALL_THICKNESS,
          )
        elif side == "S":
          rect.midbottom = (
              random.randint(WALL_THICKNESS + 140,
                             SCREEN_WIDTH - WALL_THICKNESS - 140),
              SCREEN_HEIGHT - WALL_THICKNESS,
          )
        elif side == "W":
          rect.midleft = (
              WALL_THICKNESS,
              random.randint(WALL_THICKNESS + 140,
                             SCREEN_HEIGHT - WALL_THICKNESS - 140),
          )
        else:
          rect.midright = (
              SCREEN_WIDTH - WALL_THICKNESS,
              random.randint(WALL_THICKNESS + 140,
                             SCREEN_HEIGHT - WALL_THICKNESS - 140),
          )
        candidates.append(rect)

    random.shuffle(candidates)
    for rect in candidates:
      if not inner_floor.contains(rect):
        continue
      if chest_body_block is not None and rect.colliderect(chest_body_block):
        continue
      if self.room_type != "treasure" and rect.colliderect(center_safe):
        continue
      if any(rect.colliderect(z) for z in door_zones):
        continue
      if any(rect.colliderect(r) for r in pit_rects):
        continue
      if _has_awkward_gap(rect, solid_rects, min_gap=MIN_PASSAGE_GAP):
        continue
      return [{"type": gid, "x": rect.centerx, "y": rect.centery, "w": size, "h": size}]

    return []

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

    for direction in self.neighbors:
      drect = self.get_door_rect(direction).move(ox, oy)
      door_img = _ASSETS.get_image("tiles/door.png", drect.w, drect.h)
      if door_img is not None:
        surface.blit(door_img, drect.topleft)
      else:
        pygame.draw.rect(surface, COLOR_DOOR, drect)

    for pit in self.pits:
      prect = pit["rect"].move(ox, oy)
      pygame.draw.rect(surface, (15, 15, 20), prect, border_radius=6)
      inner = prect.inflate(-10, -10)
      pygame.draw.rect(surface, (5, 5, 8), inner, border_radius=4)
      pygame.draw.rect(surface, (70, 70, 85), prect, 2, border_radius=6)

      if pit["is_secret"] and self.secret_hint_timer > 0:
        alpha = int(min(1.0, self.secret_hint_timer) * 200)
        glow = pygame.Surface((prect.w, prect.h), pygame.SRCALPHA)
        glow.fill((255, 235, 120, alpha))
        surface.blit(glow, prect.topleft)
        pygame.draw.rect(surface, (255, 245, 160), prect, 3, border_radius=6)

    solid_list = getattr(self, "terrain_solid", None)
    draw_obs = solid_list if solid_list is not None else self.obstacles
    for ob in draw_obs:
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
  room_type = "secret"

  def __init__(self, return_room: BaseRoom, secret_kind: str):
    super().__init__(return_room.gx, return_room.gy,
                     init_terrain=False, floor_num=return_room.floor_num)
    self.return_room = return_room
    self.secret_kind = secret_kind
    self.reward_claimed = False
    self.visited = True
    self.cleared = True
