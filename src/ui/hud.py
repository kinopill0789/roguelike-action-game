import pygame
from src.settings import SCREEN_WIDTH, SCREEN_HEIGHT


def draw_hud(
    screen: pygame.Surface,
    player,
    inv_ui,
    assets,
    font: pygame.font.Font,
    small_font: pygame.font.Font,
    q_font: pygame.font.Font,
    display_hp: float,
    exp_to_next: int,
    hp_flash_timer: float,
    active_skills: list[dict],
    active_skill_idx: int,
    skill_cooldowns: dict[str, float],
    toast_msg: str,
    toast_timer: float,
):
  pygame.draw.circle(screen, (220, 235, 245), (42, 42), 30)
  pygame.draw.circle(screen, (40, 50, 60), (42, 42), 30, 3)
  lv_txt = font.render(f"{player.level}", True, (20, 20, 20))
  screen.blit(lv_txt, lv_txt.get_rect(center=(42, 42)))

  hp_ratio = max(0.0, player.hp / player.max_hp) if player.max_hp > 0 else 0.0
  delay_ratio = max(
      0.0, display_hp / player.max_hp) if player.max_hp > 0 else 0.0
  hp_bg = pygame.Rect(82, 22, 220, 24)
  pygame.draw.rect(screen, (70, 70, 70), hp_bg, border_radius=6)

  if delay_ratio > hp_ratio:
    pygame.draw.rect(screen, (255, 165, 120), (hp_bg.x, hp_bg.y, int(
        hp_bg.w * delay_ratio), hp_bg.h), border_radius=6)

  bar_col = (255, 255, 255) if hp_flash_timer > 0 else (240, 85, 85)
  pygame.draw.rect(screen, bar_col, (hp_bg.x, hp_bg.y, int(
      hp_bg.w * hp_ratio), hp_bg.h), border_radius=6)

  pygame.draw.rect(screen, (30, 30, 30), hp_bg, 2, border_radius=6)
  txt_col = (40, 40, 40) if hp_flash_timer > 0 else (255, 255, 255)
  hp_txt = font.render(
      f"{player.hp}/{player.max_hp}", True, txt_col)
  screen.blit(hp_txt, hp_txt.get_rect(center=hp_bg.center))

  exp_ratio = max(0.0, player.exp /
                  exp_to_next) if exp_to_next > 0 else 0.0
  exp_bg = pygame.Rect(82, 50, 170, 10)
  pygame.draw.rect(screen, (70, 70, 70), exp_bg, border_radius=4)
  pygame.draw.rect(screen, (250, 215, 50), (exp_bg.x, exp_bg.y, int(
      exp_bg.w * exp_ratio), exp_bg.h), border_radius=4)

  sub_slot = 1 - player.active_slot
  sub_w_cur = player.weapon_slots[sub_slot]
  main_w_cur = player.current_weapon

  sub_center = (SCREEN_WIDTH - 42, 34)
  pygame.draw.circle(screen, (210, 220, 230), sub_center, 26)
  pygame.draw.circle(screen, (100, 120, 150), sub_center, 26, 2)
  if sub_w_cur:
    sw_tex = getattr(sub_w_cur, "texture_path",
                     "") or f"weapons/{sub_w_cur.id}.png"
    sw_img = assets.get_image(sw_tex, 32, 32)
    if sw_img is not None:
      screen.blit(sw_img, sw_img.get_rect(center=sub_center))
    else:
      sn = small_font.render(sub_w_cur.name[:2], True, (60, 70, 90))
      screen.blit(sn, sn.get_rect(center=sub_center))

  main_center = (SCREEN_WIDTH - 92, 48)
  pygame.draw.circle(screen, (240, 248, 255), main_center, 32)
  pygame.draw.circle(screen, (70, 150, 230), main_center, 32, 3)
  if main_w_cur:
    mw_tex = getattr(main_w_cur, "texture_path",
                     "") or f"weapons/{main_w_cur.id}.png"
    mw_img = assets.get_image(mw_tex, 42, 42)
    if mw_img is not None:
      screen.blit(mw_img, mw_img.get_rect(center=main_center))
    else:
      wn = font.render(main_w_cur.name[:2], True, (20, 40, 90))
      screen.blit(wn, wn.get_rect(center=main_center))

  q_rect = pygame.Rect(SCREEN_WIDTH - 48, 55, 28, 24)
  pygame.draw.rect(screen, (25, 45, 70), q_rect, border_radius=4)
  q_txt = q_font.render("Q", True, (255, 255, 255))
  screen.blit(q_txt, q_txt.get_rect(center=q_rect.center))

  skill_center = (SCREEN_WIDTH - 68, 128)
  skill_r = 30
  pygame.draw.circle(screen, (255, 255, 255), skill_center, skill_r)
  pygame.draw.circle(screen, (130, 50, 120), skill_center, skill_r, 3)

  if active_skills:
    cur_sk = active_skills[active_skill_idx]
    sid = cur_sk["id"]
    cd = skill_cooldowns.get(sid, 0.0)

    tex_path = cur_sk.get("texture") or f"items/skill_{sid}.png"
    sk_img = assets.get_image(tex_path, 40, 40)
    if sk_img is not None:
      screen.blit(sk_img, sk_img.get_rect(center=skill_center))
    else:
      sk_col = (255, 110, 50) if cur_sk.get("effect_id") == "shoot_fireball" else (
          (190, 80, 255) if cur_sk.get(
              "effect_id") == "aoe_meteor" else (90, 200, 255)
      )
      st_txt = font.render(cur_sk.get("name", "")[:2], True, sk_col)
      screen.blit(st_txt, st_txt.get_rect(center=skill_center))

    if cd > 0:
      cd_surf = pygame.Surface((skill_r * 2, skill_r * 2), pygame.SRCALPHA)
      pygame.draw.circle(cd_surf, (0, 0, 0, 150), (skill_r, skill_r), skill_r)
      screen.blit(
          cd_surf, (skill_center[0] - skill_r, skill_center[1] - skill_r))
      cd_txt = small_font.render(f"{cd:.1f}", True, (255, 255, 255))
      screen.blit(cd_txt, cd_txt.get_rect(center=skill_center))
  else:
    empty_txt = font.render("-", True, (180, 180, 180))
    screen.blit(empty_txt, empty_txt.get_rect(center=skill_center))

  m_rect = pygame.Rect(skill_center[0] + 18, skill_center[1] + 8, 28, 24)
  pygame.draw.rect(screen, (25, 45, 70), m_rect, border_radius=4)
  m_txt = q_font.render("M", True, (255, 255, 255))
  screen.blit(m_txt, m_txt.get_rect(center=m_rect.center))

  if toast_timer > 0 and toast_msg:
    msg_surf = font.render(toast_msg, True, (255, 255, 255))
    msg_bg = msg_surf.get_rect(
        center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 55)).inflate(28, 14)
    pygame.draw.rect(screen, (25, 35, 45), msg_bg, border_radius=8)
    pygame.draw.rect(screen, (220, 220, 220),
                     msg_bg, 2, border_radius=8)
    screen.blit(msg_surf, msg_surf.get_rect(center=msg_bg.center))

  pot_count = inv_ui.count_potions()
  pot_box = pygame.Rect(hp_bg.right + 18, hp_bg.y - 4, 42, 42)
  pygame.draw.rect(screen, (240, 248, 255), pot_box, border_radius=8)
  pygame.draw.rect(screen, (40, 50, 60), pot_box, 2, border_radius=8)

  pot_img = assets.get_image("items/potion.png", 28, 28)
  if pot_img is not None:
    screen.blit(pot_img, pot_img.get_rect(center=pot_box.center))
  else:
    pot_col = (235, 70, 90) if pot_count > 0 else (150, 150, 150)
    pygame.draw.circle(
        screen, pot_col, (pot_box.centerx, pot_box.centery + 4), 10)
    pygame.draw.rect(screen, (220, 230, 240),
                     (pot_box.centerx - 4, pot_box.centery - 9, 8, 6))
    pygame.draw.rect(screen, (140, 95, 50),
                     (pot_box.centerx - 5, pot_box.centery - 12, 10, 4))

  c_rect = pygame.Rect(pot_box.right - 14, pot_box.bottom - 14, 18, 18)
  pygame.draw.rect(screen, (25, 45, 70), c_rect, border_radius=4)
  c_txt = small_font.render("C", True, (255, 255, 255))
  screen.blit(c_txt, c_txt.get_rect(center=c_rect.center))

  cnt_bg = pygame.Rect(pot_box.right - 14, pot_box.top - 6, 18, 18)
  pygame.draw.rect(screen, (255, 255, 255), cnt_bg, border_radius=9)
  pygame.draw.rect(screen, (40, 50, 60), cnt_bg, 1, border_radius=9)
  cnt_txt = small_font.render(str(pot_count), True, (20, 20, 20))
  screen.blit(cnt_txt, cnt_txt.get_rect(center=cnt_bg.center))
