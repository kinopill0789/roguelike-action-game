import json
import os
import pygame
import math
from src.settings import SCREEN_WIDTH, SCREEN_HEIGHT, WALL_THICKNESS
from src.systems.asset_manager import AssetManager
_ASSETS = AssetManager()

DIFFICULTY_PARAMS = {
    "easy": {"hp": 0.85, "atk": 0.85, "speed": 0.90, "windup": 1.25, "cd": 1.25, "strafe": 0.0},
    "normal": {"hp": 1.00, "atk": 1.00, "speed": 1.12, "windup": 0.88, "cd": 0.88, "strafe": 0.35},
    "hard": {"hp": 1.25, "atk": 1.25, "speed": 1.28, "windup": 0.68, "cd": 0.65, "strafe": 0.60},
}


class EnemyProjectile:
  """敵・ボスが撃つ弾（放射状弾幕などで使用）"""

  def __init__(self, x: float, y: float, vel: pygame.Vector2, damage: int, radius: int = 9, color=(255, 110, 180)):
    self.pos = pygame.Vector2(x, y)
    self.vel = vel
    self.damage = damage
    self.radius = radius
    self.color = color
    self.rect = pygame.Rect(0, 0, radius * 2, radius * 2)
    self.rect.center = (int(x), int(y))

  def update(self, dt: float) -> bool:
    self.pos += self.vel * dt
    self.rect.center = (int(self.pos.x), int(self.pos.y))
    # 壁の外に出たら消える
    if (
        self.pos.x < WALL_THICKNESS
        or self.pos.x > SCREEN_WIDTH - WALL_THICKNESS
        or self.pos.y < WALL_THICKNESS
        or self.pos.y > SCREEN_HEIGHT - WALL_THICKNESS
    ):
      return False
    return True

  def draw(self, surface: pygame.Surface):
    pygame.draw.circle(surface, self.color, (int(
        self.pos.x), int(self.pos.y)), self.radius)
    pygame.draw.circle(surface, (255, 255, 255), (int(
        self.pos.x), int(self.pos.y)), self.radius, 2)


class Shockwave:
  """ボスの周囲へ広がるリング状の衝撃波"""

  def __init__(self, x: float, y: float, damage: int, max_radius: float = 210.0, speed: float = 280.0):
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


