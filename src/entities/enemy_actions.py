import math
import random
from typing import TYPE_CHECKING
import pygame
from src.settings import SCREEN_HEIGHT, SCREEN_WIDTH, WALL_THICKNESS

if TYPE_CHECKING:
  from src.entities.enemy import Enemy

GAS_STATUS_POOL = ("burn", "poison", "frostbite", "shock")
GAS_CAN_LABELS = {
    "burn": "火傷缶",
    "poison": "毒缶",
    "shock": "KANDEN缶",
}

class EnemyProjectile:

  def __init__(
      self,
      x: float,
      y: float,
      vel: pygame.Vector2,
      damage: int,
      radius: int = 9,
      color=(255, 110, 180),
      action_id: str = "",
      from_enemy: bool = True,
  ):
    self.pos = pygame.Vector2(x, y)
    self.vel = vel
    self.damage = damage
    self.radius = radius
    self.color = color
    self.action_id = action_id
    self.from_enemy = from_enemy
    self.owner = "enemy" if from_enemy else "player"
    self.rect = pygame.Rect(0, 0, radius * 2, radius * 2)
    self.rect.center = (int(x), int(y))

  def update(self, dt: float) -> bool:
    self.pos += self.vel * dt
    self.rect.center = (int(self.pos.x), int(self.pos.y))
    if (
        self.pos.x < WALL_THICKNESS
        or self.pos.x > SCREEN_WIDTH - WALL_THICKNESS
        or self.pos.y < WALL_THICKNESS
        or self.pos.y > SCREEN_HEIGHT - WALL_THICKNESS
    ):
      return False
    return True

  def draw(self, surface: pygame.Surface):
    pygame.draw.circle(
        surface, self.color, (int(self.pos.x), int(self.pos.y)), self.radius
    )
    pygame.draw.circle(
        surface,
        (255, 255, 255),
        (int(self.pos.x), int(self.pos.y)),
        self.radius,
        2,
    )


class Shockwave:

  def __init__(
      self,
      x: float,
      y: float,
      damage: int,
      max_radius: float = 210.0,
      speed: float = 280.0,
  ):
    self.pos = pygame.Vector2(x, y)
    self.damage = damage
    self.radius = 24.0
    self.max_radius = max_radius
    self.speed = speed
    self.thickness = 14
    self.has_hit = False

  def update(self, dt: float) -> bool:
    self.radius += self.speed * dt
    return self.radius < self.max_radius

  def hits_player(self, player_rect: pygame.Rect) -> bool:
    if self.has_hit:
      return False
    dist = self.pos.distance_to(pygame.Vector2(player_rect.center))
    return abs(dist - self.radius) <= self.thickness + player_rect.width * 0.35

  def draw(self, surface: pygame.Surface):
    ratio = max(0.0, 1.0 - self.radius / self.max_radius)
    alpha = int(220 * ratio)
    r = int(self.radius)
    s = pygame.Surface((r * 2 + 16, r * 2 + 16), pygame.SRCALPHA)
    center = (r + 8, r + 8)
    pygame.draw.circle(s, (255, 160, 60, alpha), center, r, self.thickness)
    pygame.draw.circle(s, (255, 240, 180, alpha), center, r, 3)
    surface.blit(s, (int(self.pos.x - center[0]), int(self.pos.y - center[1])))


def _action_shockwave(enemy: "Enemy", _player_pos: pygame.Vector2):
  enemy.shockwaves.append(
      Shockwave(enemy.pos.x, enemy.pos.y, damage=max(1, int(enemy.atk * 0.9)))
  )


def _action_radial_shot(enemy: "Enemy", _player_pos: pygame.Vector2):
  count = 8
  shot_speed = 210.0 if enemy.difficulty != "hard" else 255.0
  dmg = max(1, int(enemy.atk * 0.7))
  for i in range(count):
    angle = (math.pi * 2 / count) * i
    vel = pygame.Vector2(math.cos(angle), math.sin(angle)) * shot_speed
    enemy.projectiles.append(
        EnemyProjectile(
            enemy.pos.x,
            enemy.pos.y,
            vel,
            damage=dmg,
            action_id="radial_shot",
            from_enemy=True,
        )
    )


