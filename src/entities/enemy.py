import json
import math
import os
import pygame
from src.settings import SCREEN_HEIGHT, SCREEN_WIDTH, WALL_THICKNESS
from src.systems.asset_manager import AssetManager
from src.entities.enemy_actions import (
    EnemyProjectile,
    SPECIAL_ACTIONS,
    Shockwave,
)
from src.combat.status_effects import (
    ActiveStatus,
    apply_status as _apply_status_effect,
    get_status_modifiers,
    parse_immune_statuses,
    step_statuses,
)

_ASSETS = AssetManager()

DIFFICULTY_PARAMS = {
    "easy": {"hp": 0.85, "atk": 0.85, "speed": 0.90, "windup": 1.25, "cd": 1.25, "strafe": 0.0},
    "normal": {"hp": 1.00, "atk": 1.00, "speed": 1.12, "windup": 0.88, "cd": 0.88, "strafe": 0.35},
    "hard": {"hp": 1.25, "atk": 1.25, "speed": 1.28, "windup": 0.68, "cd": 0.65, "strafe": 0.60},
}

INVALID_ACTION_VALUES = {"", "none", "null", "nan", "-"}


def _normalize_action_name(val) -> str | None:
  if val is None:
    return None
  s = str(val).strip().lower()
  if not s or s in INVALID_ACTION_VALUES:
    return None
  return s


def _parse_actions(data: dict) -> list[str]:
  raw_list: list = []
  extra = data.get("actions")
  if isinstance(extra, list):
    raw_list.extend(extra)
  elif isinstance(extra, str):
    raw_list.extend(extra.replace("、", ",").split(","))
  raw_list.extend([data.get("action_1"), data.get("action_2")])

  actions: list[str] = []
  for item in raw_list:
    name = _normalize_action_name(item)
    if name and name not in actions:
      actions.append(name)
  return actions


def _safe_int(val, default: int) -> int:
  if val is None or val == "":
    return default
  try:
    if isinstance(val, float) and math.isnan(val):
      return default
    return int(float(val))
  except (TypeError, ValueError):
    return default


def _safe_float(val, default: float) -> float:
  if val is None or val == "":
    return default
  try:
    res = float(val)
    return default if math.isnan(res) else res
  except (TypeError, ValueError):
    return default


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


