import json
import math
import os
import random
import pygame
from src.settings import SCREEN_HEIGHT, SCREEN_WIDTH, WALL_THICKNESS

_GIMMICK_CACHE: dict[str, dict] | None = None
_LOGGED_MASTER_SUMMARY = False

FLOOR_GIMMICK_POOL: dict[int, list[str]] = {
    1: ["wild_poison_berry", "spikes"],
    2: ["mini_volcano"],
    3: ["tesla_coil"],
}

NON_SPAWN_POOL_IDS: set[str] = {
    "pillar",
    "wall",
    "pit",
    "magma_floor",
}

DISABLED_GIMMICK_IDS: set[str] = set()


def _is_enabled_t(row: dict) -> bool:
  if "enable" not in row:
    return True
  val = row.get("enable")
  if val is None:
    return False
  s = str(val).strip().lower()
  return s in ("t", "true", "1")


def _to_bool(val, default: bool = False) -> bool:
  if isinstance(val, bool):
    return val
  if val is None or val == "":
    return default
  s = str(val).strip().lower()
  if s in ("1", "true", "t", "yes", "y", "on"):
    return True
  if s in ("0", "false", "f", "no", "n", "off"):
    return False
  return default


def _to_float(val, default: float = 0.0) -> float:
  if val is None or val == "":
    return default
  try:
    num = float(val)
    return default if math.isnan(num) or math.isinf(num) else num
  except (TypeError, ValueError):
    return default


def _parse_int_list(raw) -> list[int]:
  if isinstance(raw, (int, float)) and not isinstance(raw, bool):
    if isinstance(raw, float) and math.isnan(raw):
      return []
    return [int(raw)]
  if isinstance(raw, list):
    out: list[int] = []
    for v in raw:
      try:
        out.append(int(float(v)))
      except (TypeError, ValueError):
        pass
    return out
  if isinstance(raw, str):
    out = []
    for part in raw.replace("、", ",").split(","):
      s = part.strip()
      if not s:
        continue
      try:
        out.append(int(float(s)))
      except (TypeError, ValueError):
        pass
    return out
  return []


def is_gimmick_allowed_on_floor(row: dict, floor_num: int) -> bool:
  floors = _parse_int_list(row.get("floors"))
  if floors:
    return floor_num in floors

  min_f = row.get("min_floor")
  max_f = row.get("max_floor")
  if min_f is not None and min_f != "":
    if floor_num < int(_to_float(min_f, floor_num)):
      return False
  if max_f is not None and max_f != "":
    if floor_num > int(_to_float(max_f, floor_num)):
      return False
  return True


def load_room_gimmicks(json_path: str = "data/room_gimmicks.json") -> dict[str, dict]:
  global _GIMMICK_CACHE, _LOGGED_MASTER_SUMMARY
  if _GIMMICK_CACHE is not None:
    return _GIMMICK_CACHE
  if not os.path.exists(json_path):
    print(f"[gimmicks] WARNING: {json_path} が見つかりません（フォールバック動作）")
    _GIMMICK_CACHE = {}
    return _GIMMICK_CACHE

  with open(json_path, "r", encoding="utf-8") as f:
    raw = json.load(f)
  rows = raw if isinstance(raw, list) else []

  master: dict[str, dict] = {}
  total_rows = 0
  for row in rows:
    if not isinstance(row, dict):
      continue
    total_rows += 1
    gid = str(row.get("id", "")).strip()
    if not gid:
      continue
    if not _is_enabled_t(row):
      continue
    master[gid] = row

  _GIMMICK_CACHE = master
  if not _LOGGED_MASTER_SUMMARY:
    _LOGGED_MASTER_SUMMARY = True
    enabled_ids = sorted(master.keys())
    print(f"[gimmicks] 有効マスタ件数: {len(master)}/{total_rows} -> {enabled_ids}")
    for req_id in ("mini_volcano", "magma_floor", "wild_poison_berry", "tesla_coil", "spikes"):
      if req_id not in master:
        print(f"[gimmicks] WARNING: 参照先ID '{req_id}' が有効マスタにありません")
  return _GIMMICK_CACHE