class Enemy:
  def __init__(self, x: float, y: float, data: dict, difficulty: str = "normal"):
    self.data = data
    self.id = data.get("id", "slime")
    self.name = data.get("name", "スライム")
    self.rank = data.get("rank", "weak")  # weak / strong / boss
    self.difficulty = difficulty if difficulty in DIFFICULTY_PARAMS else "normal"
    p = DIFFICULTY_PARAMS[self.difficulty]

    self.hp = max(1, int(int(data.get("hp", 30)) * p["hp"]))
    self.max_hp = self.hp
    self.atk = max(1, int(int(data.get("atk", 10)) * p["atk"]))
    self.speed = float(data.get("speed", 90)) * p["speed"]
    self.detect_range = float(data.get("detect_range", 550))
    self.anim_time = 0.0
    self.exp = int(data.get("exp", 15))
    self.windup_mult = p["windup"]
    self.cd_mult = p["cd"]
    self.strafe_power = p["strafe"]
    self.strafe_dir = 1 if (int(x) + int(y)) % 2 == 0 else -1

    # json の action_1 / action_2 から使える特殊技を読み込む
    self.actions = [a for a in (
        data.get("action_1"), data.get("action_2")) if a]
    self.action_cooldown = 2.6 * self.cd_mult
    self.action_index = 0
    self.pending_action: str | None = None

    # 敵が放った弾と衝撃波（enemy.py 内で完結して管理）
    self.projectiles: list[EnemyProjectile] = []
    self.shockwaves: list[Shockwave] = []

    size = 64 if self.rank == "boss" else 38
    self.rect = pygame.Rect(0, 0, size, size)
    self.rect.center = (int(x), int(y))
    self.pos = pygame.Vector2(self.rect.center)

    self.hit_flash_timer = 0.0
    self.attack_cooldown = 0.5 * self.cd_mult
    self.attack_range = 78.0 if self.rank == "boss" else 56.0
    self.knockback_vel = pygame.Vector2(0, 0)
    self.pit_fall_timer = 0.0

    # 攻撃ステート: "chase" | "windup" | "attack" | "special_windup"
    self.state = "chase"
    self.state_timer = 0.0
    self.attack_dir = pygame.Vector2(1, 0)
    self.attack_has_hit = False
    self.attack_rect: pygame.Rect | None = None

    # ▼ 追加：json の "texture" から画像パスを受け取る（例: "enemies/XXXX.png"）
    self.texture = data.get("texture")

  @property
  def is_alive(self) -> bool:
    return self.hp > 0

  def take_damage(self, amount: int):
    self.hp = max(0, self.hp - amount)
    self.hit_flash_timer = 0.12

  def apply_knockback(self, direction: pygame.Vector2, force: float = 280.0):
    if direction.length_squared() > 0:
      self.knockback_vel = direction.normalize() * force
    if self.state == "windup":
      self.state = "chase"
      self.attack_cooldown = max(self.attack_cooldown, 0.35 * self.cd_mult)

  def _hits_pit(self, pos: pygame.Vector2, pits: list[dict]) -> bool:
    test_rect = self.rect.copy()
    test_rect.center = (int(pos.x), int(pos.y))
    return any(test_rect.colliderect(pit["rect"]) for pit in pits)

  def _move_avoiding_pits(self, step: pygame.Vector2, pits: list[dict]):
    """奈落を避けて移動（Xだけ／Yだけも試して自然に回り込む）"""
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
    """json で指定された特殊技を発動する"""
    if action_name == "shockwave":
      self.shockwaves.append(
          Shockwave(self.pos.x, self.pos.y, damage=max(1, int(self.atk * 0.9))))
    elif action_name == "radial_shot":
      count = 8
      shot_speed = 210.0 if self.difficulty != "hard" else 255.0
      dmg = max(1, int(self.atk * 0.7))
      for i in range(count):
        angle = (math.pi * 2 / count) * i
        vel = pygame.Vector2(math.cos(angle), math.sin(angle)) * shot_speed
        self.projectiles.append(EnemyProjectile(
            self.pos.x, self.pos.y, vel, damage=dmg))

  def check_special_hit(self, player_rect: pygame.Rect) -> int:
    """敵の弾や衝撃波がプレイヤーに当たったか判定し、合計ダメージを返す"""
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
    return total_dmg

  def update(self, dt: float, player_pos: pygame.Vector2, pits: list[dict] | None = None):
    pit_list = pits or []
    self.anim_time += dt
    if self.hit_flash_timer > 0:
      self.hit_flash_timer -= dt
    if self.attack_cooldown > 0:
      self.attack_cooldown -= dt
    if self.action_cooldown > 0:
      self.action_cooldown -= dt

    # すでに撃った弾・衝撃波の更新
    self.projectiles = [p for p in self.projectiles if p.update(dt)]
    self.shockwaves = [sw for sw in self.shockwaves if sw.update(dt)]

    diff = player_pos - self.pos
    dist = diff.length()

    if self.state == "chase":
      self.attack_rect = None
      # 特殊技が設定されていてクールダウンが終わったら発動の予備動作へ
      if self.actions and self.action_cooldown <= 0 and dist <= self.detect_range:
        self.pending_action = self.actions[self.action_index % len(
            self.actions)]
        self.action_index += 1
        self.state = "special_windup"
        self.state_timer = 0.65 * self.windup_mult
      elif self.attack_range < dist <= self.detect_range:
        direction = diff.normalize()
        if self.strafe_power > 0 and dist < 240:
          perp = pygame.Vector2(-direction.y, direction.x) * self.strafe_dir
          wave = math.sin(self.anim_time * 2.5) * self.strafe_power
          direction = (direction + perp * wave).normalize()
        self._move_avoiding_pits(direction * self.speed * dt, pit_list)
      elif dist <= self.attack_range and self.attack_cooldown <= 0:
        self.state = "windup"
        base_windup = 0.42 if self.rank == "boss" else 0.32
        self.state_timer = base_windup * self.windup_mult
        self.attack_dir = diff.normalize() if dist > 0 else pygame.Vector2(1, 0)
        self.attack_has_hit = False

    elif self.state == "special_windup":
      self.state_timer -= dt
      if self.state_timer <= 0:
        if self.pending_action:
          self._execute_special_action(self.pending_action)
        self.pending_action = None
        self.state = "chase"
        self.action_cooldown = 3.2 * self.cd_mult

    elif self.state == "windup":
      self.state_timer -= dt
      if self.state_timer <= 0:
        self.state = "attack"
        self.state_timer = 0.18

    elif self.state == "attack":
      self.state_timer -= dt
      lunge_speed = (280.0 if self.rank == "boss" else 235.0) * \
          (1.1 if self.difficulty == "hard" else 1.0)
      self._move_avoiding_pits(self.attack_dir * lunge_speed * dt, pit_list)

      atk_size = 56 if self.rank == "boss" else 34
      atk_center = self.pos + self.attack_dir * (self.rect.width * 0.55)
      self.attack_rect = pygame.Rect(0, 0, atk_size, atk_size)
      self.attack_rect.center = (int(atk_center.x), int(atk_center.y))

      if self.state_timer <= 0:
        self.state = "chase"
        self.attack_rect = None
        base_cd = 1.15 if self.rank == "boss" else 0.95
        self.attack_cooldown = base_cd * self.cd_mult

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
    # 衝撃波は敵本体の下に描画
    for sw in self.shockwaves:
      sw.draw(surface)

    if self.hit_flash_timer > 0:
      color = (255, 255, 255)
    elif self.state == "special_windup":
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

    shake_x = int(math.sin(self.anim_time * 60.0) *
                  3) if self.state in ("windup", "special_windup") else 0
    bob = int(math.sin(self.anim_time * 5.0) *
              3) if self.state == "chase" else 0
    draw_rect = self.rect.move(shake_x, bob)

    # ▼ 差し替え：画像があれば画像を描画、なければ今まで通りの仮の四角を描画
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

    # 弾は敵本体の手前に描画
    for p in self.projectiles:
      p.draw(surface)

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
    return [
        {"id": "slime", "name": "スライム", "rank": "weak", "floor": 1,
            "hp": 30, "atk": 10, "speed": 90, "detect_range": 280, "exp": 15},
        {"id": "goblin", "name": "ゴブリン戦士", "rank": "strong", "floor": 1,
            "hp": 55, "atk": 15, "speed": 110, "detect_range": 300, "exp": 30},
        {"id": "boss_1f", "name": "キングスライム", "rank": "boss", "floor": 1,
            "hp": 220, "atk": 20, "speed": 80, "detect_range": 600, "exp": 100,
            "action_1": "shockwave", "action_2": "radial_shot"},
    ]
  with open(json_path, "r", encoding="utf-8") as f:
    return json.load(f)
