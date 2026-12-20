import random
import pygame


class DamageText:

  def __init__(self, x: float, y: float, text: str, color=(255, 255, 255)):
    self.pos = pygame.Vector2(x, y)
    self.text = text
    self.color = color
    self.timer = 0.55
    self.max_timer = 0.55

  def update(self, dt: float) -> bool:
    self.pos.y -= 38 * dt
    self.timer -= dt
    return self.timer > 0

  def draw(self, surface: pygame.Surface, font: pygame.font.Font):
    alpha = max(0, min(255, int(255 * (self.timer / self.max_timer))))
    surf = font.render(self.text, True, self.color)
    surf.set_alpha(alpha)
    surface.blit(surf, surf.get_rect(center=(int(self.pos.x), int(self.pos.y))))


class Particle:

  def __init__(self, x: float, y: float, color=(255, 230, 120)):
    self.pos = pygame.Vector2(x, y)
    angle = random.uniform(0, 6.283185)
    speed = random.uniform(90, 290)
    self.vel = pygame.Vector2(speed, 0).rotate_rad(angle)
    self.color = color
    self.size = random.randint(3, 7)
    self.timer = random.uniform(0.45, 0.85)
    self.max_timer = self.timer

  def update(self, dt: float) -> bool:
    self.pos += self.vel * dt
    self.vel *= max(0.0, 1.0 - dt * 3.2)
    self.timer -= dt
    return self.timer > 0

  def draw(self, surface: pygame.Surface):
    ratio = max(0.0, self.timer / self.max_timer)
    r = max(1, int(self.size * ratio))
    alpha = int(255 * ratio)
    s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    pygame.draw.circle(s, (*self.color, alpha), (r, r), r)
    surface.blit(s, (int(self.pos.x - r), int(self.pos.y - r)))
