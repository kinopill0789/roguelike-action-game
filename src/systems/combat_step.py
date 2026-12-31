import math
import random
import pygame
import random
from src.settings import SCREEN_HEIGHT, SCREEN_WIDTH
from src.systems.encyclopedia import Encyclopedia
from src.systems.room_combat import resolve_obstacles
from src.ui.effects import DamageText, Particle
from src.combat.status_effects import EFFECT_TO_STATUS, STATUS_COLORS
from src.ui.effects import DamageText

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

_PENDING_MULTI_SLASH_JOBS: list[dict] = []
_PENDING_RAY_JOBS: list[dict] = []
_PICKABLE_APPLES: list[dict] = []


def _to_int(val, default: int = 0) -> int:
  if val is None or val == "":
    return default
  try:
    return int(float(val))
  except (TypeError, ValueError):
    return default


def _to_float(val, default: float = 0.0) -> float:
  if val is None or val == "":
    return default
  try:
    v = float(val)
    return default if math.isnan(v) or math.isinf(v) else v
  except (TypeError, ValueError):
    return default


def _norm_dir(vec) -> pygame.Vector2:
  v = pygame.Vector2(vec)
  if v.length_squared() <= 1e-6:
    return pygame.Vector2(1.0, 0.0)
  return v.normalize()


def _ray_length_to_wall(origin: pygame.Vector2, direction: pygame.Vector2, wall_thickness: int = 48) -> float:
  from src.settings import SCREEN_HEIGHT, SCREEN_WIDTH

  d = _norm_dir(direction)
  min_x = wall_thickness
  max_x = SCREEN_WIDTH - wall_thickness
  min_y = wall_thickness
  max_y = SCREEN_HEIGHT - wall_thickness

  ts: list[float] = []
  if abs(d.x) > 1e-6:
    tx = (max_x - origin.x) / d.x if d.x > 0 else (min_x - origin.x) / d.x
    if tx > 0:
      ts.append(tx)
  if abs(d.y) > 1e-6:
    ty = (max_y - origin.y) / d.y if d.y > 0 else (min_y - origin.y) / d.y
    if ty > 0:
      ts.append(ty)
  return min(ts) if ts else 600.0


def _segment_circle_hit(p0: pygame.Vector2, p1: pygame.Vector2, center: pygame.Vector2, radius: float) -> bool:
  seg = p1 - p0
  seg_len_sq = seg.length_squared()
  if seg_len_sq <= 1e-6:
    return p0.distance_to(center) <= radius
  t = max(0.0, min(1.0, (center - p0).dot(seg) / seg_len_sq))
  closest = p0 + seg * t
  return closest.distance_to(center) <= radius


