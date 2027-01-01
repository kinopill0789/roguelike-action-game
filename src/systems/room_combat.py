import json
import os
import random
import pygame
from src.settings import SCREEN_HEIGHT, SCREEN_WIDTH, WALL_THICKNESS
from src.entities.enemy import Enemy
from src.entities.player import Player
from src.systems.encyclopedia import Encyclopedia
from src.ui.chest_ui import ChestUI


def resolve_obstacles(entity, obstacles: list[dict]):
  for ob in obstacles:
    orect = ob["rect"]
    if not entity.rect.colliderect(orect):
      continue
    overlap_left = entity.rect.right - orect.left
    overlap_right = orect.right - entity.rect.left
    overlap_top = entity.rect.bottom - orect.top
    overlap_bottom = orect.bottom - entity.rect.top
    min_overlap = min(overlap_left, overlap_right, overlap_top, overlap_bottom)

    if min_overlap == overlap_left:
      entity.rect.right = orect.left
    elif min_overlap == overlap_right:
      entity.rect.left = orect.right
    elif min_overlap == overlap_top:
      entity.rect.bottom = orect.top
    else:
      entity.rect.top = orect.bottom

    entity.pos.update(entity.rect.centerx, entity.rect.centery)


RARITY_WEIGHTS = {
    "normal": 0.60,
    "rare": 0.30,
    "legend": 0.10,
}
CHEST_WEAPON_CHANCE = 0.2

_ITEMS_CACHE: list[dict] | None = None


def load_items_data(json_path: str = "data/items.json") -> list[dict]:
  global _ITEMS_CACHE
  if _ITEMS_CACHE is not None:
    return _ITEMS_CACHE
  if not os.path.exists(json_path):
    _ITEMS_CACHE = []
    return _ITEMS_CACHE
  with open(json_path, "r", encoding="utf-8") as f:
    data = json.load(f)
  _ITEMS_CACHE = data if isinstance(data, list) else []
  return _ITEMS_CACHE


def pick_weighted_item(items_data: list[dict]) -> dict:
  if not items_data:
    return {"name": "回復薬", "type": "item", "id": "potion"}
  weights = [
      RARITY_WEIGHTS.get(str(it.get("rarity", "normal")).lower(), 0.5)
      for it in items_data
  ]
  chosen = random.choices(items_data, weights=weights, k=1)[0]
  return {
      "name": chosen.get("name", "アイテム"),
      "type": "item",
      "id": chosen.get("id", ""),
      "effect_id": chosen.get("effect_id", ""),
      "category": chosen.get("category", "consumable"),
      "rarity": chosen.get("rarity", "normal"),
      "value": chosen.get("value", 0),
  }


def get_room_solid_obstacles(room) -> list[dict]:
  obs = list(getattr(room, "obstacles", []))
  obs.extend(getattr(room, "terrain_solid", []))
  if room.room_type == "treasure":
    chest_rect = pygame.Rect(0, 0, 48, 48)
    chest_rect.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
    obs.append({"rect": chest_rect, "type": "chest"})
  return obs


def get_room_solid_obstacles_for_projectiles(room) -> list[dict]:
  obs = get_room_solid_obstacles(room)
  solid_obs = []
  for ob in obs:
    if isinstance(ob, dict):
      if "solid" in ob:
        val = ob.get("solid")
        if isinstance(val, bool) and not val:
          continue
        if str(val).strip().lower() in ("0", "false", "f", "no", "n", "off"):
          continue
      data = ob.get("data")
      if isinstance(data, dict) and "solid" in data:
        val = data.get("solid")
        if isinstance(val, bool) and not val:
          continue
        if str(val).strip().lower() in ("0", "false", "f", "no", "n", "off"):
          continue
    solid_obs.append(ob)
  return solid_obs


def _is_enemy_enabled(row: dict) -> bool:
  if "enable" not in row:
    return True
  val = row.get("enable")
  if val is None:
    return False
  return str(val).strip().lower() in ("t", "true", "1")


def _enemy_floor(row: dict) -> int:
  raw = row.get("floor", 1)
  if raw is None or raw == "":
    return 1
  try:
    return int(float(raw))
  except (TypeError, ValueError):
    return 1


