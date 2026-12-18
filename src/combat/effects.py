from typing import Callable

EFFECT_REGISTRY: dict[str, Callable] = {}


def register_effect(effect_id: str):
  def decorator(func: Callable):
    EFFECT_REGISTRY[effect_id] = func
    return func
  return decorator


def trigger_effect(effect_id: str, player, context=None):
  func = EFFECT_REGISTRY.get(effect_id)
  if func:
    func(player, context)


@register_effect("gauntlet_buff")
def on_gauntlet_dodge(player, context=None):
  player.next_attack_multiplier = 1.5