def activate_active_skill(
    skill: dict,
    player,
    enemies: list,
    projectiles: list,
    damage_texts: list[DamageText],
    show_damage_numbers: bool,
    skill_levels: dict[str, int] | None = None,
) -> str:
  base_dmg = _to_int(skill.get("power"), 20)
  sid = skill.get("id", "")
  lv = (skill_levels or {}).get(sid, 1)
  dmg = int(round(base_dmg * (1.0 + 0.25 * max(0, lv - 1))))
  eff = skill.get("effect_id", "")

  if eff == "shoot_fireball":
    from src.combat.weapon import Projectile

    projectiles.append(Projectile(player.pos, player.facing, dmg, 420))
    return f"{skill.get('name', 'スキル')} 発動！"

  # 1. 破傷風（3ダメ × 11回、連続切りつけ）
  if sid == "tetanus" or eff == "air_slash":
    aim = _norm_dir(getattr(player, "facing", (1, 0)))
    hits = max(1, _to_int(skill.get("hits"), 11))
    each_dmg = 3 if sid == "tetanus" else max(1, _to_int(skill.get("power"), 3))
    radius = max(80.0, _to_float(skill.get("radius"), 145.0))
    _PENDING_MULTI_SLASH_JOBS.append({
        "origin": pygame.Vector2(player.pos),
        "dir": aim,
        "damage": each_dmg,
        "remaining": hits,
        "interval": max(0.03, _to_float(skill.get("interval"), 0.06)),
        "timer": 0.0,
        "radius": radius,
        "follow_player": True,
        "color": (175, 245, 225),
    })
    return f"{skill.get('name', '破傷風')} 発動！"

  # 2. プリズムレイ（発生2秒 → 壁まで貫通レーザー、50ダメ、同範囲で連続ヒットしない）
  if sid == "prism_ray":
    aim = getattr(player, "aim_dir", None) or getattr(player, "facing", None)
    direction = pygame.Vector2(aim) if aim is not None else pygame.Vector2(1, 0)
    if direction.length_squared() <= 1e-6:
      direction = pygame.Vector2(1, 0)
    else:
      direction = direction.normalize()

    lv = int((skill_levels or {}).get(sid, 1))
    length = 540.0 + max(0, lv - 1) * 40.0
    half_width = 18.0 + max(0, lv - 1) * 3.0
    base_atk = getattr(player, "atk", getattr(player, "base_atk", 10))
    dmg = max(1, int(round(base_atk * (2.2 + max(0, lv - 1) * 0.35))))

    start = pygame.Vector2(player.pos)
    end = start + direction * length
    hit_count = 0

    for e in enemies:
      if not getattr(e, "is_alive", True):
        continue
      epos = pygame.Vector2(e.pos)
      seg = end - start
      seg_len_sq = seg.length_squared()
      if seg_len_sq <= 1e-6:
        dist = start.distance_to(epos)
      else:
        t = max(0.0, min(1.0, (epos - start).dot(seg) / seg_len_sq))
        dist = (start + seg * t).distance_to(epos)
      er = max(e.rect.width, e.rect.height) * 0.45
      if dist <= half_width + er:
        e.take_damage(dmg)
        hit_count += 1
        if show_damage_numbers:
          damage_texts.append(
              DamageText(e.pos.x, e.rect.top - 8, f"{dmg}", (180, 240, 255))
          )

    # 描画キューがあるならそこに積む（なければ既存の draw_skill_effects 側で参照）
    if "_PLAYER_BEAMS" in globals():
      globals()["_PLAYER_BEAMS"].append({
          "start": start,
          "end": end,
          "width": int(half_width * 2),
          "timer": 0.25,
          "duration": 0.25,
      })

  # 3. 原罪の落果（前方にリンゴ落下・30ダメ → 拾って最大HPの15%回復）
  if sid == "down_apple" or eff == "gravitation":
    aim = _norm_dir(getattr(player, "facing", (1, 0)))
    drop_pos = pygame.Vector2(player.pos) + aim * 90.0
    apple_dmg = 30 if sid == "down_apple" else dmg
    hit_radius = 72.0

    for e in enemies:
      if getattr(e, "is_alive", True) and e.pos.distance_to(drop_pos) <= hit_radius:
        e.take_damage(apple_dmg)
        if show_damage_numbers:
          damage_texts.append(
              DamageText(e.pos.x, e.rect.top - 10,
                         f"{apple_dmg}", (255, 110, 110))
          )

    _PICKABLE_APPLES.append({
        "pos": drop_pos,
        "heal_ratio": 0.15,
        "ttl": 18.0,
    })
    return f"{skill.get('name', '原罪の落果')} 発動！"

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


def update_skill_effects(
    dt: float,
    player,
    enemies: list,
    sound,
    damage_texts: list[DamageText],
    show_damage_numbers: bool,
) -> tuple[str, float]:
  toast_msg = ""
  toast_timer = 0.0
  if dt <= 0:
    return toast_msg, toast_timer

  # 破傷風（多段斬撃）
  next_slashes = []
  for job in _PENDING_MULTI_SLASH_JOBS:
    if job.get("follow_player"):
      job["origin"].update(player.pos)
    job["timer"] -= dt
    while job["remaining"] > 0 and job["timer"] <= 0.0:
      job["timer"] += job["interval"]
      job["remaining"] -= 1
      hit_any = False
      for e in enemies:
        if getattr(e, "is_alive", True) and e.pos.distance_to(job["origin"]) <= job["radius"]:
          e.take_damage(job["damage"])
          hit_any = True
          if show_damage_numbers:
            damage_texts.append(
                DamageText(e.pos.x, e.rect.top - 8,
                           f"{job['damage']}", job["color"])
            )
      if hit_any and sound is not None:
        sound.play_se("attack")
    if job["remaining"] > 0:
      next_slashes.append(job)
  _PENDING_MULTI_SLASH_JOBS[:] = next_slashes

  # プリズムレイ（2秒チャージ → 壁まで貫通・1本につき1体1回）
  next_rays = []
  for ray in _PENDING_RAY_JOBS:
    origin = ray["origin"]
    length = _ray_length_to_wall(origin, ray["dir"])
    end_pos = origin + ray["dir"] * length
    ray["end_pos"] = end_pos

    if ray["phase"] == "charge":
      ray["charge_timer"] -= dt
      if ray["charge_timer"] <= 0.0:
        ray["phase"] = "active"
      next_rays.append(ray)
      continue

    hit_ids: set[int] = ray["hit_ids"]
    for e in enemies:
      if not getattr(e, "is_alive", True):
        continue
      eid = id(e)
      if eid in hit_ids:
        continue
      enemy_r = max(18.0, float(
          getattr(e, "rect", pygame.Rect(0, 0, 32, 32)).width) * 0.5)
      if _segment_circle_hit(origin, end_pos, e.pos, ray["half_width"] + enemy_r):
        hit_ids.add(eid)
        e.take_damage(ray["damage"])
        if show_damage_numbers:
          damage_texts.append(
              DamageText(e.pos.x, e.rect.top - 12,
                         f"{ray['damage']}", (130, 235, 255))
          )
    ray["active_timer"] -= dt
    if ray["active_timer"] > 0.0:
      next_rays.append(ray)
  _PENDING_RAY_JOBS[:] = next_rays

  # 原罪の落果（拾って最大HPの15%回復）
  next_apples = []
  for ap in _PICKABLE_APPLES:
    ap["ttl"] -= dt
    if ap["ttl"] <= 0.0:
      continue
    if player.pos.distance_to(ap["pos"]) <= 44.0:
      heal = max(
          1, int(round(getattr(player, "max_hp", 100) * ap["heal_ratio"])))
      player.hp = min(getattr(player, "max_hp", player.hp), player.hp + heal)
      toast_msg = f"リンゴを食べてHP +{heal}！"
      toast_timer = 1.6
      continue
    next_apples.append(ap)
  _PICKABLE_APPLES[:] = next_apples

  return toast_msg, toast_timer