def spawn_room_enemies(
    room,
    enemies_data: list[dict],
    difficulty: str = "normal",
    current_floor: int = 1,
):

  if room.spawned:
    print(
        f"[spawn] SKIP already spawned: floor={current_floor} type={room.room_type}")
    return
  room.spawned = True
  room.cleared = False

  enabled_enemies = [
      e for e in enemies_data if isinstance(e, dict) and _is_enemy_enabled(e)
  ]
  if not enabled_enemies:
    print(
        f"[spawn] WARNING: enabled_enemies=0 "
        f"(enemies_data_len={len(enemies_data) if enemies_data else 0})"
    )
    return

  if room.room_type in ("monster", "treasure"):
    candidates = [
        e
        for e in enabled_enemies
        if e.get("rank") in ("weak", "strong") and _enemy_floor(e) == current_floor
    ]
    if not candidates:
      candidates = [
          e
          for e in enabled_enemies
          if e.get("rank") in ("weak", "strong") and _enemy_floor(e) <= current_floor
      ]
    if not candidates:
      candidates = [
          e for e in enabled_enemies if e.get("rank") in ("weak", "strong")
      ]
    if not candidates:
      print(
          f"[spawn] WARNING: floor={current_floor} type={room.room_type} "
          f"enabled={len(enabled_enemies)} candidates=0"
      )
      return
    count = random.randint(
        2, 4) if room.room_type == "monster" else random.randint(1, 3)

    door_safe_zones = [
        room.get_door_rect(d).inflate(180, 180) for d in room.neighbors
    ]
    blocked_obs = get_room_solid_obstacles(room)

    for _ in range(count):
      data = random.choice(candidates)
      size = 64 if data.get("rank") == "boss" else 38
      x, y = SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2
      for _ in range(50):
        tx = random.randint(WALL_THICKNESS + 100,
                            SCREEN_WIDTH - WALL_THICKNESS - 100)
        ty = random.randint(WALL_THICKNESS + 100,
                            SCREEN_HEIGHT - WALL_THICKNESS - 100)
        test_rect = pygame.Rect(0, 0, size, size)
        test_rect.center = (tx, ty)

        hit_obstacle = any(test_rect.colliderect(
            ob["rect"]) for ob in blocked_obs)
        hit_pit = any(
            test_rect.colliderect(pit["rect"])
            for pit in getattr(room, "pits", [])
        )
        hit_door_zone = any(
            test_rect.colliderect(zone) for zone in door_safe_zones
        )

        if not hit_obstacle and not hit_pit and not hit_door_zone:
          x, y = tx, ty
          break
      room.enemies.append(Enemy(x, y, data, difficulty=difficulty))
    print(
        f"[spawn] OK: floor={current_floor} type={room.room_type} count={len(room.enemies)}")
  elif room.room_type == "boss":
    bosses = [
        e
        for e in enabled_enemies
        if e.get("rank") == "boss" and _enemy_floor(e) == current_floor
    ]
    if not bosses:
      bosses = [e for e in enabled_enemies if e.get("rank") == "boss"]
    if bosses:
      room.enemies.append(
          Enemy(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 -
                80, bosses[0], difficulty=difficulty)
      )
    else:
      print(f"[spawn] WARNING: floor={current_floor} type=boss bosses=0")

def apply_skill(player: Player, skill: dict):
  sid = skill.get("id", "")
  power = int(skill.get("power", 0))
  if sid == "hp_up":
    player.max_hp += power
    player.hp = min(player.max_hp, player.hp + power)
  elif sid == "atk_up":
    player.base_atk += power
  else:
    player.base_atk += 2
    player.hp = min(player.max_hp, player.hp + 10)


def open_or_interact_room(
    room,
    player: Player,
    chest_ui: ChestUI,
    weapon_list: list,
    skills_data: list[dict],
    encyclopedia: Encyclopedia,
    acquired_skills: list[str],
) -> str:
  center_rect = pygame.Rect(0, 0, 120, 120)
  center_rect.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
  if not player.rect.colliderect(center_rect):
    return ""

  if room.room_type == "secret":
    if not getattr(room, "reward_claimed", False):
      room.reward_claimed = True
      kind = getattr(room, "secret_kind", "bonus_loot")
      if kind == "legend_skill":
        legend = next(
            (s for s in skills_data if s.get("rarity") == "legend"),
            skills_data[0] if skills_data else None,
        )
        if legend:
          apply_skill(player, legend)
          acquired_skills.append(legend.get("name", legend.get("id", "伝説スキル")))
          encyclopedia.unlock("skills", legend.get("id", ""))
          return f"隠し報酬：伝説スキル「{legend.get('name', 'スキル')}」を習得！"
        return "隠し報酬：力がみなぎった！（攻撃力+5）"
      elif kind == "rare_item":
        encyclopedia.unlock("items", "secret_relic")
        player.base_atk += 5
        player.max_hp += 20
        player.hp = player.max_hp
        return "隠し報酬：激レア遺物を発見！図鑑に登録された！"
      else:
        player.hp = player.max_hp
        return "隠し報酬：少しレアな秘薬でHPが全回復した！"
    else:
      return "__EXIT_SECRET__"

  if room.room_type == "boss" and getattr(room, "stairs_open", False):
    return "__NEXT_FLOOR__"

  if room.room_type == "boss" and getattr(room, "boss_drop_active", False):
    setattr(room, "boss_drop_active", False)
    return "__ENDING__"

  if room.room_type == "treasure":
    if room.enemies:
      return "敵をすべて倒さないと開かない！"
    if not hasattr(room, "chest_grid"):
      grid: list[list[dict | None]] = [
          [None for _ in range(5)] for _ in range(4)
      ]
      items_data = load_items_data("data/items.json")
      for _ in range(random.randint(2, 4)):
        r, c = random.randint(0, 3), random.randint(0, 4)
        if random.random() < CHEST_WEAPON_CHANCE and weapon_list:
          w = random.choice(weapon_list)
          grid[r][c] = {"name": w.name, "type": "weapon", "obj": w}
        else:
          grid[r][c] = pick_weighted_item(items_data)
      room.chest_grid = grid
      room.opened = True
    chest_ui.open(room)
    return ""

  if room.room_type == "heal" and not getattr(room, "healed", False):
    room.healed = True
    player.hp = player.max_hp
    return "回復の泉で HP が全回復した！"
  return ""