def get_floor_gimmick_pool(floor_num: int) -> list[str]:
  master = load_room_gimmicks()
  has_floor_defs = any(
      ("floors" in row and _parse_int_list(row.get("floors")))
      or ("min_floor" in row and row.get("min_floor") not in (None, ""))
      or ("max_floor" in row and row.get("max_floor") not in (None, ""))
      for row in master.values()
  )
  if has_floor_defs:
    return [
        gid for gid, row in master.items()
        if gid not in DISABLED_GIMMICK_IDS
        and gid not in NON_SPAWN_POOL_IDS
        and is_gimmick_allowed_on_floor(row, floor_num)
    ]

  base = FLOOR_GIMMICK_POOL.get(floor_num)
  if base is None:
    base = FLOOR_GIMMICK_POOL[max(FLOOR_GIMMICK_POOL.keys())]
  return [
      gid for gid in base
      if gid in master and gid not in DISABLED_GIMMICK_IDS
  ]


def has_feet_protect(inv_ui) -> bool:
  if inv_ui is None:
    return False

  candidates = []
  for attr in ("armor_slot", "equipped_armor", "armor", "armors"):
    val = getattr(inv_ui, attr, None)
    if isinstance(val, dict):
      candidates.append(val)
    elif isinstance(val, (list, tuple)):
      candidates.extend(v for v in val if isinstance(v, dict))

  for armor in candidates:
    eff = str(armor.get("effect_id") or armor.get("effect") or "").strip()
    aid = str(armor.get("id") or "").strip()
    name = str(armor.get("name") or "").strip()
    if eff == "feet_protect" or aid in ("safety_shoes", "feet_protect") or name == "安全靴":
      return True
  return False

