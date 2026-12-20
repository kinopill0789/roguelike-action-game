import random
import pygame
from src.settings import SCREEN_HEIGHT, SCREEN_WIDTH
from src.systems.encyclopedia import Encyclopedia
from src.systems.room_combat import resolve_obstacles
from src.ui.effects import DamageText, Particle


def _to_float(value, default: float) -> float:
  if value is None or value == "":
    return default
  try:
    num = float(value)
    return num if num == num else default
  except (TypeError, ValueError):
    return default


def _to_int(value, default: int) -> int:
  if value is None or value == "":
    return default
  try:
    return int(float(value))
  except (TypeError, ValueError):
    return default


def _enemy_in_shape(
    enemy_pos: pygame.Vector2,
    origin: pygame.Vector2,
    facing: pygame.Vector2,
    shape: str,
    radius: float,
    width: float,
    enemy_radius: float = 18.0,
) -> bool:
  shape = (shape or "circle").strip().lower()
  to_e = enemy_pos - origin
  dist = to_e.length()

  if shape == "circle" or facing.length_squared() == 0:
    return dist <= radius + enemy_radius

  dir_v = facing.normalize()

  if shape == "cone":
    # 三角・扇形：前方中心に角度制限（cos_limit を下げると広くなる）
    if dist > radius + enemy_radius:
      return False
    if dist == 0:
      return True
    cos_limit = 0.707
    return (dir_v.dot(to_e / dist)) >= cos_limit

  if shape == "rect":
    # ほっそい長方形：origin から radius 先までの線分＋半幅 (width/2)
    half_w = max(6.0, width * 0.5) + enemy_radius
    proj = to_e.dot(dir_v)
    if proj < -enemy_radius or proj > radius + enemy_radius:
      return False
    perp = abs(dir_v.x * to_e.y - dir_v.y * to_e.x)
    return perp <= half_w

  if shape == "ring":
    # ドーナツ型：内周は抜けて外周だけ当たる
    inner = max(0.0, radius - max(40.0, width))
    return inner <= dist <= radius + enemy_radius

  return dist <= radius + enemy_radius


def _damage_enemies_in_area(
    enemies: list,
    origin: pygame.Vector2,
    facing: pygame.Vector2,
    shape: str,
    radius: float,
    width: float,
    dmg: int,
    damage_texts: list[DamageText],
    show_damage_numbers: bool,
    color: tuple[int, int, int],
):
  for e in enemies:
    if not e.is_alive:
      continue
    enemy_radius = max(12.0, min(e.rect.width, e.rect.height) * 0.5)
    if _enemy_in_shape(e.pos, origin, facing, shape, radius, width, enemy_radius):
      e.take_damage(dmg)
      if show_damage_numbers:
        damage_texts.append(
            DamageText(e.pos.x, e.rect.top - 6, f"{dmg}!", color)
        )