def _action_aimed_shot(enemy: "Enemy", player_pos: pygame.Vector2):
  diff = player_pos - enemy.pos
  direction = (
      diff.normalize() if diff.length_squared() > 0 else pygame.Vector2(1, 0)
  )
  shot_speed = 280.0 if enemy.difficulty != "hard" else 330.0
  dmg = max(1, int(enemy.atk * 0.85))
  enemy.projectiles.append(
      EnemyProjectile(
          enemy.pos.x,
          enemy.pos.y,
          direction * shot_speed,
          damage=dmg,
          radius=10,
          color=(255, 190, 70),
          action_id="aimed_shot",
          from_enemy=True,
      )
  )


def _action_poison_shot(enemy: "Enemy", player_pos: pygame.Vector2):
  diff = player_pos - enemy.pos
  direction = (
      diff.normalize() if diff.length_squared() > 0 else pygame.Vector2(1, 0)
  )
  shot_speed = 230.0 if enemy.difficulty != "hard" else 275.0
  dmg = max(1, int(enemy.atk * 0.75))
  enemy.projectiles.append(
      EnemyProjectile(
          enemy.pos.x,
          enemy.pos.y,
          direction * shot_speed,
          damage=dmg,
          radius=9,
          color=(140, 230, 90),
          action_id="poison_shot",
          from_enemy=True,
      )
  )


def _action_giar_shot(enemy: "Enemy", player_pos: pygame.Vector2):
  diff = player_pos - enemy.pos
  direction = (
      diff.normalize() if diff.length_squared() > 0 else pygame.Vector2(1, 0)
  )
  shot_speed = 250.0 if enemy.difficulty != "hard" else 300.0
  dmg = max(1, int(enemy.atk * 0.80))
  enemy.projectiles.append(
      EnemyProjectile(
          enemy.pos.x,
          enemy.pos.y,
          direction * shot_speed,
          damage=dmg,
          radius=10,
          color=(190, 200, 215),
          action_id="giar_shot",
          from_enemy=True,
      )
  )


def _action_punch(enemy: "Enemy", player_pos: pygame.Vector2):
  diff = player_pos - enemy.pos
  direction = (
      diff.normalize() if diff.length_squared() > 1e-6 else pygame.Vector2(1, 0)
  )
  offset = min(56.0, max(36.0, enemy.rect.width * 1.15))
  hit_pos = enemy.pos + direction * offset
  dmg = max(1, int(round(enemy.atk * 1.2)))
  enemy.punch_zones.append({
      "pos": hit_pos,
      "radius": 44.0,
      "damage": dmg,
      "timer": 0.22,
      "duration": 0.22,
      "has_hit": False,
  })


def _action_air_slash(enemy: "Enemy", player_pos: pygame.Vector2):
  diff = player_pos - enemy.pos
  direction = (
      diff.normalize() if diff.length_squared() > 1e-6 else pygame.Vector2(1, 0)
  )
  hits = 5
  each_dmg = max(1, int(round(enemy.atk * 0.25)))
  enemy.slash_jobs.append({
      "remaining": hits,
      "interval": 0.08,
      "timer": 0.0,
      "damage": each_dmg,
      "radius": 135.0,
      "dir": direction,
  })


def _action_water_laser(
    enemy: "Enemy",
    player_pos: pygame.Vector2,
    locked_dir: pygame.Vector2 | None = None,
):
  if locked_dir is not None and locked_dir.length_squared() > 1e-6:
    direction = pygame.Vector2(locked_dir).normalize()
  else:
    diff = player_pos - enemy.pos
    direction = (
        diff.normalize() if diff.length_squared() > 1e-6 else pygame.Vector2(1, 0)
    )
  origin = pygame.Vector2(enemy.pos)
  length = 440.0
  dmg = max(1, int(round(enemy.atk * 0.95)))
  enemy.beam_effects.append({
      "dir": direction,
      "origin": origin,
      "start": origin.copy(),
      "end": origin + direction * length,
      "length": length,
      "width": 20.0,
      "damage": dmg,
      "timer": 0.32,
      "duration": 0.32,
      "has_hit": False,
      "tick_damage": False,
      "pierce_solid": False,
      "rainbow": False,
      "color": (60, 195, 255),
      "core_color": (220, 250, 255),
  })