def draw_skill_effects(surface: pygame.Surface):
  # プリズムレイ描画（溜め線 → 本レーザー）
  for ray in _PENDING_RAY_JOBS:
    origin = ray["origin"]
    end_pos = ray.get("end_pos") or (
        origin + ray["dir"] * _ray_length_to_wall(origin, ray["dir"]))
    p0 = (int(origin.x), int(origin.y))
    p1 = (int(end_pos.x), int(end_pos.y))
    if ray["phase"] == "charge":
      pygame.draw.line(surface, (180, 240, 255), p0, p1, 3)
    else:
      pygame.draw.line(surface, (90, 210, 255), p0, p1, 26)
      pygame.draw.line(surface, (235, 255, 255), p0, p1, 10)

  # 落下リンゴ描画
  for ap in _PICKABLE_APPLES:
    c = (int(ap["pos"].x), int(ap["pos"].y))
    pygame.draw.circle(surface, (215, 45, 55), c, 13)
    pygame.draw.circle(surface, (255, 130, 130), (c[0] - 4, c[1] - 4), 4)
    pygame.draw.rect(surface, (80, 185, 70),
                     (c[0] - 1, c[1] - 17, 7, 5), border_radius=2)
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
    player=None,
) -> tuple[list, float]:
  hitstop_add = 0.0
  new_proj = []
  for p in projectiles:
    hit = False
    for ob in getattr(room, "obstacles", []):
      if p.rect.colliderect(ob["rect"]):
        hit = True
        break

    is_enemy_proj = bool(
        getattr(p, "from_enemy", False)
        or getattr(p, "owner", "") == "enemy"
    )

    if not hit and is_enemy_proj:
      if player is not None and p.rect.colliderect(player.rect):
        if getattr(player, "dodge_active_timer", 0.0) <= 0:
          dmg = max(1, int(getattr(p, "damage", 10)))
          if getattr(player, "is_guarding", False):
            dmg = max(1, dmg // 2)
          player.hp = max(0, player.hp - dmg)
          if sound is not None:
            sound.play_se("damage")
          if show_damage_numbers:
            damage_texts.append(
                DamageText(player.pos.x, player.rect.top -
                           6, f"{dmg}", (255, 110, 110))
            )

          action_id = str(getattr(p, "action_id", "") or "").strip().lower()
          if action_id == "poison_shot":
            st_hook = getattr(player, "apply_status", None)
            if callable(st_hook):
              st_hook("poison", duration=4.0, power=0.04, rate=0.02)
          # giar_shot はダメージのみ（状態異常なし）
        hit = True
    elif not hit:
      for e in getattr(room, "enemies", []):
        if e.is_alive and p.rect.colliderect(e.rect):
          e.take_damage(p.damage)
          if sound is not None:
            sound.play_se("hit")
          if show_damage_numbers:
            damage_texts.append(
                DamageText(e.pos.x, e.rect.top - 6,
                           f"{p.damage}", (255, 235, 120))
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

def _apply_player_damage(
    raw_dmg: int,
    player,
    inv_ui,
    sound,
    player_hit_inv: float,
    toast_msg: str,
    toast_timer: float,
) -> tuple[float, str, float]:
  if player_hit_inv > 0 or raw_dmg <= 0:
    return player_hit_inv, toast_msg, toast_timer

  if (
      getattr(player, "is_shield_stance", False)
      and inv_ui is not None
      and hasattr(inv_ui, "consume_one_shield")
      and inv_ui.consume_one_shield()
  ):
    sound.play_se("hit")
    return 0.6, "鏡の盾が攻撃を防ぎ、砕け散った！", 1.8

  dmg = raw_dmg // 2 if player.is_guarding else raw_dmg
  player.hp = max(0, player.hp - max(1, dmg))
  sound.play_se("damage")
  return 0.6, toast_msg, toast_timer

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
    inv_ui=None,
) -> tuple[int, float, float, float, str, float]:
  toast_msg = ""
  toast_timer = 0.0
  boss_defeat_add = 0.0
  hitstop_add = 0.0
  pits = getattr(room, "pits", [])

  alive_enemies = []
  for e in room.enemies:
    if e.is_alive:
      pits = getattr(room, "pits", [])
      room_obstacles = (
          list(getattr(room, "obstacles", []))
          + list(getattr(room, "walls", []))
      )
    alive_enemies = []
  for e in room.enemies:
    if e.is_alive:
      e.update(
          dt_sim,
          player.pos,
          pits=getattr(room, "pits", []),
          obstacles=room_obstacles,
      )
      resolve_obstacles(e, solid_obs)
    # 以下デバッグ用の技　提出時には消すこと
    # ここから
    dbg_msg = getattr(e, "debug_toast", "")
    if dbg_msg:
      setattr(e, "debug_toast", "")
      toast_msg = dbg_msg
      toast_timer = 1.5
      # ここまで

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
      if hasattr(e, "check_special_hit") and player.dodge_active_timer <= 0:
        sp_dmg = e.check_special_hit(player.rect)
        if sp_dmg > 0:
          player_hit_inv, toast_msg, toast_timer = _apply_player_damage(
              sp_dmg, player, inv_ui, sound, player_hit_inv, toast_msg, toast_timer
          )

      atk_rect = getattr(e, "attack_rect", None)
      if (
          atk_rect is not None
          and not getattr(e, "attack_has_hit", False)
          and atk_rect.colliderect(player.rect)
          and player.dodge_active_timer <= 0
      ):
        e.attack_has_hit = True
        player_hit_inv, toast_msg, toast_timer = _apply_player_damage(
            e.atk, player, inv_ui, sound, player_hit_inv, toast_msg, toast_timer
        )
      atk_rect = getattr(e, "attack_rect", None)
      if (
          atk_rect is not None
          and not getattr(e, "attack_has_hit", False)
          and atk_rect.colliderect(player.rect)
          and player.dodge_active_timer <= 0
      ):
        if hasattr(e, "check_special_hit") and player.dodge_active_timer <= 0:
          sp_dmg = e.check_special_hit(player.rect)
        if sp_dmg > 0 and player_hit_inv <= 0:
          dmg = sp_dmg // 2 if player.is_guarding else sp_dmg
          player.hp = max(0, player.hp - max(1, dmg))
          sound.play_se("damage")
          player_hit_inv = 0.6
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

def apply_skill_statuses_on_hit(
    enemy,
    skills_data: list[dict],
    skill_levels: dict[str, int] | None,
    damage_texts: list[DamageText] | None = None,
    show_damage_numbers: bool = False,
):
  if not enemy or not getattr(enemy, "is_alive", False):
    return
  levels = skill_levels or {}

  for sk in skills_data:
    sid = str(sk.get("id", ""))
    lv = int(levels.get(sid, 0))
    if lv <= 0:
      continue

    status_id = str(sk.get("status_id") or "").strip().lower()
    if not status_id:
      status_id = EFFECT_TO_STATUS.get(
          str(sk.get("effect_id") or "").strip().lower(), "")
    if not status_id:
      continue

    chance = _to_float(sk.get("proc_chance"), 0.35)
    chance = max(0.0, min(0.95, chance + 0.05 * (lv - 1)))
    if random.random() > chance:
      continue

    duration = _to_float(sk.get("status_duration"), 4.0) + 0.5 * (lv - 1)
    default_power = 0.10 if status_id == "instant_death" else (
        0.0 if status_id == "shock" else 0.03)
    power = _to_float(sk.get("status_power"), default_power)
    rate = _to_float(sk.get("status_rate"),
                     0.02 if status_id == "poison" else 0.0)

    steps = [power, power * 2.0, power *
             3.5] if status_id == "poison" and power > 0 else None
    applied, reason = enemy.apply_status(
        status_id,
        duration=duration,
        power=power,
        rate=rate,
        steps=steps,
    )

    if damage_texts is not None and show_damage_numbers:
      if applied and reason == "instant_kill":
        damage_texts.append(
            DamageText(enemy.pos.x, enemy.rect.top - 24,
                       "INSTANT KILL!", STATUS_COLORS["instant_death"])
        )
      elif applied:
        damage_texts.append(
            DamageText(enemy.pos.x, enemy.rect.top - 24, status_id.upper(),
                       STATUS_COLORS.get(status_id, (255, 220, 120)))
        )
      elif reason == "boss_immune":
        damage_texts.append(
            DamageText(enemy.pos.x, enemy.rect.top -
                       24, "IMMUNE", (200, 200, 220))
        )