def activate_active_skill(
    skill: dict,
    player,
    enemies: list,
    projectiles: list,
    damage_texts: list[DamageText],
    show_damage_numbers: bool,
) -> str:
  dmg = _to_int(skill.get("power"), 20)
  eff = skill.get("effect_id", "")

  if eff == "shoot_fireball":
    from src.combat.weapon import Projectile

    projectiles.append(Projectile(player.pos, player.facing, dmg, 420))
    return f"{skill.get('name', 'スキル')} 発動！"

  default_radius = 280.0 if eff == "aoe_meteor" else 170.0
  radius = _to_float(skill.get("radius"), default_radius)
  if radius <= 0:
    radius = default_radius

  width = max(0.0, _to_float(skill.get("width"), 32.0))
  hits = max(1, _to_int(skill.get("hit_count"), 1))
  each_dmg = max(1, dmg // hits) if hits > 1 else dmg

  default_shape = "circle" if eff == "aoe_meteor" else "cone"
  shape = skill.get("shape") or default_shape
  color = (200, 90, 255) if eff == "aoe_meteor" else (90, 200, 255)

  for _ in range(hits):
    _damage_enemies_in_area(
        enemies=enemies,
        origin=player.pos,
        facing=player.facing,
        shape=shape,
        radius=radius,
        width=width,
        dmg=each_dmg,
        damage_texts=damage_texts,
        show_damage_numbers=show_damage_numbers,
        color=color,
    )
  return f"{skill.get('name', 'スキル')} 発動！"


def update_slashes(
    slashes: list,
    enemies: list,
    player_pos: pygame.Vector2,
    dt_sim: float,
    sound,
    damage_texts: list[DamageText],
    show_damage_numbers: bool,
    enable_hitstop: bool,
    hitstop_duration: float,
) -> tuple[list, float]:
  hitstop_add = 0.0
  new_slashes = []
  for s in slashes:
    hit_enemies = getattr(s, "hit_enemies", None)
    if hit_enemies is None:
      hit_enemies = set()
      setattr(s, "hit_enemies", hit_enemies)
    for e in enemies:
      if e.is_alive and id(e) not in hit_enemies and s.rect.colliderect(e.rect):
        hit_enemies.add(id(e))
        e.take_damage(s.damage)
        sound.play_se("hit")
        is_fin = getattr(s, "is_finisher", False)
        if show_damage_numbers:
          t_col = (255, 195, 45) if is_fin else (255, 235, 120)
          t_str = f"{s.damage}!" if is_fin else f"{s.damage}"
          damage_texts.append(
              DamageText(e.pos.x, e.rect.top - 6, t_str, t_col)
          )
        if enable_hitstop:
          hitstop_add = hitstop_duration
        if hasattr(e, "apply_knockback"):
          e.apply_knockback(e.pos - player_pos, force=280.0)
    if s.update(dt_sim):
      new_slashes.append(s)
  return new_slashes, hitstop_add


def update_projectiles(
    projectiles: list,
    room,
    player_pos: pygame.Vector2,
    dt_sim: float,
    sound,
    damage_texts: list[DamageText],
    show_damage_numbers: bool,
    enable_hitstop: bool,
    hitstop_duration: float,
) -> tuple[list, float]:
  hitstop_add = 0.0
  new_proj = []
  for p in projectiles:
    hit = False
    for ob in room.obstacles:
      if p.rect.colliderect(ob["rect"]):
        hit = True
        break
    if not hit:
      for e in room.enemies:
        if e.is_alive and p.rect.colliderect(e.rect):
          e.take_damage(p.damage)
          sound.play_se("hit")
          if show_damage_numbers:
            damage_texts.append(
                DamageText(e.pos.x, e.rect.top - 6,
                           f"{p.damage}", (255, 160, 70))
            )
          if enable_hitstop:
            hitstop_add = hitstop_duration
          if hasattr(e, "apply_knockback"):
            e.apply_knockback(e.pos - player_pos, force=220.0)
          hit = True
          break
    if not hit and p.update(dt_sim):
      new_proj.append(p)
  return new_proj, hitstop_add


def update_enemies_and_drops(
    room,
    player,
    solid_obs: list[dict],
    dt: float,
    dt_sim: float,
    sound,
    encyclopedia: Encyclopedia,
    particles: list[Particle],
    exp_to_next: int,
    player_hit_inv: float,
    levelup_popup,
) -> tuple[int, float, float, float, str, float]:
  toast_msg = ""
  toast_timer = 0.0
  boss_defeat_add = 0.0
  hitstop_add = 0.0
  pits = getattr(room, "pits", [])

  alive_enemies = []
  for e in room.enemies:
    if e.is_alive:
      e.update(dt_sim, player.pos, pits)
      resolve_obstacles(e, solid_obs)

      e_on_pit = any(e.rect.colliderect(pit["rect"]) for pit in pits)
      if e_on_pit:
        if getattr(e, "knockback_vel", pygame.Vector2(0, 0)).length_squared() > 20.0:
          e.hp = 0
          toast_msg = f"{e.name} を奈落に突き落とした！"
          toast_timer = 1.8
        else:
          e.pit_fall_timer = getattr(e, "pit_fall_timer", 0.0) + dt
          if e.pit_fall_timer >= 0.45:
            e.hp = 0
            toast_msg = f"{e.name} は奈落に落ちた！"
            toast_timer = 1.8
      else:
        e.pit_fall_timer = 0.0

      if e.is_alive:
        atk_rect = getattr(e, "attack_rect", None)
        if (
            atk_rect is not None
            and not getattr(e, "attack_has_hit", False)
            and atk_rect.colliderect(player.rect)
            and player.dodge_active_timer <= 0
        ):
          e.attack_has_hit = True
          if player_hit_inv <= 0:
            dmg = e.atk // 2 if player.is_guarding else e.atk
            player.hp = max(0, player.hp - max(1, dmg))
            sound.play_se("damage")
            player_hit_inv = 0.6

        if e.rect.colliderect(player.rect) and player.dodge_active_timer <= 0:
          diff = player.pos - e.pos
          if diff.length_squared() == 0:
            diff = pygame.Vector2(1, 0)
          push = diff.normalize() * 3.0
          player.pos += push
          e.pos -= push * 0.5
          player.rect.center = (int(player.pos.x), int(player.pos.y))
          e.rect.center = (int(e.pos.x), int(e.pos.y))

        alive_enemies.append(e)
        continue

    if not e.is_alive:
      edata = getattr(e, "data", {})
      encyclopedia.unlock("monsters", edata.get("id", getattr(e, "name", "")))
      player.exp += e.exp
      if getattr(e, "rank", "") == "boss":
        boss_defeat_add = 0.65
        hitstop_add = 0.12
        for _ in range(32):
          col = random.choice(
              [(255, 230, 100), (255, 160, 80), (255, 255, 255)]
          )
          particles.append(Particle(e.pos.x, e.pos.y, col))
      if player.exp >= exp_to_next:
        player.exp -= exp_to_next
        player.level += 1
        exp_to_next = int(exp_to_next * 1.3)
        levelup_popup.open()

  for i in range(len(alive_enemies)):
    for j in range(i + 1, len(alive_enemies)):
      e1, e2 = alive_enemies[i], alive_enemies[j]
      if e1.rect.colliderect(e2.rect):
        diff = e1.pos - e2.pos
        if diff.length_squared() == 0:
          diff = pygame.Vector2(1, 0)
        push = diff.normalize() * 2.0
        e1.pos += push
        e2.pos -= push
        e1.rect.center = (int(e1.pos.x), int(e1.pos.y))
        e2.rect.center = (int(e2.pos.x), int(e2.pos.y))

  room.enemies = alive_enemies
  return (
      exp_to_next,
      player_hit_inv,
      boss_defeat_add,
      hitstop_add,
      toast_msg,
      toast_timer,
  )


def handle_player_pit_collision(
    room,
    player,
    moving: bool,
    dt: float,
    player_hit_inv: float,
    slashes: list,
    projectiles: list,
):
  hit_pit = None
  for pit in getattr(room, "pits", []):
    if player.rect.colliderect(pit["rect"]):
      hit_pit = pit
      orect = pit["rect"]
      overlap_left = player.rect.right - orect.left
      overlap_right = orect.right - player.rect.left
      overlap_top = player.rect.bottom - orect.top
      overlap_bottom = orect.bottom - player.rect.top
      min_overlap = min(overlap_left, overlap_right,
                        overlap_top, overlap_bottom)
      if min_overlap == overlap_left:
        player.rect.right = orect.left
      elif min_overlap == overlap_right:
        player.rect.left = orect.right
      elif min_overlap == overlap_top:
        player.rect.bottom = orect.top
      else:
        player.rect.top = orect.bottom
      player.pos.update(player.rect.centerx, player.rect.centery)
      break

  if hit_pit is not None and moving:
    player.pit_fall_timer = getattr(player, "pit_fall_timer", 0.0) + dt
    if player.pit_fall_timer >= 0.35:
      player.pit_fall_timer = 0.0
      if hit_pit.get("is_secret") and not hit_pit.get("used"):
        from src.world.room import SecretRoom

        hit_pit["used"] = True
        secret_room = SecretRoom(room, hit_pit["secret_kind"])
        player.pos.update(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 120)
        player.rect.center = (int(player.pos.x), int(player.pos.y))
        slashes.clear()
        projectiles.clear()
        return secret_room, player_hit_inv, "隠し部屋を発見した！（中央で E キー）", 3.0
      dmg = max(1, int(player.max_hp * 0.10))
      player.hp = max(0, player.hp - dmg)
      player.pos = player.entry_pos.copy()
      player.rect.center = (int(player.pos.x), int(player.pos.y))
      return room, 0.8, f"奈落に落ちた！ -{dmg} ダメージ", 2.0
  else:
    player.pit_fall_timer = 0.0

  return room, player_hit_inv, "", 0.0
