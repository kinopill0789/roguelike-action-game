import pygame
from src.settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT, WALL_THICKNESS,
    PLAYER_SIZE, PLAYER_SPEED, COLOR_PLAYER
)
from src.combat.weapon import Weapon, SlashEffect, Projectile
from src.combat.effects import trigger_effect
from src.systems.asset_manager import AssetManager

_ASSETS = AssetManager()


class Player:
  def __init__(self, x: float, y: float, initial_weapon: Weapon, sub_weapon: Weapon | None = None):
    self.rect = pygame.Rect(0, 0, PLAYER_SIZE, PLAYER_SIZE)
    self.rect.center = (int(x), int(y))
    self.pos = pygame.Vector2(self.rect.center)
    self.facing = pygame.Vector2(0, 1)
    self.facing_dir = "down"   # "down" | "up" | "left" | "right"
    self.attack_lock_timer = 0.0
    # 近接3連コンボ用
    self.combo_step = 0        # 0=1撃目(右), 1=2撃目(左), 2=3撃目(フィニッシュ)
    self.combo_reset_timer = 0.0

    # ステータス
    self.hp = 100
    self.max_hp = 100
    self.base_atk = 5
    self.level = 1
    self.exp = 0

    # 武器スロット2枠
    self.weapon_slots: list[Weapon | None] = [initial_weapon, sub_weapon]
    self.active_slot = 0

    # 攻撃クールタイム・バフ
    self.attack_timer = 0.0
    self.next_attack_multiplier = 1.0

    # 回避ステート
    self.dodge_cooldown = 0.0
    self.dodge_startup_timer = 0.0
    self.dodge_active_timer = 0.0
    self.dodge_dir = pygame.Vector2(0, 1)

    # 即時防御ステート
    self.is_guarding = False
    # 奈落判定
    self.entry_pos = self.pos.copy()
    self.pit_fall_timer = 0.0

  @property
  def current_weapon(self) -> Weapon | None:
    return self.weapon_slots[self.active_slot]

  def _update_facing_dir(self, vec: pygame.Vector2):
    """向きベクトルから up/down/left/right を判定"""
    if vec.length_squared() == 0:
      return
    if abs(vec.x) >= abs(vec.y):
      self.facing_dir = "right" if vec.x > 0 else "left"
    else:
      self.facing_dir = "down" if vec.y > 0 else "up"

  def switch_weapon(self):
    """Qキーでスロット1 <-> 2を切り替え"""
    other = 1 - self.active_slot
    if self.weapon_slots[other] is not None:
      self.active_slot = other

  def start_dodge(self):
    """武器性能に応じた回避を開始"""
    if self.dodge_cooldown > 0 or self.dodge_startup_timer > 0 or self.dodge_active_timer > 0:
      return
    w = self.current_weapon
    self.dodge_dir = self.facing.normalize(
    ) if self.facing.length_squared() > 0 else pygame.Vector2(0, 1)
    self._update_facing_dir(self.dodge_dir)
    self.dodge_startup_timer = w.dodge_startup if w else 0.05
    self.dodge_active_timer = w.dodge_duration if w else 0.25
    self.dodge_cooldown = 0.6

    if w and w.effect_id != "none":
      trigger_effect(w.effect_id, self)

  def try_attack(self, slashes: list[SlashEffect], projectiles: list[Projectile]):
    """現在の武器で攻撃（近接は3連コンボ / 遠距離は弾）"""
    if self.attack_timer > 0 or self.dodge_startup_timer > 0:
      return
    w = self.current_weapon
    if not w:
      return

    dmg = int((w.damage + self.base_atk) * self.next_attack_multiplier)
    self.next_attack_multiplier = 1.0

    if w.is_ranged:
      self.attack_timer = w.cooldown
      self.attack_lock_timer = 0.14
      self.combo_step = 0
      self.combo_reset_timer = 0.0
      projectiles.append(Projectile(self.pos, self.facing, dmg, w.range))
      return

    step = self.combo_step
    is_finisher = (step == 2)

    if is_finisher:
      dmg = int(dmg * 1.6)
      self.attack_timer = w.cooldown * 1.15
      self.attack_lock_timer = 0.20
      self.combo_step = 0
      self.combo_reset_timer = 0.0
    else:
      self.attack_timer = w.cooldown * 0.85
      self.attack_lock_timer = 0.12
      self.combo_step = step + 1
      self.combo_reset_timer = 0.55

    f = self.facing.normalize() if self.facing.length_squared() > 0 else pygame.Vector2(0, 1)
    perp = pygame.Vector2(-f.y, f.x)
    side_offset = 0.0
    if step == 0:
      side_offset = 10.0
    elif step == 1:
      side_offset = -10.0

    base_thickness = 52 if w.id == "big_sword" else 36
    thickness = int(base_thickness * (1.25 if is_finisher else 1.0))
    reach = int(w.range * (1.2 if is_finisher else 1.0))

    center = self.pos + f * \
        (reach * 0.55 + PLAYER_SIZE * 0.2) + perp * side_offset
    size_x = reach if abs(f.x) >= abs(f.y) else thickness
    size_y = thickness if abs(f.x) >= abs(f.y) else reach
    rect = pygame.Rect(0, 0, int(size_x), int(size_y))
    rect.center = (int(center.x), int(center.y))

    slash = SlashEffect(rect, dmg)
    setattr(slash, "is_finisher", is_finisher)
    slashes.append(slash)

  def update(self, dt: float):
    if self.attack_timer > 0:
      self.attack_timer -= dt
    if self.dodge_cooldown > 0:
      self.dodge_cooldown -= dt
    if self.attack_lock_timer > 0:
      self.attack_lock_timer -= dt
    if self.combo_reset_timer > 0:
      self.combo_reset_timer -= dt
      if self.combo_reset_timer <= 0:
        self.combo_step = 0

    keys = pygame.key.get_pressed()
    self.is_guarding = keys[pygame.K_l] or keys[pygame.K_v]

    if self.dodge_startup_timer > 0:
      self.dodge_startup_timer -= dt
      return

    if self.dodge_active_timer > 0:
      self.dodge_active_timer -= dt
      dodge_speed = PLAYER_SPEED * 2.4
      self.pos += self.dodge_dir * dodge_speed * dt
      self.rect.center = (int(self.pos.x), int(self.pos.y))
      return

    if self.attack_lock_timer > 0:
      return

    move = pygame.Vector2(0, 0)
    if keys[pygame.K_w] or keys[pygame.K_UP]:
      move.y -= 1
    if keys[pygame.K_s] or keys[pygame.K_DOWN]:
      move.y += 1
    if keys[pygame.K_a] or keys[pygame.K_LEFT]:
      move.x -= 1
    if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
      move.x += 1

    if move.length_squared() > 0:
      move = move.normalize()
      self.facing = move
      self._update_facing_dir(move)
      speed = PLAYER_SPEED * (0.5 if self.is_guarding else 1.0)
      self.pos += move * speed * dt
      self.rect.center = (int(self.pos.x), int(self.pos.y))

  def clamp_to_room(self):
    min_x = WALL_THICKNESS + PLAYER_SIZE // 2
    max_x = SCREEN_WIDTH - WALL_THICKNESS - PLAYER_SIZE // 2
    min_y = WALL_THICKNESS + PLAYER_SIZE // 2
    max_y = SCREEN_HEIGHT - WALL_THICKNESS - PLAYER_SIZE // 2
    self.pos.x = max(min_x, min(max_x, self.pos.x))
    self.pos.y = max(min_y, min(max_y, self.pos.y))
    self.rect.center = (int(self.pos.x), int(self.pos.y))

  def _get_directional_image(self, width: int, height: int) -> pygame.Surface | None:
    """向き・状態に応じた画像を取得（左向きが無ければ右向きを自動反転）"""
    if self.dodge_active_timer > 0:
      dodge_img = _ASSETS.get_image("player/player_dodge.png", width, height)
      if dodge_img is not None:
        return dodge_img

    img = _ASSETS.get_image(
        f"player/player_{self.facing_dir}.png", width, height)
    if img is not None:
      return img

    # 左向き画像がなければ右向き画像を左右反転して代用
    if self.facing_dir == "left":
      right_img = _ASSETS.get_image("player/player_right.png", width, height)
      if right_img is not None:
        return pygame.transform.flip(right_img, True, False)

    # 向き別画像がまだなければ共通の player.png を返す
    return _ASSETS.get_image("player/player.png", width, height)

  def draw(self, surface: pygame.Surface, offset_x: float = 0, offset_y: float = 0):
    draw_rect = self.rect.move(int(offset_x), int(offset_y))

    if self.dodge_active_timer > 0:
      color = (255, 220, 80)
    elif self.is_guarding:
      color = (80, 210, 255)
    else:
      color = COLOR_PLAYER

    img = self._get_directional_image(draw_rect.w, draw_rect.h)
    if img is not None:
      if self.dodge_active_timer > 0:
        img = img.copy()
        img.set_alpha(180)
      surface.blit(img, draw_rect.topleft)
      if self.dodge_active_timer > 0:
        pygame.draw.rect(surface, (255, 220, 80), draw_rect,
                         width=3, border_radius=6)
      elif self.is_guarding:
        pygame.draw.rect(surface, (80, 210, 255), draw_rect,
                         width=3, border_radius=6)
    else:
      pygame.draw.rect(surface, color, draw_rect, border_radius=6)

    if self.next_attack_multiplier > 1.0:
      pygame.draw.rect(surface, (255, 80, 80), draw_rect,
                       width=3, border_radius=6)

    indicator = pygame.Vector2(draw_rect.center) + self.facing * 14
    pygame.draw.circle(surface, (255, 255, 255),
                       (int(indicator.x), int(indicator.y)), 5)