def _action_gas_charge(enemy: "Enemy", player_pos: pygame.Vector2):
  chosen_status = random.choice(GAS_STATUS_POOL)
  diff = player_pos - enemy.pos
  direction = (
      diff.normalize() if diff.length_squared() > 1e-6 else pygame.Vector2(1, 0)
  )
  enemy.gas_charge = {
      "status_id": chosen_status,
      "dir": direction,
      "aim_pos": pygame.Vector2(player_pos),
      "timer": 1.2,
      "duration": 1.2,
  }


def _action_gas_bress(enemy: "Enemy", player_pos: pygame.Vector2):
  charge = getattr(enemy, "_last_gas_charge", None)
  status_id = "poison"
  direction = None
  if isinstance(enemy.gas_charge, dict):
    status_id = enemy.gas_charge.get("status_id", status_id)
    direction = enemy.gas_charge.get("dir")
  elif isinstance(charge, dict):
    status_id = charge.get("status_id", status_id)
    direction = charge.get("dir")

  if direction is None or pygame.Vector2(direction).length_squared() <= 1e-6:
    diff = player_pos - enemy.pos
    direction = (
        diff.normalize() if diff.length_squared() > 1e-6 else pygame.Vector2(1, 0)
    )
  else:
    direction = pygame.Vector2(direction).normalize()

  dmg = max(1, int(round(enemy.atk * 0.65)))
  enemy.gas_zones.append({
      "shape": "cone",
      "origin": pygame.Vector2(enemy.pos),
      "dir": direction,
      "range": 250.0,
      "spread_deg": 68.0,
      "cos_half_angle": 0.80,
      "damage": dmg,
      "timer": 0.55,
      "duration": 0.55,
      "tick_cd": 0.0,
      "tick_interval": 0.25,
      "tick_damage": True,
      "status_id": status_id,
      "status_duration": 3.5,
      "status_power": 0.03,
  })


def _action_gas_cloud(enemy: "Enemy", player_pos: pygame.Vector2):
  diff = player_pos - enemy.pos
  direction = (
      diff.normalize() if diff.length_squared() > 1e-6 else pygame.Vector2(1, 0)
  )
  center = pygame.Vector2(enemy.pos) + direction * 70.0
  dmg = max(1, int(round(enemy.atk * 0.35)))
  enemy.gas_zones.append({
      "pos": center,
      "origin": center,
      "radius": 92.0,
      "damage": dmg,
      "timer": 3.2,
      "duration": 3.2,
      "tick_cd": 0.0,
      "tick_interval": 0.65,
      "status_id": "poison",
      "status_duration": 3.0,
      "status_power": 0.02,
      "color": (125, 210, 90),
  })


def _action_debug(enemy: "Enemy", player_pos: pygame.Vector2):
  setattr(enemy, "debug_toast", f"[DBG] {enemy.name}({enemy.id}) 技発動")


SPECIAL_ACTIONS = {
    "shockwave": _action_shockwave,
    "radial_shot": _action_radial_shot,
    "aimed_shot": _action_aimed_shot,
    "poison_shot": _action_poison_shot,
    "debug": _action_debug,
    "giar_shot": _action_giar_shot,
    "water_laser": _action_water_laser,
    "punch": _action_punch,
    "air_slash": _action_air_slash,
    "gas_charge": _action_gas_charge,
    "gas_bress": _action_gas_bress,
    "gas_cloud": _action_gas_cloud,
    "poison_gas": _action_gas_cloud,
}
