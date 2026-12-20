import pygame
from src.settings import COLOR_BG, SCREEN_HEIGHT, SCREEN_WIDTH


def draw_room_center_object(
    screen: pygame.Surface,
    room,
    assets,
    small_font: pygame.font.Font,
):
  obj_rect = pygame.Rect(0, 0, 48, 48)
  obj_rect.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)

  if room.room_type == "secret":
    if not getattr(room, "reward_claimed", False):
      pygame.draw.circle(screen, (255, 220, 100), obj_rect.center, 26)
      pygame.draw.circle(screen, (255, 255, 255), obj_rect.center, 26, 3)
      sr_lbl = small_font.render("報酬", True, (60, 40, 10))
      screen.blit(sr_lbl, sr_lbl.get_rect(center=obj_rect.center))
    else:
      pygame.draw.rect(screen, (140, 80, 220), obj_rect, border_radius=8)
      pygame.draw.rect(screen, (255, 255, 255), obj_rect, 3, border_radius=8)
      ex_lbl = small_font.render("戻る", True, (255, 255, 255))
      screen.blit(ex_lbl, ex_lbl.get_rect(center=obj_rect.center))
  elif room.room_type == "treasure":
    locked = len(room.enemies) > 0
    opened = getattr(room, "opened", False)
    chest_tex = "tiles/chest_open.png" if opened else "tiles/chest_closed.png"
    chest_img = assets.get_image(chest_tex, obj_rect.w, obj_rect.h)
    if chest_img is not None:
      screen.blit(chest_img, obj_rect.topleft)
    else:
      if locked:
        col = (120, 100, 80)
      elif opened:
        col = (140, 110, 60)
      else:
        col = (235, 190, 50)
      pygame.draw.rect(screen, col, obj_rect, border_radius=6)
      pygame.draw.rect(screen, (60, 40, 10), obj_rect, 3, border_radius=6)
  elif room.room_type == "heal":
    heal_img = assets.get_image("tiles/heal.png", obj_rect.w, obj_rect.h)
    if heal_img is not None:
      screen.blit(heal_img, obj_rect.topleft)
    else:
      col = (
          (120, 160, 180)
          if getattr(room, "healed", False)
          else (80, 210, 255)
      )
      pygame.draw.circle(screen, col, obj_rect.center, 26)
      pygame.draw.circle(screen, (255, 255, 255), obj_rect.center, 26, 3)
  elif room.room_type == "boss" and getattr(room, "stairs_open", False):
    stairs_img = assets.get_image("tiles/stairs.png", obj_rect.w, obj_rect.h)
    if stairs_img is not None:
      screen.blit(stairs_img, obj_rect.topleft)
    else:
      pygame.draw.rect(screen, (140, 80, 220), obj_rect, border_radius=8)
      pygame.draw.rect(screen, (255, 255, 255), obj_rect, 3, border_radius=8)
      st_lbl = small_font.render("階段", True, (255, 255, 255))
      screen.blit(st_lbl, st_lbl.get_rect(center=obj_rect.center))
  elif room.room_type == "boss" and getattr(room, "boss_drop_active", False):
    crown_img = assets.get_image("items/boss_crown.png", obj_rect.w, obj_rect.h)
    if crown_img is not None:
      screen.blit(crown_img, obj_rect.topleft)
    else:
      pygame.draw.circle(screen, (255, 215, 60), obj_rect.center, 24)
      pygame.draw.circle(screen, (255, 255, 255), obj_rect.center, 24, 3)
      dr_lbl = small_font.render("遺物", True, (60, 40, 10))
      screen.blit(dr_lbl, dr_lbl.get_rect(center=obj_rect.center))


def draw_ending_screen(
    screen: pygame.Surface,
    player_name: str,
    ending_fade: float,
    btn_ending_next: pygame.Rect,
    font: pygame.font.Font,
    font_big: pygame.font.Font,
):
  screen.fill((20, 24, 38))
  fade_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
  fade_surf.fill((255, 245, 210, int(ending_fade * 0.2)))
  screen.blit(fade_surf, (0, 0))

  if ending_fade >= 100:
    clr_txt = font_big.render("DUNGEON CLEARED", True, (255, 220, 90))
    screen.blit(
        clr_txt, clr_txt.get_rect(
            center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 50))
    )
    sub_txt = font.render(
        f"{player_name}は深奥の主を討ち果たした", True, (240, 240, 240)
    )
    screen.blit(
        sub_txt, sub_txt.get_rect(
            center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 5))
    )

  if ending_fade >= 180:
    pygame.draw.rect(screen, (255, 255, 255), btn_ending_next, border_radius=10)
    pygame.draw.rect(
        screen, (180, 160, 100), btn_ending_next, 2, border_radius=10
    )
    bt = font.render("冒険譚を見る", True, (20, 20, 20))
    screen.blit(bt, bt.get_rect(center=btn_ending_next.center))


def draw_gameover_wait_screen(
    screen: pygame.Surface,
    current_room,
    player,
    current_floor: int,
    gameover_fade: float,
    btn_view_result: pygame.Rect,
    font: pygame.font.Font,
    font_big: pygame.font.Font,
):
  screen.fill(COLOR_BG)
  current_room.draw(screen, floor_num=current_floor)
  for e in current_room.enemies:
    e.draw(screen)
  player.draw(screen)

  fade_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
  fade_surf.fill((0, 0, 0, int(gameover_fade)))
  screen.blit(fade_surf, (0, 0))

  if gameover_fade >= 140:
    dead_txt = font_big.render("力尽きた...", True, (235, 80, 80))
    screen.blit(
        dead_txt, dead_txt.get_rect(
            center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 40))
    )

  if gameover_fade >= 200:
    pygame.draw.rect(screen, (255, 255, 255), btn_view_result, border_radius=10)
    pygame.draw.rect(
        screen, (180, 180, 180), btn_view_result, 2, border_radius=10
    )
    bt = font.render("結果を見る", True, (20, 20, 20))
    screen.blit(bt, bt.get_rect(center=btn_view_result.center))