class Enemy:

  def __init__(self, x: float, y: float, data: dict, difficulty: str = "normal"):
    self.data = data
    self.id = str(data.get("id") or "slime")
    self.name = str(data.get("name") or "スライム")
    self.rank = str(data.get("rank") or "weak")
    self.difficulty = difficulty if difficulty in DIFFICULTY_PARAMS else "normal"
    p = DIFFICULTY_PARAMS[self.difficulty]

    self.hp = max(1, int(_safe_int(data.get("hp"), 30) * p["hp"]))
    self.max_hp = self.hp
    self.atk = max(1, int(_safe_int(data.get("atk"), 10) * p["atk"]))
    self.speed = _safe_float(data.get("speed"), 90.0) * p["speed"]
    self.detect_range = _safe_float(data.get("detect_range"), 550.0)
    self.anim_time = 0.0
    self.exp = _safe_int(data.get("exp"), 15)
    self.windup_mult = p["windup"]
    self.cd_mult = p["cd"]
    self.strafe_power = p["strafe"]
    self.strafe_dir = 1 if (int(x) + int(y)) % 2 == 0 else -1

    self.actions = _parse_actions(data)
    self.action_cooldown = 2.6 * self.cd_mult
    self.action_index = 0
    self.pending_action: str | None = None
    self.last_player_pos = pygame.Vector2(x, y)

    self.projectiles: list[EnemyProjectile] = []
    self.shockwaves: list[Shockwave] = []
    self.punch_zones: list[dict] = []
    self.slash_jobs: list[dict] = []
    self.slash_effects: list[dict] = []
    self.beam_effects: list[dict] = []
    self.gas_zones: list[dict] = []
    self.laser_charge: dict | None = None
    self.gas_charge: dict | None = None
    self._last_gas_charge: dict | None = None
    self.laser_fire_timer: float = 0.0
    self.pending_special_damage: int = 0

    size = 64 if self.rank == "boss" else 38
    self.rect = pygame.Rect(0, 0, size, size)
    self.rect.center = (int(x), int(y))
    self.pos = pygame.Vector2(self.rect.center)

    self.hit_flash_timer = 0.0
    self.attack_cooldown = 0.5 * self.cd_mult
    self.attack_range = 78.0 if self.rank == "boss" else 56.0
    self.knockback_vel = pygame.Vector2(0, 0)
    self.pit_fall_timer = 0.0

    self.state = "chase"
    self.state_timer = 0.0
    self.attack_dir = pygame.Vector2(1, 0)
    self.attack_has_hit = False
    self.attack_rect: pygame.Rect | None = None

    tex = data.get("texture")
    self.texture = str(tex).strip() if tex else None

    self.immune_statuses: set[str] = parse_immune_statuses(
        data.get("immune_statuses")
    )
    self.instant_death_immune: bool = (
        self.rank == "boss"
        or _to_bool(data.get("instant_death_immune"), False)
    )
    self.statuses: dict[str, ActiveStatus] = {}
    self.status_damage_mult = 1.0

    eid = str(data.get("id", "")).strip()
    self.knockback_resist = float(
        data.get("knockback_resist", 1.0 if eid == "pitcher_plant" else 0.0))
    self.immovable = bool(data.get("immovable", self.knockback_resist >= 1.0))

  @property
  def is_alive(self) -> bool:
    return self.hp > 0

  def take_damage(self, amount: int):
    mods = get_status_modifiers(self.statuses)
    dmg = max(1, int(round(amount * mods["damage_taken_mult"])))
    self.hp = max(0, self.hp - dmg)
    self.hit_flash_timer = 0.12

  def is_status_immune(self, status_type: str) -> bool:
    key = (status_type or "").strip().lower()
    if key == "instant_death" and self.instant_death_immune:
      return True
    return "all" in self.immune_statuses or key in self.immune_statuses

  def apply_status(
      self,
      status_type: str,
      duration: float = 4.0,
      power: float = 0.03,
      rate: float = 0.02,
      def_down: float = 0.15,
      cd_mult: float = 1.2,
      speed_mult: float = 0.65,
      steps: list[float] | None = None,
  ) -> tuple[bool, str]:
    if not self.is_alive:
      return False, "dead"
    ok, reason = _apply_status_effect(
        self.statuses,
        status_type,
        duration=duration,
        power=power,
        rate=rate,
        def_down=def_down,
        cd_mult=cd_mult,
        speed_mult=speed_mult,
        steps=steps,
        immune_statuses=self.immune_statuses,
        is_boss=(self.rank == "boss"),
        instant_death_immune=self.instant_death_immune,
    )
    if ok and reason == "instant_kill":
      self.hp = 0
      self.hit_flash_timer = 0.2
    return ok, reason

  def update_statuses(self, dt: float) -> list[tuple[str, int]]:
    if not self.statuses or not self.is_alive:
      self.status_damage_mult = 1.0
      return []

    mods = get_status_modifiers(self.statuses)
    self.status_damage_mult = mods["damage_taken_mult"]

    events = step_statuses(self.statuses, dt, self.max_hp, tick_interval=1.0)
    dmg_events: list[tuple[str, int]] = []
    for kind, dmg in events:
      if not self.is_alive:
        break
      self.hp = max(0, self.hp - dmg)
      self.hit_flash_timer = max(self.hit_flash_timer, 0.08)
      dmg_events.append((kind, dmg))
    return dmg_events

  def apply_knockback(self, direction, force: float = 200.0):
    if getattr(self, "immovable", False) or float(getattr(self, "knockback_resist", 0.0)) >= 1.0:
      return
    vec = pygame.Vector2(direction)
    if vec.length_squared() <= 1e-6:
      return
    self.knockback_vel += vec.normalize() * float(force)
    if self.state == "windup":
      self.state = "chase"
      self.attack_cooldown = max(self.attack_cooldown, 0.35 * self.cd_mult)

  def _hits_pit(self, pos: pygame.Vector2, pits: list[dict]) -> bool:
    test_rect = self.rect.copy()
    test_rect.center = (int(pos.x), int(pos.y))
    return any(test_rect.colliderect(pit["rect"]) for pit in pits)

  def _move_avoiding_pits(self, step: pygame.Vector2, pits: list[dict]):
    if not pits:
      self.pos += step
      return
    cand = self.pos + step
    if not self._hits_pit(cand, pits):
      self.pos = cand
      return
    cand_x = pygame.Vector2(self.pos.x + step.x, self.pos.y)
    if not self._hits_pit(cand_x, pits):
      self.pos = cand_x
      return
    cand_y = pygame.Vector2(self.pos.x, self.pos.y + step.y)
    if not self._hits_pit(cand_y, pits):
      self.pos = cand_y
      return

  def _execute_special_action(self, action_name: str):
    handler = SPECIAL_ACTIONS.get(action_name)
    if handler is None:
      print(f"[enemy] WARNING: 未登録アクション '{action_name}' ({self.id})")
      return
    handler(self, self.last_player_pos)

  @staticmethod
  def _segment_circle_hit(
      p0: pygame.Vector2, p1: pygame.Vector2, center: pygame.Vector2, radius: float
  ) -> bool:
    seg = p1 - p0
    seg_len_sq = seg.length_squared()
    if seg_len_sq <= 1e-6:
      return p0.distance_to(center) <= radius
    t = max(0.0, min(1.0, (center - p0).dot(seg) / seg_len_sq))
    closest = p0 + seg * t
    return closest.distance_to(center) <= radius

  @staticmethod
  def _segment_rect_end(
      origin: pygame.Vector2, direction: pygame.Vector2, length: float, rect: pygame.Rect
  ) -> float | None:
    step = 12.0
    dist = step
    while dist <= length:
      pt = origin + direction * dist
      if rect.collidepoint(int(pt.x), int(pt.y)):
        return dist
      dist += step
    return None

  def check_special_hit(self, player_rect: pygame.Rect) -> int:
    total_dmg = 0
    kept_proj = []
    for p in self.projectiles:
      if p.rect.colliderect(player_rect):
        total_dmg += p.damage
      else:
        kept_proj.append(p)
    self.projectiles = kept_proj

    for sw in self.shockwaves:
      if sw.hits_player(player_rect):
        sw.has_hit = True
        total_dmg += sw.damage

    player_center = pygame.Vector2(player_rect.center)
    player_r = max(player_rect.width, player_rect.height) * 0.45
    for pz in self.punch_zones:
      if pz.get("has_hit"):
        continue
      if pz["pos"].distance_to(player_center) <= pz["radius"] + player_r:
        pz["has_hit"] = True
        total_dmg += pz["damage"]

    for bm in self.beam_effects:
      if bm.get("has_hit"):
        continue
      start = bm["start"]
      end = bm["end"]
      half_w = float(bm.get("width", 18.0)) * 0.5
      if self._segment_circle_hit(start, end, player_center, half_w + player_r):
        if bm.get("tick_damage", False):
          if bm.get("hit_cd", 0.0) <= 0.0:
            bm["hit_cd"] = float(bm.get("hit_interval", 0.22))
            total_dmg += bm["damage"]
        else:
          bm["has_hit"] = True
          total_dmg += bm["damage"]

    for gz in self.gas_zones:
      if gz.get("hit_done") and not gz.get("tick_damage", False):
        continue
      if gz.get("tick_cd", 0.0) > 0.0:
        continue

      origin = pygame.Vector2(gz["origin"])
      to_player = player_center - origin
      dist = to_player.length()
      max_range = float(gz.get("range", 240.0)) + player_r
      if dist > max_range:
        continue

      if gz.get("shape") == "cone":
        base_dir = pygame.Vector2(gz["dir"])
        if base_dir.length_squared() > 1e-6 and dist > 1e-6:
          cos_half = float(gz.get("cos_half_angle", 0.80))
          if base_dir.normalize().dot(to_player.normalize()) < cos_half:
            continue
      else:
        if dist > float(gz.get("radius", 92.0)) + player_r:
          continue

      gz["tick_cd"] = float(gz.get("tick_interval", 0.35))
      gz["hit_done"] = True
      total_dmg += int(gz.get("damage", 1))
      status_id = gz.get("status_id")
      if status_id:
        gz["pending_status"] = (
            status_id,
            float(gz.get("status_duration", 3.5)),
            float(gz.get("status_power", 0.03)),
        )

    if self.pending_special_damage > 0:
      total_dmg += self.pending_special_damage
      self.pending_special_damage = 0
    return total_dmg

  def update(
      self,
      dt: float,
      player_pos: pygame.Vector2,
      pits: list[dict] | None = None,
      obstacles: list[dict] | None = None,
  ):
    pit_list = pits or []
    obs_list = obstacles or []
    self.last_player_pos = pygame.Vector2(player_pos)
    self.anim_time += dt
    if self.hit_flash_timer > 0:
      self.hit_flash_timer -= dt
    if self.attack_cooldown > 0:
      self.attack_cooldown -= dt
    if self.action_cooldown > 0:
      self.action_cooldown -= dt
    if self.laser_fire_timer > 0:
      self.laser_fire_timer = max(0.0, self.laser_fire_timer - dt)

    mods = get_status_modifiers(self.statuses)
    speed_mult = mods["speed_mult"]
    shock_cd_mult = mods["cooldown_mult"]

    def _is_solid_obstacle(ob) -> bool:
      if isinstance(ob, dict):
        for key in ("solid", "is_solid"):
          if key in ob:
            return _to_bool(ob.get(key), True)
        data = ob.get("data")
        if isinstance(data, dict) and "solid" in data:
          return _to_bool(data.get("solid"), True)
        return True
      for attr in ("solid", "is_solid"):
        if hasattr(ob, attr):
          return _to_bool(getattr(ob, attr), True)
      return True

    kept_proj = []
    for p in self.projectiles:
      if not p.update(dt):
        continue
      hit_solid = False
      for ob in obs_list:
        if not _is_solid_obstacle(ob):
          continue
        rect = ob.get("rect") if isinstance(
            ob, dict) else getattr(ob, "rect", None)
        if rect is not None and p.rect.colliderect(rect):
          hit_solid = True
          break
      if not hit_solid:
        kept_proj.append(p)
    self.projectiles = kept_proj

    self.shockwaves = [sw for sw in self.shockwaves if sw.update(dt)]
    next_zones = []
    for pz in self.punch_zones:
      pz["timer"] -= dt
      if pz["timer"] > 0.0:
        next_zones.append(pz)
    self.punch_zones = next_zones

    next_slashes = []
    for job in self.slash_jobs:
      job["timer"] -= dt
      interval = max(0.01, float(job.get("interval", 0.08)))
      while job["remaining"] > 0 and job["timer"] <= 0.0:
        job["timer"] += interval
        job["remaining"] -= 1
        origin = pygame.Vector2(self.pos)
        slash_dir = pygame.Vector2(job.get("dir", (1.0, 0.0)))
        if slash_dir.length_squared() <= 1e-6:
          slash_dir = pygame.Vector2(1.0, 0.0)
        else:
          slash_dir = slash_dir.normalize()
        angle_offset = (5 - job["remaining"]) * 0.45
        draw_dir = slash_dir.rotate_rad(angle_offset)
        self.slash_effects.append({
            "pos": origin + draw_dir * 28.0,
            "dir": draw_dir,
            "radius": float(job.get("radius", 135.0)) * 0.45,
            "timer": 0.14,
            "duration": 0.14,
        })
        if player_pos.distance_to(self.pos) <= job["radius"]:
          self.pending_special_damage += job["damage"]
      if job["remaining"] > 0:
        next_slashes.append(job)
    self.slash_jobs = next_slashes

    next_effects = []
    for fx in self.slash_effects:
      fx["timer"] -= dt
      if fx["timer"] > 0.0:
        next_effects.append(fx)
    self.slash_effects = next_effects

    next_beams = []
    for bm in self.beam_effects:
      bm["timer"] -= dt
      if bm.get("hit_cd", 0.0) > 0.0:
        bm["hit_cd"] = max(0.0, bm["hit_cd"] - dt)
      if bm["timer"] <= 0.0:
        continue

      origin = pygame.Vector2(bm.get("origin", bm.get("start", self.pos)))
      direction = pygame.Vector2(bm["dir"])
      if direction.length_squared() <= 1e-6:
        direction = pygame.Vector2(1.0, 0.0)
      else:
        direction = direction.normalize()

      max_len = float(bm.get("length", 440.0))
      if not bm.get("pierce_solid", False):
        clipped_len = max_len
        for ob in obs_list:
          if not _is_solid_obstacle(ob):
            continue
          rect = (
              ob.get("rect") if isinstance(
                  ob, dict) else getattr(ob, "rect", None)
          )
          if rect is None:
            continue
          hit_dist = self._segment_rect_end(
              origin, direction, clipped_len, rect
          )
          if hit_dist is not None and hit_dist < clipped_len:
            clipped_len = hit_dist
        bm["start"] = origin
        bm["end"] = origin + direction * clipped_len
      else:
        bm["start"] = origin
        bm["end"] = origin + direction * max_len

      next_beams.append(bm)
    self.beam_effects = next_beams

    next_gas = []
    for gz in self.gas_zones:
      gz["timer"] -= dt
      if gz.get("tick_cd", 0.0) > 0.0:
        gz["tick_cd"] = max(0.0, gz["tick_cd"] - dt)
      if gz["timer"] > 0.0:
        next_gas.append(gz)
    self.gas_zones = next_gas

    diff = player_pos - self.pos
    dist = diff.length()

    if self.state == "chase":
      self.attack_rect = None
      if self.actions and self.action_cooldown <= 0 and dist <= self.detect_range:
        self.pending_action = self.actions[self.action_index % len(
            self.actions)]
        self.action_index += 1
        if self.pending_action == "water_laser":
          direction = diff.normalize() if dist > 1e-6 else pygame.Vector2(1, 0)
          self.laser_charge = {
              "timer": 2.0,
              "duration": 2.0,
              "dir": direction,
              "aim_pos": pygame.Vector2(player_pos),
              "length": 440.0,
          }
          self.pending_action = None
          self.state = "laser_charge"
        elif self.pending_action == "gas_charge":
          handler = SPECIAL_ACTIONS.get("gas_charge")
          if handler is not None:
            handler(self, player_pos)
          self.pending_action = None
          self.state = "gas_charge"
        else:
          self.state = "special_windup"
          self.state_timer = 0.65 * self.windup_mult * shock_cd_mult
      elif self.attack_range < dist <= self.detect_range:
        direction = diff.normalize()
        if self.strafe_power > 0 and dist < 240:
          perp = pygame.Vector2(-direction.y, direction.x) * self.strafe_dir
          wave = math.sin(self.anim_time * 2.5) * self.strafe_power
          direction = (direction + perp * wave).normalize()
        self._move_avoiding_pits(
            direction * self.speed * speed_mult * dt, pit_list)
      elif dist <= self.attack_range and self.attack_cooldown <= 0:
        self.state = "windup"
        base_windup = 0.42 if self.rank == "boss" else 0.32
        self.state_timer = base_windup * self.windup_mult * shock_cd_mult
        self.attack_dir = diff.normalize() if dist > 0 else pygame.Vector2(1, 0)
        self.attack_has_hit = False

    elif self.state == "laser_charge":
      if self.laser_charge is not None:
        self.laser_charge["timer"] -= dt
        if self.laser_charge["timer"] <= 0.0:
          charge = self.laser_charge
          self.laser_charge = None
          handler = SPECIAL_ACTIONS.get("water_laser")
          if handler is not None:
            try:
              handler(self, charge["aim_pos"], locked_dir=charge["dir"])
            except TypeError:
              handler(self, charge["aim_pos"])
          self.laser_fire_timer = 0.32
          self.state = "laser_firing"
          self.state_timer = 0.32
      else:
        self.state = "chase"
        self.action_cooldown = 3.2 * self.cd_mult * shock_cd_mult

    elif self.state == "laser_firing":
      self.state_timer -= dt
      if self.state_timer <= 0.0 and self.laser_fire_timer <= 0.0:
        self.state = "chase"
        self.action_cooldown = 3.2 * self.cd_mult * shock_cd_mult

    elif self.state == "gas_charge":
      if self.gas_charge is not None:
        gc = self.gas_charge
        gc["timer"] -= dt
        phase = gc.get("phase", "select")
        if phase == "select":
          if gc["timer"] <= 0.0:
            # 第2段階: 選んだ缶を吸う状態へ移行（狙いも更新）
            diff_aim = player_pos - self.pos
            if diff_aim.length_squared() > 1e-6:
              gc["dir"] = diff_aim.normalize()
            gc["aim_pos"] = pygame.Vector2(player_pos)
            gc["phase"] = "inhale"
            inhale_dur = float(gc.get("inhale_duration", 0.90))
            gc["duration"] = inhale_dur
            gc["timer"] = inhale_dur
        else:
          if gc["timer"] <= 0.0:
            charge = dict(gc)
            self._last_gas_charge = charge
            self.gas_charge = None
            # action_1(gas_charge) の直後に action_2(gas_bress) が重複発火しないよう進める
            if self.id == "ductopus" and self.actions:
              cur_idx = (self.action_index - 1) % len(self.actions)
              if self.actions[cur_idx] == "gas_charge":
                next_idx = (self.action_index) % len(self.actions)
                if self.actions[next_idx] == "gas_bress":
                  self.action_index = (
                      self.action_index + 1) % len(self.actions)
            handler = SPECIAL_ACTIONS.get("gas_bress")
            if handler is not None:
              handler(self, charge["aim_pos"])
            self.state = "gas_bress_firing"
            self.state_timer = 0.70
      else:
        self.state = "chase"
        self.action_cooldown = 3.2 * self.cd_mult * shock_cd_mult

    elif self.state == "gas_bress_firing":
      self.state_timer -= dt
      if self.state_timer <= 0.0:
        self.state = "chase"
        self.action_cooldown = 3.2 * self.cd_mult * shock_cd_mult
    elif self.state == "gas_bress_firing":
      self.state_timer -= dt
      if self.state_timer <= 0.0:
        self.state = "chase"
        self.action_cooldown = 3.2 * self.cd_mult * shock_cd_mult

    elif self.state == "special_windup":
      self.state_timer -= dt
      if self.state_timer <= 0:
        if self.pending_action == "water_laser":
          direction = diff.normalize() if dist > 1e-6 else pygame.Vector2(1, 0)
          self.laser_charge = {
              "timer": 2.0,
              "duration": 2.0,
              "dir": direction,
              "aim_pos": pygame.Vector2(player_pos),
              "length": 440.0,
          }
          self.pending_action = None
          self.state = "laser_charge"
        elif self.pending_action == "gas_charge":
          handler = SPECIAL_ACTIONS.get("gas_charge")
          if handler is not None:
            handler(self, player_pos)
          self.pending_action = None
          self.state = "gas_charge"
        else:
          if self.pending_action:
            self._execute_special_action(self.pending_action)
          self.pending_action = None
          self.state = "chase"
          self.action_cooldown = 3.2 * self.cd_mult * shock_cd_mult

    elif self.state == "windup":
      self.state_timer -= dt
      if self.state_timer <= 0:
        self.state = "attack"
        self.state_timer = 0.18

    elif self.state == "attack":
      self.state_timer -= dt
      lunge_speed = (280.0 if self.rank == "boss" else 235.0) * (
          1.1 if self.difficulty == "hard" else 1.0
      ) * speed_mult
      self._move_avoiding_pits(self.attack_dir * lunge_speed * dt, pit_list)

      atk_size = 56 if self.rank == "boss" else 34
      atk_center = self.pos + self.attack_dir * (self.rect.width * 0.55)
      self.attack_rect = pygame.Rect(0, 0, atk_size, atk_size)
      self.attack_rect.center = (int(atk_center.x), int(atk_center.y))

      if self.state_timer <= 0:
        self.state = "chase"
        self.attack_rect = None
        base_cd = 1.15 if self.rank == "boss" else 0.95
        self.attack_cooldown = base_cd * self.cd_mult * shock_cd_mult

    if self.knockback_vel.length_squared() > 1.0:
      self.pos += self.knockback_vel * dt
      self.knockback_vel *= max(0.0, 1.0 - dt * 10.0)

    half = self.rect.width // 2
    self.pos.x = max(WALL_THICKNESS + half,
                     min(SCREEN_WIDTH - WALL_THICKNESS - half, self.pos.x))
    self.pos.y = max(WALL_THICKNESS + half,
                     min(SCREEN_HEIGHT - WALL_THICKNESS - half, self.pos.y))
    self.rect.center = (int(self.pos.x), int(self.pos.y))

  def draw(self, surface: pygame.Surface):
    for sw in self.shockwaves:
      sw.draw(surface)

    for pz in self.punch_zones:
      ratio = max(0.0, pz["timer"] / max(0.001, pz["duration"]))
      alpha = int(170 * ratio)
      r = int(pz["radius"])
      s = pygame.Surface((r * 2 + 12, r * 2 + 12), pygame.SRCALPHA)
      c = (r + 6, r + 6)
      pygame.draw.circle(s, (190, 145, 105, alpha), c, r)
      pygame.draw.circle(s, (255, 235, 200, min(255, alpha + 50)), c, r, 3)
      surface.blit(s, (int(pz["pos"].x - c[0]), int(pz["pos"].y - c[1])))

    for fx in self.slash_effects:
      ratio = max(0.0, fx["timer"] / max(0.001, fx["duration"]))
      alpha = int(220 * ratio)
      r = int(fx["radius"])
      s = pygame.Surface((r * 2 + 16, r * 2 + 16), pygame.SRCALPHA)
      c = (r + 8, r + 8)
      perp = pygame.Vector2(-fx["dir"].y, fx["dir"].x) * r
      p0 = (c[0] - perp.x, c[1] - perp.y)
      p1 = (c[0] + perp.x, c[1] + perp.y)
      pygame.draw.line(s, (180, 255, 235, alpha), p0, p1, 6)
      pygame.draw.line(s, (255, 255, 255, alpha), p0, p1, 2)
      pygame.draw.circle(s, (140, 235, 215, alpha // 4), c, r, 2)
      surface.blit(s, (int(fx["pos"].x - c[0]), int(fx["pos"].y - c[1])))

    gas_colors = {
        "poison": (125, 215, 95),
        "burn": (255, 110, 50),
        "frostbite": (120, 210, 255),
        "shock": (255, 230, 70),
        "slow": (175, 135, 255),
    }

    for gz in self.gas_zones:
      if not isinstance(gz, dict):
        continue
      ratio = max(
          0.0,
          float(gz.get("timer", 0.0)) /
          max(0.001, float(gz.get("duration", 1.0))),
      )
      alpha = int(155 * ratio)
      raw_col = gas_colors.get(
          str(gz.get("status_id", "poison")),
          gz.get("color", (125, 210, 90)),
      )
      rgb = (
          (int(raw_col[0]), int(raw_col[1]), int(raw_col[2]))
          if isinstance(raw_col, (tuple, list)) and len(raw_col) >= 3
          else (125, 210, 90)
      )

      if gz.get("shape") == "cone":
        origin = pygame.Vector2(gz.get("origin", self.pos))
        rng = float(gz.get("range", 320.0))
        base_dir = pygame.Vector2(gz.get("dir", (1.0, 0.0)))
        if base_dir.length_squared() <= 1e-6:
          base_dir = pygame.Vector2(1.0, 0.0)
        else:
          base_dir = base_dir.normalize()
        spread_deg = float(gz.get("spread_deg", 96.0))
        pad = int(rng) + 16
        surf = pygame.Surface((pad * 2, pad * 2), pygame.SRCALPHA)
        cx = float(pad)
        cy = float(pad)
        steps = 16
        poly_pts: list[tuple[float, float]] = [(cx, cy)]
        for i in range(steps + 1):
          frac = -0.5 + (i / steps)
          v = base_dir.rotate(spread_deg * frac) * rng
          poly_pts.append((cx + float(v.x), cy + float(v.y)))
        pygame.draw.polygon(surf, (rgb[0], rgb[1], rgb[2], alpha), poly_pts)
        pygame.draw.polygon(
            surf, (245, 255, 240, min(255, alpha + 60)), poly_pts, 2
        )
        surface.blit(surf, (int(origin.x - pad), int(origin.y - pad)))
      else:
        r = int(gz.get("radius", 92.0))
        s = pygame.Surface((r * 2 + 16, r * 2 + 16), pygame.SRCALPHA)
        c = (r + 8, r + 8)
        circle_alpha = int(115 * ratio)
        pygame.draw.circle(s, (rgb[0], rgb[1], rgb[2], circle_alpha), c, r)
        pygame.draw.circle(
            s, (rgb[0], rgb[1], rgb[2], min(
                255, circle_alpha + 45)), c, int(r * 0.65)
        )
        pygame.draw.circle(
            s, (210, 255, 170, min(255, circle_alpha + 60)), c, r, 2
        )
        pos = pygame.Vector2(gz.get("pos", gz.get("origin", self.pos)))
        surface.blit(s, (int(pos.x - c[0]), int(pos.y - c[1])))

    if self.gas_charge is not None:
      gc = self.gas_charge
      ratio = max(0.0, gc["timer"] / max(0.001, gc["duration"]))
      col = gas_colors.get(gc.get("status_id", "poison"), (125, 215, 95))[:3]
      phase = gc.get("phase", "select")
      if phase == "select":
        # 第1段階: 缶を掲げるリング
        r = 34
        s = pygame.Surface((r * 2 + 16, r * 2 + 16), pygame.SRCALPHA)
        c = (r + 8, r + 8)
        pygame.draw.circle(s, (*col, 170), c, r, 4)
        surface.blit(s, (int(self.pos.x - c[0]), int(self.pos.y - c[1] - 28)))
      else:
        # 第2段階: 吸い込み（外側から中心へ収縮）
        r = int(14 + 54 * ratio)
        s = pygame.Surface((r * 2 + 16, r * 2 + 16), pygame.SRCALPHA)
        c = (r + 8, r + 8)
        pygame.draw.circle(s, (*col, 190), c, r, 4)
        surface.blit(s, (int(self.pos.x - c[0]), int(self.pos.y - c[1])))
      label = gc.get("can_label") or gc.get("status_id", "GAS")
      tag = "缶選択" if phase == "select" else "吸引中"
      lbl_font = pygame.font.SysFont("meiryo", 14, bold=True)
      txt = lbl_font.render(f"{tag}:{label}", True, (255, 255, 255))
      surface.blit(
          txt, (int(self.pos.x - txt.get_width() // 2), int(self.rect.top - 28)))

    if self.gas_charge is not None:
      gc = self.gas_charge
      ratio = max(0.0, gc["timer"] / max(0.001, gc["duration"]))
      col = gas_colors.get(gc.get("status_id", "poison"), (125, 215, 95))
      r = int(26 + 58 * ratio)
      s = pygame.Surface((r * 2 + 16, r * 2 + 16), pygame.SRCALPHA)
      c = (r + 8, r + 8)
      pygame.draw.circle(s, (*col[:3], 130), c, r, 4)
      surface.blit(s, (int(self.pos.x - c[0]), int(self.pos.y - c[1])))

    if self.laser_charge is not None:
      lc = self.laser_charge
      progress = 1.0 - max(0.0, lc["timer"] / max(0.001, lc["duration"]))
      direction = pygame.Vector2(lc["dir"])
      start = pygame.Vector2(self.pos)
      end = start + direction * float(lc.get("length", 440.0))

      min_x = int(min(start.x, end.x) - 24)
      min_y = int(min(start.y, end.y) - 24)
      max_x = int(max(start.x, end.x) + 24)
      max_y = int(max(start.y, end.y) + 24)
      surf = pygame.Surface(
          (max(16, max_x - min_x), max(16, max_y - min_y)), pygame.SRCALPHA
      )
      p0 = (start.x - min_x, start.y - min_y)
      p1 = (end.x - min_x, end.y - min_y)
      pygame.draw.line(surf, (90, 210, 255, 70), p0, p1, 6)
      core_alpha = int(70 + 185 * progress)
      core_w = 2 if progress < 0.8 else 5
      pygame.draw.line(surf, (210, 250, 255, core_alpha), p0, p1, core_w)
      surface.blit(surf, (min_x, min_y))

    for bm in self.beam_effects:
      ratio = max(0.0, bm["timer"] / max(0.001, bm["duration"]))
      alpha = int(230 * ratio)
      width = max(4, int(bm.get("width", 18.0) * (0.5 + 0.5 * ratio)))
      start = bm["start"]
      end = bm["end"]

      min_x = int(min(start.x, end.x) - width - 12)
      min_y = int(min(start.y, end.y) - width - 12)
      max_x = int(max(start.x, end.x) + width + 12)
      max_y = int(max(start.y, end.y) + width + 12)
      w = max(16, max_x - min_x)
      h = max(16, max_y - min_y)

      surf = pygame.Surface((w, h), pygame.SRCALPHA)
      p0 = (start.x - min_x, start.y - min_y)
      p1 = (end.x - min_x, end.y - min_y)

      outer_col = (*bm.get("color", (70, 195, 255))[:3], alpha)
      core_col = (*bm.get("core_color", (215, 250, 255))
                  [:3], min(255, alpha + 25))
      pygame.draw.line(surf, outer_col, p0, p1, width + 6)
      pygame.draw.line(surf, core_col, p0, p1, max(3, width // 2))

      surface.blit(surf, (min_x, min_y))

    if self.hit_flash_timer > 0:
      color = (255, 255, 255)
    elif self.state in (
        "special_windup",
        "laser_charge",
        "laser_firing",
        "gas_charge",
        "gas_bress_firing",
    ):
      blink = int(self.anim_time * 28) % 2 == 0
      color = (255, 220, 90) if blink else (210, 120, 255)
    elif self.state == "windup":
      blink = int(self.anim_time * 24) % 2 == 0
      color = (255, 90, 90) if blink else (255, 200, 120)
    elif self.state == "attack":
      color = (255, 60, 60)
    elif self.rank == "boss":
      color = (160, 40, 100)
    elif self.rank == "strong":
      color = (220, 120, 40)
    else:
      color = (60, 190, 90)

    shake_x = (
        int(math.sin(self.anim_time * 60.0) * 3)
        if self.state in (
            "windup",
            "special_windup",
            "laser_charge",
            "laser_firing",
            "gas_charge",
            "gas_bress_firing",
        )
        else 0
    )
    bob = int(math.sin(self.anim_time * 5.0) *
              3) if self.state == "chase" else 0
    draw_rect = self.rect.move(shake_x, bob)

    img = _ASSETS.get_image(self.texture, draw_rect.w,
                            draw_rect.h) if self.texture else None
    if img is not None:
      surface.blit(img, draw_rect.topleft)
    else:
      pygame.draw.rect(surface, color, draw_rect, border_radius=8)

    if self.state == "attack" and self.attack_rect is not None:
      atk_surf = pygame.Surface(
          (self.attack_rect.w, self.attack_rect.h), pygame.SRCALPHA)
      atk_surf.fill((255, 80, 80, 110))
      surface.blit(atk_surf, self.attack_rect.topleft)

    for p in self.projectiles:
      draw_fn = getattr(p, "draw", None)
      if callable(draw_fn):
        draw_fn(surface)
      else:
        pos = getattr(p, "pos", None)
        if pos is not None:
          rad = int(getattr(p, "radius", 9))
          col = getattr(p, "color", (255, 110, 180))
          pygame.draw.circle(surface, col, (int(pos.x), int(pos.y)), rad)

    bar_w = self.rect.width
    bar_h = 6
    bar_x = self.rect.left
    bar_y = self.rect.top - 10
    ratio = self.hp / self.max_hp if self.max_hp > 0 else 0
    pygame.draw.rect(surface, (60, 60, 60), (bar_x, bar_y, bar_w, bar_h))
    pygame.draw.rect(surface, (230, 60, 60),
                     (bar_x, bar_y, int(bar_w * ratio), bar_h))


def load_enemies_data(json_path: str = "data/enemies.json") -> list[dict]:
  if not os.path.exists(json_path):
    return []
  with open(json_path, "r", encoding="utf-8") as f:
    data = json.load(f)
  return data if isinstance(data, list) else []