def generate_spike_cluster_rects(
    room,
    solid_rects: list[pygame.Rect],
    pit_rects: list[pygame.Rect],
    chest_block: pygame.Rect | None = None,
    tile_size: int = 44,
    min_count: int = 3,
    max_count: int = 6,
) -> list[pygame.Rect]:
  inner_floor = pygame.Rect(
      WALL_THICKNESS + 16,
      WALL_THICKNESS + 16,
      SCREEN_WIDTH - (WALL_THICKNESS + 16) * 2,
      SCREEN_HEIGHT - (WALL_THICKNESS + 16) * 2,
  )
  door_zones = [room.get_door_rect(d).inflate(170, 170)
                for d in getattr(room, "neighbors", {})]
  center_safe = pygame.Rect(0, 0, 150, 150)
  center_safe.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)

  def _valid(rect: pygame.Rect, placed: list[pygame.Rect]) -> bool:
    if not inner_floor.contains(rect):
      return False
    if getattr(room, "room_type", "") != "treasure" and rect.colliderect(center_safe):
      return False
    if chest_block is not None and rect.colliderect(chest_block):
      return False
    if any(rect.colliderect(z) for z in door_zones):
      return False
    if any(rect.colliderect(r) for r in solid_rects):
      return False
    if any(rect.colliderect(r) for r in pit_rects):
      return False
    if any(rect.colliderect(r) for r in placed):
      return False
    return True

  seeds: list[pygame.Rect] = []
  for r in solid_rects:
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
      cand = pygame.Rect(0, 0, tile_size, tile_size)
      cand.center = (
          r.centerx + dx * (r.w // 2 + tile_size // 2),
          r.centery + dy * (r.h // 2 + tile_size // 2),
      )
      seeds.append(cand)

  for _ in range(24):
    sx = random.randint(WALL_THICKNESS + 120,
                        SCREEN_WIDTH - WALL_THICKNESS - 120)
    sy = random.randint(WALL_THICKNESS + 120,
                        SCREEN_HEIGHT - WALL_THICKNESS - 120)
    cand = pygame.Rect(0, 0, tile_size, tile_size)
    cand.center = (sx, sy)
    seeds.append(cand)

  random.shuffle(seeds)
  cluster: list[pygame.Rect] = []
  for s in seeds:
    if _valid(s, cluster):
      cluster.append(s)
      break
  if not cluster:
    return []

  target = random.randint(min_count, max_count)
  dirs = [(tile_size, 0), (-tile_size, 0), (0, tile_size), (0, -tile_size)]
  guards = 0
  while len(cluster) < target and guards < 60:
    guards += 1
    base = random.choice(cluster)
    dx, dy = random.choice(dirs)
    nxt = pygame.Rect(0, 0, tile_size, tile_size)
    nxt.center = (base.centerx + dx, base.centery + dy)
    if _valid(nxt, cluster):
      cluster.append(nxt)
  return cluster


def build_room_terrain(room, raw_entries: list[dict] | None = None):
  master = load_room_gimmicks()
  entries = raw_entries if raw_entries is not None else getattr(
      room, "terrain_defs", [])

  solid_obstacles: list[dict] = []
  pits: list[dict] = list(getattr(room, "pits", []))
  gimmicks: list[dict] = []

  for ent in entries or []:
    gtype = str(ent.get("type", "")).strip()
    if not gtype or gtype in DISABLED_GIMMICK_IDS:
      continue
    if master and gtype not in master:
      print(f"[gimmicks] WARNING: 部屋配置の '{gtype}' は enable='t' でないか未登録のためスキップ")
      continue

    cfg = master.get(gtype, {})
    x = int(_to_float(ent.get("x"), SCREEN_WIDTH // 2))
    y = int(_to_float(ent.get("y"), SCREEN_HEIGHT // 2))
    default_size = 48 if gtype == "mini_volcano" else 44
    w = int(_to_float(ent.get("w"), default_size))
    h = int(_to_float(ent.get("h"), default_size))
    rect = pygame.Rect(0, 0, w, h)
    rect.center = (x, y)

    solid = _to_bool(cfg.get("solid"), gtype in (
        "pillar", "wall", "tesla_coil"))
    is_pit = _to_bool(cfg.get("is_pit"), gtype == "pit")
    kind = str(cfg.get("kind") or gtype).strip()

    item = {
        "id": gtype,
        "name": cfg.get("name", gtype),
        "kind": kind,
        "rect": rect,
        "center": pygame.Vector2(rect.center),
        "trigger": str(cfg.get("trigger", "none")).strip(),
        "damage": int(_to_float(cfg.get("damage"), 5.0 if gtype == "spikes" else 0.0)),
        "radius": _to_float(cfg.get("radius"), 0.0),
        "cooldown": max(0.5, _to_float(cfg.get("cooldown"), 4.0 if gtype == "mini_volcano" else 0.8)),
        "timer": 2.5 if gtype == "mini_volcano" else 0.0,
        "volcano_state": "idle",
        "telegraph_timer": 0.0,
        "pending_magma_rects": [],
        "status_id": str(cfg.get("status_id", "") or "").strip(),
        "status_duration": _to_float(cfg.get("status_duration"), 4.0),
        "status_power": _to_float(cfg.get("status_power"), 0.03),
        "status_rate": _to_float(cfg.get("status_rate"), 0.02),
        "shoes_immune": _to_bool(cfg.get("shoes_immune"), gtype in ("spikes", "mini_volcano", "magma_floor")),
        "texture": str(cfg.get("texture", "") or "").strip(),
        "used": False,
        "life_timer": _to_float(ent.get("life_timer"), -1.0),
    }

    if solid:
      solid_obstacles.append({"rect": rect, "type": gtype})
    if is_pit:
      pits.append({"rect": rect, "type": gtype,
                  "is_secret": False, "used": False})
    if kind != "solid" and not is_pit:
      gimmicks.append(item)

  room.terrain_solid = solid_obstacles
  room.pits = pits
  room.gimmicks = gimmicks
  room.magma_fields = list(getattr(room, "magma_fields", []))
  room.spike_cluster_timer = float(getattr(room, "spike_cluster_timer", 0.0))


def _plan_magma_rects(room, count: int = 3) -> list[pygame.Rect]:
  solid_rects = [ob["rect"] for ob in getattr(room, "terrain_solid", [])]
  pit_rects = [p["rect"] for p in getattr(room, "pits", [])]
  door_rects = [room.get_door_rect(d).inflate(140, 140)
                for d in getattr(room, "neighbors", {})]
  existing_magma = [mf["rect"] for mf in getattr(room, "magma_fields", [])]

  planned: list[pygame.Rect] = []
  size = 64
  for _ in range(count * 16):
    if len(planned) >= count:
      break
    cx = random.randint(WALL_THICKNESS + 70, SCREEN_WIDTH - WALL_THICKNESS - 70)
    cy = random.randint(WALL_THICKNESS + 70,
                        SCREEN_HEIGHT - WALL_THICKNESS - 70)
    rect = pygame.Rect(0, 0, size, size)
    rect.center = (cx, cy)

    if any(rect.colliderect(r) for r in pit_rects):
      continue
    if any(rect.colliderect(r) for r in solid_rects):
      continue
    if any(rect.colliderect(r) for r in door_rects):
      continue
    if any(rect.colliderect(r) for r in existing_magma):
      continue
    if any(rect.colliderect(r) for r in planned):
      continue
    planned.append(rect)
  return planned


def activate_magma_fields(room, rects: list[pygame.Rect], duration: float = 5.0):
  master = load_room_gimmicks()
  magma_cfg = master.get("magma_floor")
  if not magma_cfg:
    return
  for rect in rects:
    room.magma_fields.append({
        "id": "magma_floor",
        "name": magma_cfg.get("name", "マグマ床"),
        "rect": rect.copy(),
        "damage": int(_to_float(magma_cfg.get("damage"), 6.0)),
        "cooldown": max(0.5, _to_float(magma_cfg.get("cooldown"), 1.0)),
        "timer": 0.0,
        "status_id": str(magma_cfg.get("status_id", "burn") or "burn"),
        "status_duration": _to_float(magma_cfg.get("status_duration"), 4.0),
        "status_power": _to_float(magma_cfg.get("status_power"), 0.03),
        "shoes_immune": _to_bool(magma_cfg.get("shoes_immune"), True),
        "life_timer": duration,
    })


def update_room_gimmicks(room, player, inv_ui, dt: float, sound) -> tuple[str, float]:
  if dt <= 0:
    return "", 0.0

  shoes_ok = has_feet_protect(inv_ui)
  toast_msg = ""
  toast_timer = 0.0

  room.spike_cluster_timer = max(0.0, float(
      getattr(room, "spike_cluster_timer", 0.0)) - dt)

  next_magma = []
  for mf in getattr(room, "magma_fields", []):
    mf["life_timer"] -= dt
    if mf["life_timer"] <= 0:
      continue
    mf["timer"] = max(0.0, mf["timer"] - dt)
    if mf["rect"].colliderect(player.rect) and mf["timer"] <= 0:
      mf["timer"] = mf["cooldown"]
      if not (shoes_ok and mf.get("shoes_immune", True)):
        dmg = max(1, int(mf.get("damage", 6)))
        player.hp = max(0, player.hp - dmg)
        sound.play_se("damage")
        st_hook = getattr(player, "apply_status", None)
        if callable(st_hook):
          st_hook(
              mf.get("status_id", "burn"),
              duration=mf.get("status_duration", 4.0),
              power=mf.get("status_power", 0.03),
          )
        toast_msg = f"マグマ床で {dmg} ダメージ＋火傷！"
        toast_timer = 1.6
    next_magma.append(mf)
  room.magma_fields = next_magma

  spike_hit_done = False
  for g in getattr(room, "gimmicks", []):
    gid = g.get("id", "")
    if gid in DISABLED_GIMMICK_IDS:
      continue

    if gid == "mini_volcano":
      state = g.get("volcano_state", "idle")
      if state == "idle":
        g["timer"] = max(0.0, g["timer"] - dt)
        if g["timer"] <= 0:
          planned = _plan_magma_rects(room, count=3)
          if planned:
            g["pending_magma_rects"] = planned
            g["volcano_state"] = "telegraph"
            g["telegraph_timer"] = 1.25
            toast_msg = "火山が鳴動…噴火範囲に注意！"
            toast_timer = 1.3
          else:
            g["timer"] = g["cooldown"]
      elif state == "telegraph":
        g["telegraph_timer"] -= dt
        if g["telegraph_timer"] <= 0:
          activate_magma_fields(room, g.get(
              "pending_magma_rects", []), duration=5.0)
          g["pending_magma_rects"] = []
          g["volcano_state"] = "idle"
          g["timer"] = g["cooldown"]
          toast_msg = "ミニチュア火山が噴火した！"
          toast_timer = 1.8
      continue

    if gid == "spikes":
      if not spike_hit_done and g["rect"].colliderect(player.rect) and room.spike_cluster_timer <= 0:
        room.spike_cluster_timer = g["cooldown"]
        spike_hit_done = True
        if not (shoes_ok and g.get("shoes_immune", True)):
          dmg = max(1, int(g.get("damage", 5)))
          player.hp = max(0, player.hp - dmg)
          sound.play_se("damage")
          toast_msg = f"棘の床で {dmg} ダメージ！"
          toast_timer = 1.4
      continue

    g["timer"] = max(0.0, g["timer"] - dt)
    if gid == "tesla_coil":
      radius = float(g.get("radius", 150.0))
      if radius > 0 and player.pos.distance_to(g["center"]) <= radius and g["timer"] <= 0:
        g["timer"] = g["cooldown"]
        if not (shoes_ok and g.get("shoes_immune", False)):
          st_hook = getattr(player, "apply_status", None)
          if callable(st_hook):
            st_hook(
                "shock",
                duration=g.get("status_duration", 3.0),
                cd_mult=1.2,
            )
          toast_msg = "テスラコイルの放電で感電！"
          toast_timer = 1.5

  return toast_msg, toast_timer


def interact_wild_berry(room, player) -> str:
  for g in getattr(room, "gimmicks", []):
    if g.get("id") != "wild_poison_berry" or g.get("used"):
      continue
    interact_rect = g["rect"].inflate(48, 48)
    if not interact_rect.colliderect(player.rect):
      continue

    g["used"] = True
    roll = random.randint(1, 5)
    if roll <= 2:
      heal = roll * 12
      player.hp = min(player.max_hp, player.hp + heal)
      return f"野毒を食べた（出目{roll}）：甘くてHP +{heal}！"

    steps = [0.02 * roll, 0.04 * roll, 0.07 * roll]
    st_hook = getattr(player, "apply_status", None)
    if callable(st_hook):
      st_hook(
          "poison",
          duration=4.0 + roll,
          power=steps[0],
          rate=0.02 * roll,
          steps=steps,
      )
    return f"野毒を食べた（出目{roll}）：猛毒に侵された！"
  return ""


def _draw_hatched_telegraph(surface: pygame.Surface, rect: pygame.Rect, timer: float):
  pulse = 0.5 + 0.5 * math.sin(timer * 18.0)
  fill_alpha = int(55 + 55 * pulse)
  surf = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
  surf.fill((255, 80, 20, fill_alpha))

  step = 14
  for offset in range(-rect.h, rect.w + rect.h, step):
    pygame.draw.line(
        surf,
        (255, 220, 90, 210),
        (offset, 0),
        (offset - rect.h, rect.h),
        width=2,
    )
  pygame.draw.rect(surf, (255, 110, 40, 240),
                   surf.get_rect(), width=3, border_radius=6)
  surface.blit(surf, rect.topleft)


def draw_room_gimmicks(surface: pygame.Surface, room, assets, offset_x: float = 0, offset_y: float = 0):
  ox, oy = int(offset_x), int(offset_y)

  for g in getattr(room, "gimmicks", []):
    if g.get("id") == "mini_volcano" and g.get("volcano_state") == "telegraph":
      t_rem = float(g.get("telegraph_timer", 0.0))
      for pr in g.get("pending_magma_rects", []):
        _draw_hatched_telegraph(surface, pr.move(ox, oy), t_rem)

  for mf in getattr(room, "magma_fields", []):
    r = mf["rect"].move(ox, oy)
    pygame.draw.rect(surface, (235, 85, 25), r, border_radius=8)
    pygame.draw.rect(surface, (255, 200, 70), r, 3, border_radius=8)

  for g in getattr(room, "gimmicks", []):
    gid = g.get("id", "")
    if gid in DISABLED_GIMMICK_IDS:
      continue
    r = g["rect"].move(ox, oy)

    if gid == "wild_poison_berry":
      berry_file = "no_berry.png" if g.get("used") else "berry.png"
      img = None
      for rel_path in (
          f"tiles/{berry_file}",
          berry_file,
          f"gimmicks/{berry_file}",
          f"assets/images/tiles/{berry_file}",
      ):
        img = assets.get_image(rel_path, r.w, r.h)
        if img is not None:
          break
    else:
      tex = g.get("texture", "")
      img = assets.get_image(tex, r.w, r.h) if tex else None

    if img is not None:
      surface.blit(img, r.topleft)
    else:
      if gid == "spikes":
        pygame.draw.rect(surface, (115, 120, 130), r, border_radius=4)
        pygame.draw.rect(surface, (225, 75, 75), r, 2, border_radius=4)
      elif gid == "mini_volcano":
        rad = max(14, min(r.w, r.h) // 2)
        pygame.draw.circle(surface, (95, 50, 35), r.center, rad)
        col = (255, 220, 70) if g.get(
            "volcano_state") == "telegraph" else (255, 110, 30)
        pygame.draw.circle(surface, col, r.center, max(6, rad // 2))
      elif gid == "wild_poison_berry":
        col = (95, 95, 105) if g.get("used") else (175, 55, 195)
        pygame.draw.circle(surface, col, r.center, min(r.w, r.h) // 2)
      elif gid == "tesla_coil":
        radius = int(g.get("radius", 150))
        if radius > 0:
          overlay = pygame.Surface(
              (radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
          c = (radius + 2, radius + 2)
          pygame.draw.circle(overlay, (90, 190, 255, 36), c, radius)
          pygame.draw.circle(overlay, (140, 225, 255, 130), c, radius, 2)
          surface.blit(overlay, (r.centerx - c[0], r.centery - c[1]))
        pygame.draw.circle(surface, (70, 150, 235), r.center, 22)
